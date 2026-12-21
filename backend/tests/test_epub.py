"""EPUB parser on small synthetic books (PRODUCT.md section 7, "Ingestion pipeline")."""

import io
import zipfile
from pathlib import Path

import pytest

from pipeline.epub import EncryptedEpubError, EpubError, ParsedBook, parse_epub
from pipeline.epub import package as package_module
from pipeline.normalize import normalize
from tests.epub_builder import (
    AES,
    FONT_OBFUSCATION,
    Doc,
    build_epub,
    chapter,
    encryption_xml,
    paragraphs,
    words,
)


def three_chapters(**kwargs: object) -> bytes:
    docs = [Doc(f"ch{n}.xhtml", chapter(f"c{n}", f"Chapter {n}", f"c{n}")) for n in (1, 2, 3)]
    toc = [(f"Chapter {n}", f"ch{n}.xhtml#c{n}") for n in (1, 2, 3)]
    return build_epub(docs, toc, **kwargs)


def titles(book: ParsedBook) -> list[str | None]:
    return [chapter.title for chapter in book.chapters]


def texts(book: ParsedBook) -> list[str]:
    return [paragraph.text for paragraph in book.paragraphs]


def excluded(book: ParsedBook) -> dict[str | None, str]:
    return {exclusion.title: exclusion.reason for exclusion in book.report.excluded}


# --- Reading order, IDs, metadata ---


def test_chapters_paragraphs_ids_and_seq() -> None:
    book = parse_epub(three_chapters(identifiers=[("ISBN", "978-0-306-40615-7")]))

    assert titles(book) == ["Chapter 1", "Chapter 2", "Chapter 3"]
    assert [c.id for c in book.chapters] == ["c1", "c2", "c3"]
    assert [(c.first_seq, c.last_seq) for c in book.chapters] == [(1, 10), (11, 20), (21, 30)]
    first, eleventh = book.paragraphs[0], book.paragraphs[10]
    assert (first.id, first.chapter_id, first.seq) == ("c1.p001", "c1", 1)
    assert (eleventh.id, eleventh.chapter_id, eleventh.seq) == ("c2.p001", "c2", 11)
    assert [p.seq for p in book.paragraphs] == list(range(1, 31))
    assert all(p.norm == normalize(p.text) for p in book.paragraphs)

    assert (book.title, book.authors, book.language) == ("A Test Book", ("Test Author",), "en")
    assert book.isbn == "9780306406157"
    assert book.page_source is None
    assert book.pages == ()
    report = book.report
    assert report.ok
    assert (report.chapter_count, report.paragraph_count, report.word_count) == (3, 30, 1200)
    assert report.warnings == ()


def test_the_same_file_always_gives_the_same_book() -> None:
    data = three_chapters()
    assert parse_epub(data) == parse_epub(data)


def test_reads_a_path(tmp_path: Path) -> None:
    path = tmp_path / "book.epub"
    path.write_bytes(three_chapters())
    assert parse_epub(path).report.chapter_count == 3


def test_metadata_epub2_roles_and_identifiers() -> None:
    book = parse_epub(
        three_chapters(
            version=2,
            creators=[("Main Author", "aut"), ("An Editor", "edt")],
            identifiers=[("", "urn:isbn:0306406152"), ("ASIN", "B000000000")],
        )
    )
    assert book.authors == ("Main Author",)
    assert book.isbn == "0306406152"
    assert book.report.chapter_count == 3


def test_invalid_isbn_is_ignored_and_missing_title_warns() -> None:
    book = parse_epub(three_chapters(title=None, identifiers=[("ISBN", "9780306406158")]))
    assert book.isbn is None
    assert book.title is None
    assert "the EPUB has no title in its metadata" in book.report.warnings
    assert book.report.ok


# --- Chapters from TOC anchors ---


