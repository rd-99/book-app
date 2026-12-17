"""EPUB -> ParsedBook (PRODUCT.md section 7, "Ingestion pipeline").

1. Read the spine documents in reading order into text blocks (``xhtml``).
2. Each TOC entry starts a chapter at its anchor; a document with no TOC entry continues the
   chapter before it. Without a TOC, headings of the book's top heading level start chapters,
   or blocks with a chapter title's class when there are no such headings either.
3. Decide which sections are story (``labels``, ``epub:type``/``role``, OPF landmarks):
   - the story starts at the first chapter-like section, or at a section before it that is
     long enough to be story and isn't labelled as matter;
   - it ends at a back-matter or teaser section, or where chapter numbering restarts at 1
     without a new part or an epilogue (a teaser of another book), but only if little of the
     book follows. Labels alone can't tell a teaser from the second novel in the file;
   - blocks tagged as matter (a title page section inside a chapter's file) are dropped.
   When in doubt, text is kept: an extra letter does little harm, a missing chapter a lot.
4. Assign IDs (``c12.p034``) and a global ``seq`` from 1, map print pages to ``seq`` and
   write the self-check report, which fails if too much of the book was left out.
"""

import statistics
from dataclasses import dataclass, field
from pathlib import Path

from pipeline.epub.labels import LabelKind, classify_label, parse_number
from pipeline.epub.model import Chapter, Exclusion, Page, Paragraph, ParsedBook, ParseReport
from pipeline.epub.package import XHTML_MEDIA_TYPES, Archive, Link, Package, read_package
from pipeline.epub.xhtml import MATTER_TYPES, STORY_TYPES, Document, extract
from pipeline.normalize import normalize, tokens

# Where the story starts and ends.
MAX_ENDING_SHARE = 0.15  # with more of the story than this still to come, it hasn't ended
MIN_STORY_SECTION_WORDS = 150  # a section in doubt is kept from this length (half a page)
OWN_NUMBERING = ("letter", "canto", "act")  # "Letter 1" after "Chapter 9" is not a restart

# Self-check thresholds.
MAX_LOST_SHARE = 0.20  # of the book's text, left out without a label that says it's matter
LOST_WARNING_SHARE = 0.05
MAX_MEDIAN_PARAGRAPH_WORDS = 250  # above this, the book has no real paragraphs (OCR scans)
MIN_BOOK_WORDS = 1_000
SHORT_CHAPTER_WORDS = 50
UNTITLED_LEAD_WARNING_WORDS = 500  # text before the first TOC entry: maybe a missing entry
SINGLE_CHAPTER_WARNING_WORDS = 20_000
MAX_HEADING_ECHOES = 3  # leading "1" / "Chapter One" blocks repeated from the title
MAX_ECHO_WORDS = 8
CHAPTER_WORDS = frozenset({"chapter", "ch", "canto", "part", "book", "prologue", "epilogue"})
PRINT_EDITION = "Print edition"


@dataclass(slots=True)
class _Unit:
    """A body-text block in reading order."""

    text: str
    path: str
    break_before: bool
    drop: str | None  # why it's excluded on its own (matter epub:type, non-linear spine item)
    story_type: bool
    chapter_title: bool
    norm: str = ""
    words: int = 0
    segment: int = -1


@dataclass(slots=True)
class _Entry:
    label: str
    position: int
    kind: LabelKind | None
    number: int | None


@dataclass(slots=True)
class _Segment:
    start: int
    end: int
    entries: list[_Entry]  # entries that start here; the last one names the section
    kind: str | None = None  # "chapter", "matter", "aside", "teaser" or None (unknown)
    keep: bool = False
    reason: str = ""

    @property
    def label(self) -> str | None:
        return self.entries[-1].label if self.entries else None


@dataclass(slots=True)
class _Result:
    chapters: list[Chapter] = field(default_factory=list)
    paragraphs: list[Paragraph] = field(default_factory=list)
    pages: list[Page] = field(default_factory=list)
    unresolved_pages: int = 0
    excluded: list[Exclusion] = field(default_factory=list)
    lost_words: int = 0  # excluded without a label or type that says it's matter


@dataclass(slots=True)
class _Book:
    package: Package
    units: list[_Unit] = field(default_factory=list)
    doc_start: dict[str, int] = field(default_factory=dict)
    anchors: dict[tuple[str, str], int] = field(default_factory=dict)
    headings: list[tuple[int, str, int]] = field(default_factory=list)  # level, text, position
    warnings: list[str] = field(default_factory=list)


