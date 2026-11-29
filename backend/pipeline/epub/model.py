"""The parsed book: a pure value, no database (PRODUCT.md section 7, "Data model")."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Chapter:
    id: str  # "c12"
    order: int  # 1-based, reading order
    title: str | None  # the TOC label as written ("1. Ava", "CANTO XII")
    first_seq: int
    last_seq: int


@dataclass(frozen=True, slots=True)
class Paragraph:
    id: str  # "c12.p034"
    chapter_id: str
    seq: int  # global reading order, starting at 1 (0 means "nothing read yet")
    text: str
    norm: str  # pipeline.normalize(text)
    scene_break_before: bool


@dataclass(frozen=True, slots=True)
class Page:
    label: str  # print page label; can be a roman numeral ("xii")
    first_seq: int


@dataclass(frozen=True, slots=True)
class Exclusion:
    """Text the parser left out, and why. Labels and counts only, never the text."""

    title: str | None
    path: str
    reason: str
    word_count: int


@dataclass(frozen=True, slots=True)
class ParseReport:
    """The parser's self-check: did we read this EPUB correctly?"""

    chapter_count: int
    paragraph_count: int
    word_count: int
    scene_break_count: int
    page_count: int
    page_coverage: float | None  # share of paragraphs from the first mapped page on
    unresolved_page_count: int
    excluded: tuple[Exclusion, ...]
    warnings: tuple[str, ...]
    problems: tuple[str, ...]  # any problem means the book must not be ingested

    @property
    def ok(self) -> bool:
        return not self.problems


@dataclass(frozen=True, slots=True)
class ParsedBook:
    title: str | None
    authors: tuple[str, ...]
    isbn: str | None
    language: str | None
    page_source: str | None  # None when the EPUB has no page list
    chapters: tuple[Chapter, ...]
    paragraphs: tuple[Paragraph, ...]
    pages: tuple[Page, ...]
    report: ParseReport
