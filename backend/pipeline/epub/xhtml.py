"""One XHTML spine document -> text blocks, headings, scene breaks and anchor positions.

Rules (PRODUCT.md section 7):
- A block element (``p``, ``div``, ``li``, ``blockquote``, ...) with text is a block. Inline
  markup is flattened. One ``<br>`` is a space; two or more in a row (a blank line) end the
  block, so verse written as one ``<p>`` per canto splits into its verse paragraphs.
- Headings (``h1``-``h6``) are kept apart: chapter titles come from the TOC.
- A body block whose class says it's a chapter title (``<p class="chapter">``) is marked, for
  books with no TOC and no headings.
- Scene breaks: ``<hr>``, a block made only of ornament characters (``* * *``, ``#``, ``~``),
  or a text-free block whose class names a break or ornament (Vellum's ``ornamental-break``,
  ``implicit-break``). The break is recorded on the next block.
- Footnotes, note references, scripts, styles, SVG and MathML are skipped. Images are skipped.
- Every ``id`` becomes an anchor on the block it starts in, or on the next block.
- Each block carries the nearest ``epub:type`` / ``role`` that marks it story or matter.
"""

import re
from dataclasses import dataclass, field

from lxml import etree

from pipeline.epub.package import collapse, epub_types, localname, parse_xhtml
from pipeline.normalize import normalize

BLOCK_TAGS = frozenset(
    {
        "address", "article", "aside", "blockquote", "body", "caption", "center", "dd",
        "details", "dialog", "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer",
        "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hgroup", "html", "li", "main",
        "nav", "ol", "p", "pre", "section", "summary", "table", "tbody", "td", "tfoot", "th",
        "thead", "tr", "ul",
    }
)  # fmt: skip
HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
SKIP_TAGS = frozenset(
    {"head", "script", "style", "svg", "math", "noscript", "template", "rt", "rp"}
)

# epub:type / role values (without "doc-") that mark story text, and those that mark matter.
STORY_TYPES = frozenset({"chapter", "prologue", "epilogue", "part", "volume", "subchapter"})
MATTER_TYPES = frozenset(
    {
        "frontmatter", "backmatter", "cover", "titlepage", "halftitlepage", "halftitle",
        "copyright-page", "copyright", "dedication", "toc", "toc-brief", "landmarks",
        "page-list", "loi", "lot", "acknowledgments", "acknowledgements", "colophon", "imprint",
        "imprimatur", "contributors", "other-credits", "credits", "errata", "foreword",
        "preface", "introduction", "afterword", "appendix", "glossary", "bibliography", "index",
        "endnotes", "footnotes", "rearnotes", "seriespage", "z3998:biographical-note",
        "z3998:publisher-logo", "notice",
    }
)  # fmt: skip
NOTE_TYPES = frozenset({"footnote", "endnote", "rearnote", "note", "noteref", "backlink"})

_TITLE_CLASSES = frozenset(
    {"chapter", "chapter-title", "chapter_title", "chaptertitle", "chapter-heading", "chapterhead"}
)
_BREAK_CLASS = re.compile(r"break|ornament|dinkus|separator|divider", re.IGNORECASE)
_NOT_BREAK_CLASS = re.compile(r"page|no-?break|line-?break|word-?break|keep", re.IGNORECASE)
_SENTENCE_PUNCTUATION = frozenset(".?!,;:'\"()[]{}")


@dataclass(slots=True)
class Block:
    text: str
    heading: int  # heading level 1-6, 0 for body text
    anchors: list[str]
    break_before: bool
    semantic: str | None  # nearest STORY_TYPES / MATTER_TYPES value, if any
    chapter_title: bool = False  # body text with a chapter title's class


@dataclass(slots=True)
class Document:
    path: str
    blocks: list[Block] = field(default_factory=list)
    trailing_anchors: list[str] = field(default_factory=list)
    trailing_break: bool = False


class _Anchor(str):
    __slots__ = ()


_BR = object()


def is_ornament(text: str) -> bool:
    """``* * *``, ``#``, ``~ ~ ~``: no letters, digits or sentence punctuation at all."""
    norm = normalize(text)
    return bool(norm) and not any(char.isalnum() or char in _SENTENCE_PUNCTUATION for char in norm)


def semantic_of(element: etree._Element, extra: dict[str | None, str]) -> str | None:
    """The STORY/MATTER type this element declares (epub:type, role, or an OPF landmark)."""
    values = epub_types(element)
    role = (element.get("role") or "").lower()
    values.extend(value.removeprefix("doc-") for value in role.split())
    element_id = element.get("id")
    landmark = extra.get(element_id) if element_id else None
    if localname(element) == "body":
        landmark = landmark or extra.get(None)
    if landmark:
        values.append(landmark)
    for value in values:
        if value in STORY_TYPES or value in MATTER_TYPES:
            return value
        if value == "z3998:chapter":
            return "chapter"
    return None