def parse_epub(source: Path | bytes) -> ParsedBook:
    """Parse an EPUB file (path or bytes). Raises ``EpubError`` if it isn't a readable EPUB."""
    with Archive(source) as archive:
        package = read_package(archive)
        book = _Book(package)
        _read_spine(archive, book)
    return _assemble(book)


def _read_spine(archive: Archive, book: _Book) -> None:
    landmarks: dict[str, dict[str | None, str]] = {}
    for link in book.package.landmarks:
        if link.label in MATTER_TYPES:
            landmarks.setdefault(link.path, {})[link.fragment] = link.label

    pending_anchors: list[tuple[str, str]] = []
    pending_break = False
    for item in book.package.spine:
        if item.media_type not in XHTML_MEDIA_TYPES:
            continue
        if archive.resolve(item.path) is None:
            book.warnings.append(f"spine file {item.path} is missing from the archive")
            continue
        document = extract(item.path, archive.read(item.path), landmarks.get(item.path, {}))
        if document is None:
            book.warnings.append(f"spine file {item.path} can't be parsed")
            continue
        book.doc_start.setdefault(item.path, len(book.units))
        pending_anchors, pending_break = _add_document(
            book, document, item.linear, pending_anchors, pending_break
        )
    for key in pending_anchors:
        book.anchors.setdefault(key, len(book.units))


def _add_document(
    book: _Book,
    document: Document,
    linear: bool,
    pending_anchors: list[tuple[str, str]],
    pending_break: bool,
) -> tuple[list[tuple[str, str]], bool]:
    for block in document.blocks:
        pending_anchors.extend((document.path, anchor) for anchor in block.anchors)
        pending_break = pending_break or block.break_before
        if block.heading:
            book.headings.append((block.heading, block.text, len(book.units)))
            continue
        for key in pending_anchors:
            book.anchors.setdefault(key, len(book.units))
        drop = None
        if not linear:
            drop = "not in the linear reading order"
        elif block.semantic in MATTER_TYPES:
            drop = f"marked as {block.semantic}"
        book.units.append(
            _Unit(
                text=block.text,
                path=document.path,
                break_before=pending_break,
                drop=drop,
                story_type=block.semantic in STORY_TYPES,
                chapter_title=block.chapter_title,
            )
        )
        pending_anchors, pending_break = [], False
    pending_anchors.extend((document.path, anchor) for anchor in document.trailing_anchors)
    return pending_anchors, pending_break or document.trailing_break


def _position(book: _Book, link: Link) -> int | None:
    if link.path not in book.doc_start:
        return None
    if link.fragment:
        found = book.anchors.get((link.path, link.fragment))
        if found is not None:
            return found
    return book.doc_start[link.path]


def _entries(book: _Book) -> list[_Entry]:
    entries: list[_Entry] = []
    links = [link for link in book.package.toc if link.label]
    for link in links:
        position = _position(book, link)
        if position is None:
            book.warnings.append(f"TOC entry {link.label!r} points outside the spine")
            continue
        if link.fragment and (link.path, link.fragment) not in book.anchors:
            book.warnings.append(f"TOC entry {link.label!r} points to a missing anchor")
        if entries and position < entries[-1].position:
            book.warnings.append(f"TOC entry {link.label!r} is out of reading order; ignored")
            continue
        kind, number = classify_label(link.label)
        entries.append(_Entry(link.label, position, kind, number))
    if entries or links:
        return entries

    # No TOC: every heading at the book's top heading level (used at least twice) starts one.
    levels = [level for level, _, _ in book.headings]
    repeated = sorted({level for level in levels if levels.count(level) > 1})
    if repeated:
        found = [(text, at) for level, text, at in book.headings if level == repeated[0]]
    else:
        found = _class_titles(book)
    for text, position in found:
        if not entries or position > entries[-1].position:
            kind, number = classify_label(text)
            entries.append(_Entry(text, position, kind, number))
    return entries


def _class_titles(book: _Book) -> list[tuple[str, int]]:
    """Chapter titles marked only by their class (used at least twice), and their positions."""
    found = [
        (unit.text, position)
        for position, unit in enumerate(book.units)
        # Longer ones wouldn't be dropped from the text as an echo of the title.
        if unit.chapter_title and unit.words <= MAX_ECHO_WORDS
    ]
    return found if len(found) > 1 else []