def test_several_chapters_per_file_and_a_chapter_split_across_files() -> None:
    one = (
        f"<h3>List of Chapters</h3><p>{words('list', 12)}</p>"
        f'<h2 id="a">One</h2>{paragraphs("one", 4)}<h2 id="b">Two</h2>{paragraphs("two", 4)}'
    )
    docs = [
        Doc("part 1.xhtml", one),
        Doc("part 2.xhtml", paragraphs("more", 3)),  # no TOC entry: still chapter Two
        Doc("part 3.xhtml", f'<h2 id="c">Three</h2>{paragraphs("three", 4)}'),
    ]
    toc = [("One", "part%201.xhtml#a"), ("Two", "part%201.xhtml#b"), ("Three", "part%203.xhtml")]
    book = parse_epub(build_epub(docs, toc, version=2))

    assert titles(book) == ["One", "Two", "Three"]
    assert [c.last_seq - c.first_seq + 1 for c in book.chapters] == [4, 7, 4]
    assert book.paragraphs[4].text.startswith("twop0w0")
    assert book.paragraphs[8].text.startswith("morep0w0")
    assert excluded(book) == {None: "before the first TOC entry"}


def test_toc_entries_at_the_same_spot_keep_the_last_label() -> None:
    docs = [Doc(f"ch{n}.xhtml", chapter(f"c{n}", f"Chapter {n}", f"c{n}")) for n in (1, 2, 3)]
    toc = [("Part One", "ch1.xhtml", [("Chapter 1", "ch1.xhtml#c1"), ("Chapter 2", "ch2.xhtml")])]
    toc += [("Chapter 3", "ch3.xhtml#c3")]
    book = parse_epub(build_epub(docs, toc))
    assert titles(book) == ["Chapter 1", "Chapter 2", "Chapter 3"]


def test_toc_problems_are_warnings() -> None:
    docs = [Doc(f"ch{n}.xhtml", chapter(f"c{n}", f"Chapter {n}", f"c{n}")) for n in (1, 2, 3)]
    toc = [
        ("Chapter 1", "ch1.xhtml#c1"),
        ("Chapter 2", "ch2.xhtml#nowhere"),
        ("Chapter 3", "ch3.xhtml#c3"),
        ("Missing", "gone.xhtml"),
        ("Backwards", "ch1.xhtml"),
    ]
    book = parse_epub(build_epub(docs, toc))
    assert titles(book) == ["Chapter 1", "Chapter 2", "Chapter 3"]
    assert book.report.warnings == (
        "TOC entry 'Chapter 2' points to a missing anchor",
        "TOC entry 'Missing' points outside the spine",
        "TOC entry 'Backwards' is out of reading order; ignored",
    )


def test_no_toc_or_headings_falls_back_to_chapter_classes() -> None:
    docs = [
        Doc(
            f"ch{n}.xhtml",
            f'<div class="chapter"><p class="calibre3 chapter">CHAPTER {n}</p>'
            f"{paragraphs(f'c{n}')}</div>",
        )
        for n in (1, 2, 3)
    ]
    book = parse_epub(build_epub([Doc("title.xhtml", "<p>A Test Book</p>"), *docs]))
    assert titles(book) == ["CHAPTER 1", "CHAPTER 2", "CHAPTER 3"]
    assert book.report.paragraph_count == 30  # the titles aren't paragraphs
    assert book.report.ok


def test_no_toc_falls_back_to_headings() -> None:
    docs = [Doc(f"ch{n}.xhtml", f"<h2>Part {n}</h2>{paragraphs(f'c{n}', 10)}") for n in (1, 2, 3)]
    book = parse_epub(build_epub([Doc("title.xhtml", "<h1>A Test Book</h1>"), *docs]))
    assert titles(book) == ["Part 1", "Part 2", "Part 3"]
    assert book.report.ok


# --- Front matter, back matter and teasers ---


def test_front_and_back_matter_are_dropped() -> None:
    matter = ["Title Page", "Copyright", "Dedication", "Contents", "Playlist"]
    back = ["Acknowledgments", "About the Author", "Also by Test Author"]
    docs = [Doc(f"m{i}.xhtml", f"<p>{words(f'm{i}', 15)}</p>") for i in range(len(matter))]
    docs += [Doc(f"ch{n}.xhtml", chapter(f"c{n}", f"{n}. Ava", f"c{n}")) for n in (1, 2, 3)]
    docs += [Doc(f"b{i}.xhtml", f"<p>{words(f'b{i}', 15)}</p>") for i in range(len(back))]
    toc = [(label, f"m{i}.xhtml") for i, label in enumerate(matter)]
    toc += [(f"{n}. Ava", f"ch{n}.xhtml") for n in (1, 2, 3)]
    toc += [(label, f"b{i}.xhtml") for i, label in enumerate(back)]
    book = parse_epub(build_epub(docs, toc))

    assert titles(book) == ["1. Ava", "2. Ava", "3. Ava"]
    assert excluded(book) == {
        **dict.fromkeys(matter, "front matter"),
        "Acknowledgments": "back matter",
        "About the Author": "after the end of the book (back matter)",
        "Also by Test Author": "after the end of the book (back matter)",
    }
    assert all(e.word_count == 15 for e in book.report.excluded)


