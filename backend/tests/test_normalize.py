import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pipeline.normalize import normalize, tokens

# Non-ASCII characters are written as escapes so every test input is visible in review.

# --- One table per rule ------------------------------------------------------------------------

QUOTES = [
    ("\u2018Tis\u2019", "'tis'"),
    ("\u201cRun,\u201d she said.", '"run," she said.'),
    ("Elena\u2019s", "elena's"),
    ("\u201eLow\u201c", '"low"'),
    ("\u00abBonjour\u00bb", '"bonjour"'),
    ("don\u00b4t", "don't"),  # OCR reads the apostrophe as an acute accent
    ("don`t", "don't"),  # or as a backtick
    ("six\u2032 two\u2033", "six' two\""),
]

LIGATURES = [
    ("\ufb01nd", "find"),
    ("\ufb02ight", "flight"),
    ("e\ufb00ort", "effort"),
    ("o\ufb03ce", "office"),
    ("ba\ufb04e", "baffle"),
    ("\ufb06ar", "star"),
]

DASHES = [
    ("said\u2014and", "said - and"),
    ("said \u2014 and", "said - and"),
    ("said\u2013and", "said - and"),
    ("said--and", "said - and"),
    ("said -- and", "said - and"),
    ("said\u2014\u2014and", "said - and"),
    ("well\u2010known", "wellknown"),
    ("well\u2011known", "wellknown"),
    ("well-known", "wellknown"),
    ("mother-in-law", "motherinlaw"),
    ("1990-2000", "1990-2000"),  # not between letters: kept
]

HYPHENATION = [
    ("remem-\nbered", "remembered"),
    ("remem-  \n  bered", "remembered"),
    ("remem-\r\nbered", "remembered"),
    ("well-\nknown", "wellknown"),  # same as the book's "well-known" after the in-word rule
    ("remem\u00ad\nbered", "remembered"),  # soft hyphen at a line end
    ("remem\u00adbered", "remembered"),  # soft hyphen inside a word (EPUBs have these)
    ("pre- and post-war", "pre- and postwar"),  # no line break: not joined
]

CASE_AND_WHITESPACE = [
    ("Kael STOPPED", "kael stopped"),
    ("Stra\u00dfe", "strasse"),  # casefold, not lower
    ("  lots   of\tspace\n\nhere  ", "lots of space here"),
    ("non\u00a0breaking\u2009thin", "non breaking thin"),
    ("zero\u200bwidth\ufeff", "zerowidth"),
    ("ellipsis\u2026", "ellipsis..."),
    ("\uff26\uff55\uff4c\uff4c width", "full width"),
]

ACCENTS = [
    ("Zo\u00eb", "zo\u00eb"),
    ("cafe\u0301", "caf\u00e9"),  # decomposed accent composed, not removed
    ("Ren\u00c9E", "ren\u00e9e"),
]

ALL_RULES = QUOTES + LIGATURES + DASHES + HYPHENATION + CASE_AND_WHITESPACE + ACCENTS


@pytest.mark.parametrize(("text", "expected"), ALL_RULES)
def test_rules(text: str, expected: str) -> None:
    assert normalize(text) == expected


# --- OCR-like input against the book's text ----------------------------------------------------

BOOK = "\u201cI don\u2019t remember,\u201d Elena said\u2014and the well-known ballroom went quiet."

OCR_LIKE = [
    # Vision OCR of a printed page: line breaks, line-end hyphens, smart quotes.
    "\u201cI don\u2019t remem-\nber,\u201d Elena said\u2014and the well-\nknown ballroom\n"
    "went quiet.",
    # Kindle screenshot: straight quotes, a spaced dash, a stray break mid-sentence.
    '"I don\'t remember," Elena said - and the well-known\n ballroom went quiet.',
    # A typed em dash ("--").
    "\u201cI don\u2019t remember,\u201d Elena said -- and the well-known ballroom went quiet.",
]

TYPED = "i dont remember  elena said and the WELL KNOWN ballroom went quiet"


@pytest.mark.parametrize("text", OCR_LIKE)
def test_ocr_text_normalizes_like_the_book(text: str) -> None:
    assert normalize(text) == normalize(BOOK)


def test_typed_text_has_the_same_words_except_split_compounds() -> None:
    # The reader typed "well known" as two words; every other word matches the book exactly.
    book = tokens(BOOK)
    assert book == ["i", "dont", "remember", "elena", "said", "and", "the", "wellknown",
                    "ballroom", "went", "quiet"]  # fmt: skip
    assert tokens(TYPED) == [*book[:7], "well", "known", *book[8:]]


def test_ligature_in_book_matches_plain_ocr() -> None:
    assert normalize("the \ufb01rst \ufb02ight") == normalize("the first flight")


# --- tokens() ----------------------------------------------------------------------------------

TOKENS = [
    ("Don't stop!", ["dont", "stop"]),
    ("\u201cElena\u2019s,\u201d he said.", ["elenas", "he", "said"]),
    ("said\u2014and", ["said", "and"]),
    ("well-known", ["wellknown"]),
    ("Chapter 12: 1990-2000", ["chapter", "12", "1990", "2000"]),
    ("snake_case", ["snake", "case"]),
    ("", []),
    ("...!?", []),
]


@pytest.mark.parametrize(("text", "expected"), TOKENS)
def test_tokens(text: str, expected: list[str]) -> None:
    assert tokens(text) == expected


# --- Properties --------------------------------------------------------------------------------

# Characters the rules touch, mixed into arbitrary Unicode so edge cases get hit often:
# hyphens and dashes, invisible characters, quotes, ligatures, odd spaces and line breaks, and
# characters whose casefold or composition is tricky (sharp s, dotted I, Hangul jamo, combining
# acute, combining ypogegrammeni).
SPECIAL = list(
    "-\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u00ad\u200b\u200d\ufeff"
    "\u2018\u2019\u201c\u201d\u2032\u2033\u00b4`\u00ab\u00bb'\""
    "\ufb01\ufb02\ufb00\u2026\u00a0\u2009\u3000\n\r\t\u2028\x0b\x0c\x85"
    "\u00df\u0130\u1100\u1161\u0301\u0345aZ\u00e9"
)
TEXT = st.text(alphabet=st.one_of(st.characters(), st.sampled_from(SPECIAL)), max_size=80)


@settings(max_examples=2000)
@given(TEXT)
def test_normalize_is_idempotent(text: str) -> None:
    once = normalize(text)
    assert normalize(once) == once


@settings(max_examples=1000)
@given(TEXT)
def test_tokens_are_stable_under_normalization(text: str) -> None:
    assert tokens(normalize(text)) == tokens(text)


@settings(max_examples=1000)
@given(TEXT)
def test_output_has_no_line_breaks_or_padding(text: str) -> None:
    out = normalize(text)
    assert "\n" not in out
    assert "  " not in out
    assert out == out.strip()