def _segments(book: _Book, entries: list[_Entry]) -> list[_Segment]:
    segments = [_Segment(0, 0, [])]  # whatever comes before the first entry
    for entry in entries:
        if segments[-1].entries and segments[-1].start == entry.position:
            segments[-1].entries.append(entry)  # "Part One" and "Chapter 1" at the same spot
        else:
            segments[-1].end = entry.position
            segments.append(_Segment(entry.position, entry.position, [entry]))
    segments[-1].end = len(book.units)
    for index, segment in enumerate(segments):
        for unit in book.units[segment.start : segment.end]:
            unit.segment = index
        segment.kind = _kind(segment, book.units[segment.start : segment.end])
    return segments


def _kind(segment: _Segment, units: list[_Unit]) -> str | None:
    if not segment.entries:
        return None
    label_kind = segment.entries[-1].kind
    if label_kind in (LabelKind.TEASER, LabelKind.MATTER, LabelKind.ASIDE):
        return str(label_kind)
    if label_kind in (LabelKind.CHAPTER, LabelKind.PART, LabelKind.EPILOGUE) or any(
        unit.story_type and not unit.drop for unit in units
    ):
        return "chapter"
    if units and all(unit.drop for unit in units):
        return "matter"
    return None


def _words(book: _Book, segment: _Segment) -> int:
    return sum(unit.words for unit in book.units[segment.start : segment.end] if not unit.drop)


def _choose(book: _Book, segments: list[_Segment]) -> None:
    """Mark the story's sections ``keep`` and give every other section a reason."""
    candidates = [s for s in segments[1:] if _words(book, s)]
    first = next((s for s in candidates if s.kind == "chapter"), None)
    first = first or next((s for s in candidates if s.kind is None), None)
    if first is None:
        for segment in segments:
            segment.reason = (
                "front or back matter" if segment.entries else "before the first chapter"
            )
        return
    start = segments.index(first)
    started = False
    for segment in segments[:start]:
        if not segment.entries:
            segment.reason = "before the first TOC entry"
        elif segment.kind is not None:
            segment.reason = "front matter"
        elif started or _words(book, segment) >= MIN_STORY_SECTION_WORDS:
            segment.keep = started = True  # an opening that isn't called a chapter: "Before"
        else:
            segment.reason = "before the first chapter"
    end, why = _end_of_story(book, segments, start)
    for segment in segments[start:end]:
        if segment.kind in ("chapter", None) or (
            # The story goes on after it, so this may be a chapter: "Notes on a Scandal".
            segment.kind != "aside" and _words(book, segment) >= MIN_STORY_SECTION_WORDS
        ):
            segment.keep = True
        else:
            segment.reason = "front or back matter"
    for index in range(end, len(segments)):
        segments[index].reason = why if index == end else f"after the end of the book ({why})"


def _end_of_story(book: _Book, segments: list[_Segment], start: int) -> tuple[int, str]:
    """Where the story ends: back matter, a teaser, or chapter numbering restarting at 1.

    None of them ends it while much of the story, or its epilogue, is still to come. Once
    numbering has restarted within the story (several novels in one file), it's no sign either.
    """
    story = [_words(book, s) if s.kind in ("chapter", None) else 0 for s in segments]
    total = sum(story[start:])
    last_epilogue = max(
        (i for i, s in enumerate(segments) if any(e.kind is LabelKind.EPILOGUE for e in s.entries)),
        default=0,
    )
    highest: dict[str, int] = {}  # chapter number reached, for each kind of numbering
    restarts_within = False
    for index in range(start, len(segments)):
        segment = segments[index]
        ending = (
            index > max(start, last_epilogue) and sum(story[index:]) <= total * MAX_ENDING_SHARE
        )
        if ending and segment.kind == "teaser":
            return index, "a teaser of another book"
        if ending and segment.kind == "matter":
            return index, "back matter"
        restart = False
        for entry in segment.entries:
            if entry.kind in (LabelKind.PART, LabelKind.EPILOGUE):
                highest.clear()  # a new part (or the epilogue) may number its chapters from 1
            elif entry.number is not None:
                word = normalize(entry.label).split()[0]
                series = word if word in OWN_NUMBERING else "chapter"
                if entry.number == 1 and highest.get(series, 0) >= 2:  # noqa: PLR2004
                    restart = True
                    highest[series] = 1
                highest[series] = max(highest.get(series, 0), entry.number)
        if restart and ending and not restarts_within:
            return index, "a teaser of another book (chapter numbering restarts)"
        restarts_within = restarts_within or restart
    return len(segments), ""