def test_matter_marked_with_epub_type_is_dropped_without_a_label() -> None:
    legal = f'<section epub:type="copyright-page"><p>{words("legal", 20)}</p></section>'
    last = chapter("c3", "Chapter 3", "c3") + (
        f'<section epub:type="titlepage"><p>{words("site", 20)}</p></section>'
    )
    docs = [Doc("legal.xhtml", legal)]
    docs += [Doc(f"ch{n}.xhtml", chapter(f"c{n}", f"Chapter {n}", f"c{n}")) for n in (1, 2)]
    docs += [Doc("ch3.xhtml", last)]
    toc = [("Legal", "legal.xhtml")] + [(f"Chapter {n}", f"ch{n}.xhtml") for n in (1, 2, 3)]
    book = parse_epub(build_epub(docs, toc))

    assert titles(book) == ["Chapter 1", "Chapter 2", "Chapter 3"]
    assert book.chapters[-1].last_seq - book.chapters[-1].first_seq + 1 == 10
    assert excluded(book) == {"Legal": "front matter", "Chapter 3": "marked as titlepage"}


def test_guide_landmarks_count_like_epub_type() -> None:
    docs = [Doc("legal.xhtml", f"<p>{words('legal', 20)}</p>")]
    docs += [Doc(f"ch{n}.xhtml", chapter(f"c{n}", f"Chapter {n}", f"c{n}")) for n in (1, 2, 3)]
    toc = [("Fine Print", "legal.xhtml")] + [(f"Chapter {n}", f"ch{n}.xhtml") for n in (1, 2, 3)]
    book = parse_epub(build_epub(docs, toc, version=2, guide=[("copyright-page", "legal.xhtml")]))
    assert excluded(book) == {"Fine Print": "front matter"}


def test_non_linear_spine_items_are_dropped() -> None:
    docs = [Doc(f"ch{n}.xhtml", chapter(f"c{n}", f"Chapter {n}", f"c{n}")) for n in (1, 2, 3)]
    docs.insert(2, Doc("popup.xhtml", f"<p>{words('popup', 10)}</p>", linear=False))
    toc = [(f"Chapter {n}", f"ch{n}.xhtml") for n in (1, 2, 3)]
    book = parse_epub(build_epub(docs, toc))
    assert book.report.paragraph_count == 30
    assert excluded(book) == {"Chapter 2": "not in the linear reading order"}


def story(labels: list[str], short: tuple[str, ...] = ()) -> bytes:
    """One file per label, each with 10 paragraphs of 40 words (1 paragraph for ``short``)."""
    docs = [
        Doc(f"s{i}.xhtml", paragraphs(f"s{i}", 1 if label in short else 10))
        for i, label in enumerate(labels)
    ]
    return build_epub(docs, [(label, f"s{i}.xhtml") for i, label in enumerate(labels)])


def numbered(count: int, word: str = "Chapter") -> list[str]:
    return [f"{word} {n}" for n in range(1, count + 1)]


@pytest.mark.parametrize(
    ("labels", "kept", "reason"),
    [
        pytest.param(
            [*numbered(20), "Chapter 1", "Chapter 2"],
            20,
            "a teaser of another book (chapter numbering restarts)",
            id="numbering-restarts",
        ),
        pytest.param(
            [*numbered(20), "Sneak Peek: The Next Book", "One"],
            20,
            "a teaser of another book",
            id="teaser-title",
        ),
        pytest.param(
            [*numbered(20), "Epilogue", "Acknowledgments", "Chapter 1"],
            21,
            "back matter",
            id="chapter-after-back-matter",
        ),
    ],
)
def test_teasers_are_dropped(labels: list[str], kept: int, reason: str) -> None:
    book = parse_epub(story(labels))
    assert len(book.chapters) == kept
    assert book.report.excluded[0].reason == reason
    assert book.report.excluded[-1].reason == f"after the end of the book ({reason})"


