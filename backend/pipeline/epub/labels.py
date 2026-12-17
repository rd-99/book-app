"""What a TOC label says about its section: chapter, part, front/back matter, or a teaser."""

import re
from enum import StrEnum

from pipeline.normalize import normalize


class LabelKind(StrEnum):
    CHAPTER = "chapter"  # "Chapter 12", "12. Ava", "XII", "Prologue", "Canto IV"
    PART = "part"  # "Part Two", "Book III": restarts chapter numbering
    EPILOGUE = "epilogue"  # story, and may restart numbering ("Epilogue", then "I", "II")
    TEASER = "teaser"  # "Sneak Peek", "Excerpt from ...": same
    MATTER = "matter"  # front or back matter; the book has ended if little follows it
    ASIDE = "aside"  # matter that can sit between chapters (maps, cast lists): just dropped


_UNITS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}  # fmt: skip
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}  # fmt: skip
_ROMAN = re.compile(r"m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})")
_ROMAN_VALUES = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}

_TEASER = re.compile(
    r"\b(excerpt|sneak peek|preview|teaser|coming soon|read on|keep reading|look inside"
    r"|start reading|first chapter of)\b"
)
_ASIDE = re.compile(
    r"^(maps?|(table of )?contents|list of \w+|cast of characters|dramatis personae"
    r"|characters|playlist|pronunciation guide)\b"
)
_MATTER = re.compile(
    r"^(cover|title|title page|half title|halftitle)$"
    r"|^(copyright|dedication|also by|by the same author|praise for|synopsis|blurb"
    r"|newsletter|keep in touch|stay connected|connect with|acknowledge?ments?|colophon"
    r"|credits|imprint|errata|foreword|preface|introduction"
    r"|afterword|postscript|appendix|glossary|bibliography|index|notes|endnotes|footnotes"
    r"|meet the author|discussion questions)\b"
    r"|^about (the )?(book|author|authors|translator|illustrator|publisher|series)\b"
    r"|\bproject gutenberg.*\blicen[cs]e\b"
    r"|\bbooks by\b|^other (books|titles|works)\b|^more (books|from|by)\b"
    r"|^(an? )?(open )?(note|letter|message|word) (from|by) (the|your) (author|publisher|editor)"
    r"|^(an? )?(open )?(note|letter|message|word) (to|for) (the |my |our |dear )?readers?\b"
    r"|^(a )?note on the (text|translation|type)\b|^authors? note|^author's note"
    r"|^(translator|editor)'?s? (note|preface|introduction)|^(content|trigger) warnings?"
    r"|^(reading group|book club|discussion) (guide|questions)|newsletter"
)
_PART = re.compile(r"^(part|book|volume|vol\.?)\s+(\S+)")
_EPILOGUE = re.compile(r"^epilog(ue)?\b")
_CHAPTER_WORD = re.compile(r"^(chapter|chap\.?|ch\.|canto|act|letter)\s+(\S+)")
_STORY_WORD = re.compile(r"^(prologue|prolog|interlude|intermission|coda|finale)\b")
_LEADING_NUMBER = re.compile(r"^(\d+)\b")
# A roman numeral or number word only counts when it's the whole label or followed by
# punctuation ("XII", "IV. The Ball", "One: Ava"), so "I Will Find You" isn't chapter 1.
_LEADING_WORD = re.compile(r"^([a-z]+)\s*(?:$|[.:)]|\s-\s)")


def parse_number(token: str) -> int | None:
    """``12``, ``xii``, ``twelve``, ``twentythree`` (hyphens are gone after normalize)."""
    token = token.strip(".:)")
    if token.isdigit():
        return int(token)
    if token and _ROMAN.fullmatch(token):
        values = [_ROMAN_VALUES[char] for char in token]
        return sum(
            -v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values)
        )
    if token in _UNITS:
        return _UNITS[token]
    for word, tens in _TENS.items():
        if token.startswith(word):
            rest = token.removeprefix(word)
            if not rest:
                return tens
            if rest in _UNITS and _UNITS[rest] < 10:  # noqa: PLR2004
                return tens + _UNITS[rest]
    return None


# (pattern, kind, number group, number required), tried in order; the first match wins.
_RULES: tuple[tuple[re.Pattern[str], LabelKind, int | None, bool], ...] = (
    (_TEASER, LabelKind.TEASER, None, False),
    (_MATTER, LabelKind.MATTER, None, False),
    (_ASIDE, LabelKind.ASIDE, None, False),
    (_PART, LabelKind.PART, 2, True),
    (_EPILOGUE, LabelKind.EPILOGUE, None, False),
    (_CHAPTER_WORD, LabelKind.CHAPTER, 2, False),
    (_STORY_WORD, LabelKind.CHAPTER, None, False),
    (_LEADING_NUMBER, LabelKind.CHAPTER, 1, True),
    (_LEADING_WORD, LabelKind.CHAPTER, 1, True),
)


def classify_label(label: str | None) -> tuple[LabelKind | None, int | None]:
    """The kind of section a TOC label names, and its chapter number when it has one."""
    text = normalize(label or "")
    for pattern, kind, group, required in _RULES:
        match = pattern.search(text)
        if match is None:
            continue
        number = parse_number(match.group(group)) if group else None
        if required and number is None:
            continue
        return kind, number
    return None, None