def _is_note(element: etree._Element) -> bool:
    values = set(epub_types(element))
    values.update(value.removeprefix("doc-") for value in (element.get("role") or "").split())
    return bool(values & NOTE_TYPES)


class _Extractor:
    def __init__(self, path: str, landmarks: dict[str | None, str]) -> None:
        self.document = Document(path)
        self.landmarks = landmarks
        self.buffer: list[object] = []
        self.buffer_semantic: str | None = None
        self.buffer_has_text = False
        self.pending_anchors: list[str] = []
        self.pending_break = False
        self.heading_level = 0
        self.chapter_title = False

    def run(self, root: etree._Element) -> Document:
        self.walk(root, None)
        self.flush()
        self.document.trailing_anchors = self.pending_anchors
        self.document.trailing_break = self.pending_break
        return self.document

    def add_text(self, text: str | None, semantic: str | None) -> None:
        if not text:
            return
        if not self.buffer_has_text and text.strip():
            self.buffer_has_text = True
            self.buffer_semantic = semantic
        self.buffer.append(text)

    def walk(self, element: etree._Element, semantic: str | None) -> None:
        tag = localname(element)
        if not tag or tag in SKIP_TAGS or _is_note(element):
            return
        semantic = semantic_of(element, self.landmarks) or semantic
        anchor = element.get("id") or (element.get("name") if tag == "a" else None)

        if tag == "br":
            if anchor:
                self.buffer.append(_Anchor(anchor))
            self.buffer.append(_BR)
            return
        if tag == "hr":
            self.flush()
            if anchor:
                self.pending_anchors.append(anchor)
            self.pending_break = True
            return

        block = tag in BLOCK_TAGS
        if block:
            self.flush()
            if self._is_break_container(element):
                self.pending_anchors.extend(_ids(element))
                self.pending_break = True
                return
            self.chapter_title = _has_title_class(element)
        if anchor:
            self.buffer.append(_Anchor(anchor))
        outer_level = self.heading_level
        if tag in HEADING_TAGS:
            self.heading_level = int(tag[1])
        self.add_text(element.text, semantic)
        for child in element:
            self.walk(child, semantic)
            self.add_text(child.tail, semantic)
        if block:
            self.flush()
            self.chapter_title = False
        self.heading_level = outer_level

    @staticmethod
    def _is_break_container(element: etree._Element) -> bool:
        classes = element.get("class") or ""
        role = (element.get("role") or "").lower()
        marked = role == "separator" or (
            bool(_BREAK_CLASS.search(classes)) and not _NOT_BREAK_CLASS.search(classes)
        )
        if not marked:
            return False
        text = "".join(element.itertext())
        return not text.strip() or is_ornament(text)

    def flush(self) -> None:
        """Turn the buffered inline content into blocks, split at blank lines (``<br><br>``)."""
        if not self.buffer:
            return
        pieces: list[tuple[list[str], list[str]]] = [([], [])]  # (texts, anchors)
        breaks_in_row = 0
        for item in self.buffer:
            if item is _BR:
                breaks_in_row += 1
                if breaks_in_row == 2:  # noqa: PLR2004
                    pieces.append(([], []))
                pieces[-1][0].append(" ")
            elif isinstance(item, _Anchor):
                pieces[-1][1].append(str(item))
            elif isinstance(item, str):
                if item.strip():
                    breaks_in_row = 0
                pieces[-1][0].append(item)
        semantic = self.buffer_semantic
        self.buffer = []
        self.buffer_semantic = None
        self.buffer_has_text = False

        for texts, anchors in pieces:
            text = collapse("".join(texts))
            self.pending_anchors.extend(anchors)
            if not text:
                continue
            if is_ornament(text):
                self.pending_break = True
                continue
            self.document.blocks.append(
                Block(
                    text=text,
                    heading=self.heading_level,
                    anchors=self.pending_anchors,
                    break_before=self.pending_break,
                    semantic=semantic,
                    chapter_title=self.chapter_title,
                )
            )
            self.pending_anchors = []
            self.pending_break = False


def _has_title_class(element: etree._Element) -> bool:
    """A chapter title's class, on the block with the text and not on a wrapper around it."""
    classes = (element.get("class") or "").lower().split()
    return not _TITLE_CLASSES.isdisjoint(classes) and not any(
        localname(child) in BLOCK_TAGS for child in element.iterdescendants()
    )


def _ids(element: etree._Element) -> list[str]:
    return [node.get("id", "") for node in element.iter() if node.get("id")]


def extract(path: str, data: bytes, landmarks: dict[str | None, str]) -> Document | None:
    """Blocks of one spine document, or None if it can't be parsed even as HTML.

    ``landmarks`` maps element ids (None for the whole document) to OPF guide or nav
    landmark types, which count like an ``epub:type`` on that element.
    """
    root = parse_xhtml(data)
    if root is None:
        return None
    return _Extractor(path, landmarks).run(root)