@pytest.mark.parametrize(
    "labels",
    [
        pytest.param(
            [
                "Part I",
                "Chapter I",
                "Chapter II",
                "Part II",
                "Chapter I",
                "Chapter II",
                "Epilogue",
                "I",
                "II",
            ],
            id="parts-and-epilogue-restart-numbering",
        ),
        pytest.param(["Canto I", "Canto II", "Canto III", "Canto II", "Canto V"], id="toc-typo"),
        pytest.param(["Prologue", "The Ball", "Into the Woods", "Epilogue"], id="titled-chapters"),
        pytest.param([*numbered(4, "Letter"), *numbered(24)], id="letters-then-chapters"),
        pytest.param([*numbered(20), "Letter 1", "Letter 2"], id="letters-after-the-chapters"),
        pytest.param([*numbered(20), "Author's Note", "Epilogue"], id="epilogue-after-matter"),
        pytest.param(["Before", *numbered(4)], id="titled-opening"),
        pytest.param(["The Ball", "The Woods", "Interlude", "Home"], id="interlude-after-titles"),
        pytest.param(["The Ball", "The Woods", "7 Days Later", "Home"], id="title-with-a-number"),
        pytest.param([*numbered(3), "Notes on a Ball", "Home", "The End"], id="title-like-matter"),
        pytest.param([*numbered(3), "Read On", *numbered(3)], id="title-like-a-teaser"),
        pytest.param(
            ["The Beginning", *numbered(3), "The End", *numbered(3)], id="parts-without-numbers"
        ),
        pytest.param(
            [label for n in range(9) for label in (f"Novel {'ABCDEFGHI'[n]}", *numbered(5))],
            id="nine-novels-in-one-file",  # the last one is a small part of the file
        ),
    ],
)
def test_story_sections_are_all_kept(labels: list[str]) -> None:
    book = parse_epub(story(labels))
    assert titles(book) == labels
    assert book.report.excluded == ()


def test_short_matter_inside_the_story_is_dropped_alone() -> None:
    labels = ["Novel A", *numbered(5), "About the Author", "Novel B", *numbered(5)]
    book = parse_epub(story(labels, short=("About the Author",)))
    assert titles(book) == [label for label in labels if label != "About the Author"]
    assert excluded(book) == {"About the Author": "front or back matter"}


def test_notes_to_the_reader_are_not_the_first_chapter() -> None:
    notes = ["Letter to the Reader", "A Letter to My Readers", "Letter from the Publisher"]
    book = parse_epub(story([*notes, *numbered(3)]))
    assert titles(book) == numbered(3)
    assert excluded(book) == dict.fromkeys(notes, "front matter")


def test_a_short_unknown_section_before_the_first_chapter_is_dropped() -> None:
    book = parse_epub(story(["A Test Book", *numbered(3)], short=("A Test Book",)))
    assert titles(book) == numbered(3)
    assert excluded(book) == {"A Test Book": "before the first chapter"}


def test_everything_matter_is_a_problem() -> None:
    book = parse_epub(story(["Copyright", "Acknowledgments"]))
    assert book.chapters == ()
    assert book.report.problems == (
        "no chapters found: every section looks like front or back matter",
    )


# --- Paragraphs ---


def single_chapter(body: str) -> ParsedBook:
    """A book whose first chapter is ``body``, plus enough text for the word-count check."""
    docs = [Doc("one.xhtml", body), Doc("two.xhtml", paragraphs("filler", 30))]
    return parse_epub(build_epub(docs, [("Chapter 1", "one.xhtml"), ("Chapter 2", "two.xhtml")]))


def first_chapter(book: ParsedBook) -> list[str]:
    return [p.text for p in book.paragraphs if p.chapter_id == "c1"]


def test_blank_lines_split_verse_into_paragraphs() -> None:
    body = (
        "<p><br/><br/>\n  <br/>Line one,<br/>line two,<br/>\n  <br/>line three<br/>"
        "line four.<br/><br/><br/></p>"
    )
    assert first_chapter(single_chapter(body)) == ["Line one, line two,", "line three line four."]


def test_inline_markup_is_flattened() -> None:
    body = "<p><span class='first-phrase'>It was</span> a <i>dark</i> and<br/>stormy night.</p>"
    assert first_chapter(single_chapter(body)) == ["It was a dark and stormy night."]


