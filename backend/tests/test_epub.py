"""EPUB parser on small synthetic books (PRODUCT.md section 7, "Ingestion pipeline")."""

import io
import zipfile
from pathlib import Path

import pytest

from pipeline.epub import EpubError, ParsedBook, parse_epub
from pipeline.epub import package as package_module
from pipeline.normalize import normalize
from tests.epub_builder import Doc, build_epub, chapter, paragraphs, words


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


def story(labels: list[str]) -> bytes:
    """One file per label, each with 10 paragraphs of 40 words."""
    docs = [Doc(f"s{i}.xhtml", paragraphs(f"s{i}")) for i in range(len(labels))]
    return build_epub(docs, [(label, f"s{i}.xhtml") for i, label in enumerate(labels)])


@pytest.mark.parametrize(
    ("labels", "kept", "reason"),
    [
        pytest.param(
            ["Chapter 1", "Chapter 2", "Chapter 3", "Chapter 1", "Chapter 2"],
            3,
            "a teaser of another book (chapter numbering restarts)",
            id="numbering-restarts",
        ),
        pytest.param(
            ["One", "Two", "Three", "Sneak Peek: The Next Book", "One"],
            3,
            "a teaser of another book",
            id="teaser-title",
        ),
        pytest.param(
            ["1", "2", "Epilogue", "Acknowledgments", "Chapter 1"],
            3,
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
    ],
)
def test_story_sections_are_all_kept(labels: list[str]) -> None:
    book = parse_epub(story(labels))
    assert titles(book) == labels
    assert book.report.excluded == ()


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