def _heading_echoes(segment: _Segment, units: list[_Unit]) -> int:
    """How many leading blocks repeat the chapter heading ("1", "Chapter One", "Ava")."""
    title_words = set(tokens(segment.label or "")) | CHAPTER_WORDS
    echoes = 0
    for unit in units[:MAX_HEADING_ECHOES]:
        words = tokens(unit.norm)
        if not words or len(words) > MAX_ECHO_WORDS:
            break
        if not all(word in title_words or parse_number(word) is not None for word in words):
            break
        echoes += 1
    return echoes


def _assemble(book: _Book) -> ParsedBook:
    for unit in book.units:
        unit.norm = normalize(unit.text)
        unit.words = len(tokens(unit.norm))
    entries = _entries(book)
    segments = _segments(book, entries)
    _choose(book, segments)

    result = _Result()
    seq_of: dict[int, int] = {}  # unit index -> seq
    for segment in segments:
        units = book.units[segment.start : segment.end]
        if not segment.keep:
            words = sum(unit.words for unit in units)
            if segment.kind in ("chapter", None):
                result.lost_words += _words(book, segment)
            if words:
                result.excluded.append(
                    Exclusion(segment.label, _path(units), segment.reason, words)
                )
            continue
        dropped: dict[str, list[_Unit]] = {}
        for unit in units:
            if unit.drop:
                dropped.setdefault(unit.drop, []).append(unit)
        for reason, group in dropped.items():
            result.excluded.append(
                Exclusion(segment.label, _path(group), reason, sum(u.words for u in group))
            )
        _add_chapter(book, segment, result, seq_of)

    result.pages, result.unresolved_pages = _pages(book, segments, seq_of)
    meta = book.package.metadata
    return ParsedBook(
        title=meta.title,
        authors=meta.authors,
        isbn=meta.isbn,
        language=meta.language,
        page_source=(meta.page_source or PRINT_EDITION) if result.pages else None,
        chapters=tuple(result.chapters),
        paragraphs=tuple(result.paragraphs),
        pages=tuple(result.pages),
        report=_report(book, entries, result),
    )


def _add_chapter(book: _Book, segment: _Segment, result: _Result, seq_of: dict[int, int]) -> None:
    indexes = [i for i in range(segment.start, segment.end) if not book.units[i].drop]
    echoes = _heading_echoes(segment, [book.units[i] for i in indexes])
    kept = set(indexes[echoes:])
    if not kept:
        return
    order = len(result.chapters) + 1
    chapter_id = f"c{order}"
    first_seq = len(result.paragraphs) + 1
    pending_break = False
    for index in range(segment.start, segment.end):
        unit = book.units[index]
        pending_break = pending_break or unit.break_before
        if index not in kept:
            continue
        seq = len(result.paragraphs) + 1
        number = seq - first_seq + 1
        result.paragraphs.append(
            Paragraph(
                id=f"{chapter_id}.p{number:03d}",
                chapter_id=chapter_id,
                seq=seq,
                text=unit.text,
                norm=unit.norm,
                scene_break_before=pending_break and number > 1,
            )
        )
        seq_of[index] = seq
        pending_break = False
    result.chapters.append(
        Chapter(chapter_id, order, segment.label, first_seq, len(result.paragraphs))
    )


def _path(units: list[_Unit]) -> str:
    return units[0].path if units else ""


def _pages(book: _Book, segments: list[_Segment], seq_of: dict[int, int]) -> tuple[list[Page], int]:
    """Print page label -> the first paragraph on that page (where the page starts)."""
    pages: list[Page] = []
    seen: set[str] = set()
    unresolved = 0
    out_of_order = False
    for link in book.package.page_list:
        label = link.label.strip()
        if not label or label in seen:
            continue
        position = _position(book, link)
        if position is None or (link.fragment and (link.path, link.fragment) not in book.anchors):
            unresolved += 1
            continue
        seq = _page_seq(book, segments, seq_of, position)
        if seq is None:
            continue  # the page is in front or back matter
        seen.add(label)
        if pages and seq < pages[-1].first_seq:
            out_of_order = True
        pages.append(Page(label, seq))
    if out_of_order:
        book.warnings.append("the page list is out of reading order")
    return pages, unresolved