def test_headings_images_notes_and_echoed_numbers_are_not_paragraphs() -> None:
    body = (
        '<div class="heading"><div class="element-number">1</div><h1>Ava</h1></div>'
        '<p>Chapter One</p><div class="fig"><img src="x.jpg" alt="An illustration"/></div>'
        '<p>She ran.<sup><a epub:type="noteref" href="#n1">1</a></sup></p>'
        f'<aside epub:type="footnote" id="n1"><p>{words("note", 5)}</p></aside>'
        "<script>var x = 1;</script><p>Ava</p>"
    )
    docs = [Doc("one.xhtml", body), Doc("two.xhtml", paragraphs("filler", 30))]
    book = parse_epub(build_epub(docs, [("1. Ava", "one.xhtml"), ("2", "two.xhtml")]))
    assert first_chapter(book) == ["She ran.", "Ava"]


def test_scene_breaks() -> None:
    body = (
        "<hr/><p>Opening.</p>"  # a break at the start of a chapter isn't recorded
        "<hr/><p>After a rule.</p>"
        "<p>* * *</p><p>After stars.</p>"
        '<div class="ornamental-break"><img src="o.png" alt=""/><p>* * *</p></div>'
        "<p>After an ornament.</p>"
        '<p class="implicit-break"></p><p>After a blank line.</p>'
        "<hr/><p>#</p><p>After two breaks in a row.</p>"
        '<p class="nobreak">Not after a break.</p>'
        "<p>...</p>"
        f"<p>{chr(0x2042)}</p><p>After an asterism.</p>"
    )
    book = single_chapter(body)
    chapter_one = [p for p in book.paragraphs if p.chapter_id == "c1"]
    assert [(p.text, p.scene_break_before) for p in chapter_one] == [
        ("Opening.", False),
        ("After a rule.", True),
        ("After stars.", True),
        ("After an ornament.", True),
        ("After a blank line.", True),
        ("After two breaks in a row.", True),
        ("Not after a break.", False),
        ("...", False),
        ("After an asterism.", True),
    ]
    assert book.report.scene_break_count == 6


def test_sloppy_xhtml_parses_as_html() -> None:
    raw = (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b'<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
        b'"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">'
        b'<html xmlns="http://www.w3.org/1999/xhtml"><body>'
        b"<p>Alpha&nbsp;beta<p>Gamma <b>delta</p></body></html>"
    )
    docs = [Doc("one.xhtml", raw=raw), Doc("two.xhtml", paragraphs("filler", 30))]
    book = parse_epub(build_epub(docs, [("Chapter 1", "one.xhtml"), ("Chapter 2", "two.xhtml")]))
    assert first_chapter(book) == ["Alpha beta", "Gamma delta"]


XHTML_HEAD = '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
CLEAN = f"{XHTML_HEAD}<p>“Café”</p></body></html>"
SLOPPY = f"{XHTML_HEAD}<p>“Café”</body></html>"


@pytest.mark.parametrize(
    ("text", "declared", "actual"),
    [
        pytest.param(CLEAN, None, "cp1252", id="undeclared"),
        pytest.param(CLEAN, "utf-8", "cp1252", id="wrongly-declared"),
        pytest.param(CLEAN, "iso-8859-1", "cp1252", id="declared-as-latin-1"),
        pytest.param(SLOPPY, "windows-1252", "cp1252", id="declared-and-sloppy"),
        pytest.param(CLEAN, "utf-16", "utf-16", id="utf-16"),
        pytest.param(CLEAN, "utf-16", "utf-8", id="utf-8-declared-as-utf-16"),
        pytest.param(SLOPPY, None, "utf-8", id="sloppy-utf-8"),
    ],
)
def test_text_encodings(text: str, declared: str | None, actual: str) -> None:
    declaration = f'<?xml version="1.0" encoding="{declared}"?>' if declared else ""
    raw = (declaration + text).encode(actual)
    docs = [Doc("one.xhtml", raw=raw), Doc("two.xhtml", paragraphs("filler", 30))]
    book = parse_epub(build_epub(docs, [("Chapter 1", "one.xhtml"), ("Chapter 2", "two.xhtml")]))
    assert first_chapter(book) == ["“Café”"]