def _page_seq(
    book: _Book, segments: list[_Segment], seq_of: dict[int, int], position: int
) -> int | None:
    if position >= len(book.units):
        return None
    unit = book.units[position]
    if unit.drop or not segments[unit.segment].keep:
        return None
    for index in range(position, segments[unit.segment].end):
        if index in seq_of:
            return seq_of[index]
    return None


def _report(book: _Book, entries: list[_Entry], result: _Result) -> ParseReport:
    counts = [len(tokens(paragraph.norm)) for paragraph in result.paragraphs]
    coverage = None
    if result.pages and result.paragraphs:
        covered = len(result.paragraphs) - result.pages[0].first_seq + 1
        coverage = round(covered / len(result.paragraphs), 3)
    return ParseReport(
        chapter_count=len(result.chapters),
        paragraph_count=len(result.paragraphs),
        word_count=sum(counts),
        scene_break_count=sum(paragraph.scene_break_before for paragraph in result.paragraphs),
        page_count=len(result.pages),
        page_coverage=coverage,
        unresolved_page_count=result.unresolved_pages,
        excluded=tuple(result.excluded),
        warnings=tuple(_warnings(book, result, counts)),
        problems=tuple(_problems(book, entries, result, counts)),
    )


def _book_words(result: _Result, counts: list[int]) -> int:
    return sum(counts) + sum(exclusion.word_count for exclusion in result.excluded)


def _lost(result: _Result, share: float) -> str:
    return (
        f"{result.lost_words:,} words that may be story were left out "
        f"({share:.0%} of the book's text)"
    )


def _warnings(book: _Book, result: _Result, counts: list[int]) -> list[str]:
    warnings = list(book.warnings)
    if book.package.metadata.title is None:
        warnings.append("the EPUB has no title in its metadata")
    lead = next((e for e in result.excluded if e.reason == "before the first TOC entry"), None)
    if lead and lead.word_count > UNTITLED_LEAD_WARNING_WORDS:
        warnings.append(
            f"{lead.word_count} words before the first TOC entry were dropped; "
            "the TOC may be missing an entry"
        )
    if result.unresolved_pages:
        warnings.append(f"{result.unresolved_pages} page list entries point to missing anchors")
    for chapter in result.chapters:
        words = sum(counts[chapter.first_seq - 1 : chapter.last_seq])
        if words < SHORT_CHAPTER_WORDS:
            warnings.append(f"chapter {chapter.id} ({chapter.title!r}) has only {words} words")
    lost = result.lost_words / max(1, _book_words(result, counts))
    if result.chapters and LOST_WARNING_SHARE < lost <= MAX_LOST_SHARE:
        warnings.append(_lost(result, lost))
    if len(result.chapters) == 1 and sum(counts) > SINGLE_CHAPTER_WARNING_WORDS:
        warnings.append("the whole book is one chapter; the TOC may be incomplete")
    return warnings


def _problems(book: _Book, entries: list[_Entry], result: _Result, counts: list[int]) -> list[str]:
    """Anything here means the parse can't be trusted, so the book must not be ingested."""
    problems = []
    if not result.chapters:
        if not entries:
            problems.append("no chapters found: the TOC is empty and no headings were found")
        else:
            problems.append("no chapters found: every section looks like front or back matter")
    elif sum(counts) < MIN_BOOK_WORDS:
        problems.append(f"only {sum(counts)} words of story text")
    if result.chapters:
        kept, total = sum(counts), _book_words(result, counts)
        lost = result.lost_words / max(1, total)
        if lost > MAX_LOST_SHARE:
            problems.append(_lost(result, lost))
        elif total - kept > kept:
            problems.append(
                f"{total - kept:,} words were left out, more than the {kept:,} that were kept"
            )
    sizes = counts or [unit.words for unit in book.units]
    if sizes and statistics.median(sizes) > MAX_MEDIAN_PARAGRAPH_WORDS:
        problems.append(
            f"no paragraph structure: the median paragraph is {statistics.median(sizes):.0f} "
            "words (a scan with one block per page?)"
        )
    return problems