def test_one_bad_byte_does_not_change_the_encoding() -> None:
    raw = f"{XHTML_HEAD}<p>“Café” X</p></body></html>".encode().replace(b"X", b"\xff")
    docs = [Doc("one.xhtml", raw=raw), Doc("two.xhtml", paragraphs("filler", 30))]
    book = parse_epub(build_epub(docs, [("Chapter 1", "one.xhtml"), ("Chapter 2", "two.xhtml")]))
    assert first_chapter(book)[0].startswith("“Café”")


def test_external_entities_are_never_loaded(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET")
    raw = (
        f'<?xml version="1.0"?><!DOCTYPE html [<!ENTITY xxe SYSTEM "{secret.as_uri()}">'
        '<!ENTITY lol "lol">]><html xmlns="http://www.w3.org/1999/xhtml"><body>'
        "<p>Before &xxe; after &lol;.</p></body></html>"
    ).encode()
    docs = [Doc("one.xhtml", raw=raw), Doc("two.xhtml", paragraphs("filler", 30))]
    book = parse_epub(build_epub(docs, [("Chapter 1", "one.xhtml"), ("Chapter 2", "two.xhtml")]))
    assert "TOPSECRET" not in " ".join(texts(book))
    assert first_chapter(book)[0].startswith("Before")


# --- Page list ---


def paged_book(version: int, **kwargs: object) -> ParsedBook:
    front = f'<p><span epub:type="pagebreak" id="pii"/>{words("legal", 20)}</p>'
    one = (
        f'<h1 id="c1">Chapter 1</h1><span epub:type="pagebreak" id="p1"/>{paragraphs("a", 4)}'
        f"<p>{words('mid', 10)}<span epub:type='pagebreak' id='p2'/>{words('dle', 10)}</p>"
        f'{paragraphs("b", 4)}<div id="p3"/>{paragraphs("c", 30)}'
    )
    docs = [Doc("front.xhtml", front), Doc("one.xhtml", one)]
    toc = [("Copyright", "front.xhtml"), ("Chapter 1", "one.xhtml#c1")]
    pages = [
        ("ii", "front.xhtml#pii"),
        ("1", "one.xhtml#p1"),
        ("2", "one.xhtml#p2"),
        ("2", "one.xhtml#p3"),  # a duplicate label is ignored
        ("3", "one.xhtml#p3"),
        ("4", "one.xhtml#missing"),
    ]
    return parse_epub(build_epub(docs, toc, version=version, page_list=pages, **kwargs))


@pytest.mark.parametrize("version", [2, 3])
def test_page_list_maps_print_pages_to_seq(version: int) -> None:
    book = paged_book(version)
    # Page 2 starts inside paragraph 5, so that paragraph is its first (and page 1's cutoff
    # is paragraph 4). Front-matter page "ii" is dropped with the front matter.
    assert [(page.label, page.first_seq) for page in book.pages] == [("1", 1), ("2", 5), ("3", 10)]
    assert book.page_source == "Print edition"
    assert book.report.page_count == 3
    assert book.report.page_coverage == 1.0
    assert book.report.unresolved_page_count == 1
    assert "1 page list entries point to missing anchors" in book.report.warnings


def test_page_source_comes_from_metadata() -> None:
    book = paged_book(3, extra_metadata="<dc:source>urn:isbn:9780306406157</dc:source>")
    assert book.page_source == "urn:isbn:9780306406157"
    meta = '<meta property="pageBreakSource">2023 Hardcover</meta>'
    assert paged_book(3, extra_metadata=meta).page_source == "2023 Hardcover"


# --- Self-check and unreadable files ---


def test_one_block_per_page_scan_fails_the_self_check() -> None:
    docs = [Doc(f"page_{i}.html", f"<p>{words(f'pg{i}', 380)}</p>") for i in range(6)]
    book = parse_epub(build_epub(docs, [], title=None, creators=[]))
    assert book.chapters == ()
    assert not book.report.ok
    assert book.report.problems == (
        "no chapters found: the TOC is empty and no headings were found",
        "no paragraph structure: the median paragraph is 380 words "
        "(a scan with one block per page?)",
    )


def test_a_tiny_book_fails_the_self_check() -> None:
    book = parse_epub(build_epub([Doc("one.xhtml", "<p>Too short.</p>")], [("1", "one.xhtml")]))
    assert book.report.problems == ("only 2 words of story text",)


def book_missing_its_first_toc_entry(lead_paragraphs: int) -> ParsedBook:
    """20 chapters of 400 words, after a lead that no TOC entry points to."""
    docs = [Doc("lead.xhtml", paragraphs("lead", lead_paragraphs))]
    docs += [Doc(f"ch{n}.xhtml", paragraphs(f"c{n}")) for n in range(1, 21)]
    return parse_epub(build_epub(docs, [(f"Chapter {n}", f"ch{n}.xhtml") for n in range(1, 21)]))


def test_losing_text_that_may_be_story_fails_the_self_check() -> None:
    report = book_missing_its_first_toc_entry(lead_paragraphs=60).report
    assert report.problems == (
        "2,400 words that may be story were left out (23% of the book's text)",
    )


def test_losing_a_little_text_that_may_be_story_is_a_warning() -> None:
    report = book_missing_its_first_toc_entry(lead_paragraphs=12).report
    assert report.ok
    assert report.warnings == ("480 words that may be story were left out (6% of the book's text)",)


def test_leaving_out_more_than_is_kept_fails_the_self_check() -> None:
    docs = [Doc("ch1.xhtml", paragraphs("c1", 30)), Doc("notes.xhtml", paragraphs("n", 40))]
    report = parse_epub(build_epub(docs, [("1", "ch1.xhtml"), ("Notes", "notes.xhtml")])).report
    assert report.problems == ("1,600 words were left out, more than the 1,200 that were kept",)


def zip_of(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


CONTAINER_NS = "urn:oasis:names:tc:opendocument:xmlns:container"
NO_ROOTFILE = f"<container xmlns='{CONTAINER_NS}'><rootfiles/></container>"
ROOTFILE = f"<container xmlns='{CONTAINER_NS}'><rootfiles><rootfile full-path='p.opf'/>"
ROOTFILE += "</rootfiles></container>"
NO_SPINE = "<package xmlns='http://www.idpf.org/2007/opf'><manifest/></package>"


def test_invalid_package_xml_is_repaired() -> None:
    """Unescaped "&" and HTML entities, the usual mistakes in hand-made EPUBs."""
    buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(three_chapters(version=2))) as source,
        zipfile.ZipFile(buffer, "w") as target,
    ):
        for name in source.namelist():
            data = source.read(name).replace(b"A Test Book", b"Salt & Caf&eacute;s &#8212; &amp;c")
            target.writestr(name, data.replace(b"Chapter 2", b"Salt & Pepper"))
    book = parse_epub(buffer.getvalue())
    assert book.title == "Salt & Cafés — &c"
    assert titles(book) == ["Chapter 1", "Salt & Pepper", "Chapter 3"]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"not a zip", "not a readable EPUB"),
        (zip_of({"mimetype": "application/epub+zip"}), "missing file in the archive"),
        (zip_of({"META-INF/container.xml": NO_ROOTFILE}), "names no package"),
        (zip_of({"META-INF/container.xml": ROOTFILE, "p.opf": NO_SPINE}), "no spine"),
    ],
)
def test_unreadable_files_raise(data: bytes, message: str) -> None:
    with pytest.raises(EpubError, match=message):
        parse_epub(data)


def test_oversized_entries_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(package_module, "MAX_ENTRY_BYTES", 2_000)
    with pytest.raises(EpubError, match="too large"):
        parse_epub(three_chapters())


# Copy protection (PRODUCT.md §12 "Ingestion": encrypted files are refused before parsing)


def test_a_book_whose_text_is_encrypted_is_refused() -> None:
    # As DRM schemes leave it: the package readable, the chapters not.
    protected = encryption_xml({"OEBPS/ch2.xhtml": AES})
    with pytest.raises(EncryptedEpubError, match="the book's text is encrypted"):
        parse_epub(three_chapters(extra_files={"META-INF/encryption.xml": protected}))


def test_obfuscated_fonts_and_encrypted_pictures_leave_the_text_readable() -> None:
    files = {
        "OEBPS/fonts/serif.otf": b"scrambled",
        "OEBPS/cover.jpg": b"encrypted",
        "META-INF/encryption.xml": encryption_xml(
            {"OEBPS/fonts/serif.otf": FONT_OBFUSCATION, "OEBPS/cover.jpg": AES}
        ),
    }
    book = parse_epub(three_chapters(extra_files=files))
    assert book.report.ok
    assert titles(book) == ["Chapter 1", "Chapter 2", "Chapter 3"]
