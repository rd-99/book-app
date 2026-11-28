"""Text normalization shared by book text, OCR text and typed text (PRODUCT.md section 7).

The output is a comparison key, never shown to anyone. Book paragraphs, Vision OCR of a page and
a phrase the reader types all go through ``normalize``, so they compare cleanly:

1. Line breaks unified; curly quotes, primes and guillemets made straight; every hyphen and
   dash variant mapped to an ASCII hyphen (hyphens) or one long-dash marker (en, em, figure
   dashes, horizontal bar, minus sign).
2. Invisible characters removed: soft hyphens, zero-width spaces and joiners, BOM, other
   format and control characters.
3. Unicode NFKC + casefold: ligatures become plain letters ("fi" ligature -> "fi"), full-width
   forms become ASCII, the ellipsis character becomes "...", everything is lowercased.
   Accents are kept: Vision keeps them, and so does the book.
4. Line-end hyphenation rejoined: "remem-" + line break + "bered" -> "remembered". This needs
   the line breaks, so clients send OCR text with its line breaks intact.
5. Hyphens between letters removed everywhere: "well-known" -> "wellknown". A line-end hyphen
   can't tell "remem-/bered" from "well-/known" without a dictionary; removing every in-word
   hyphen on all sides makes both cases match without guessing.
6. Long dashes and "--" unified to " - " (a spaced hyphen), so "said<em dash>and" and
   "said <em dash> and" match.
7. Whitespace collapsed to single spaces and trimmed.

``normalize`` is idempotent. ``tokens`` gives the words the matcher builds 5-word shingles from.
Pure functions, no I/O.
"""

import re
import unicodedata

# Stored with every shingle index (RUT-15). Bump it whenever the output of normalize() or
# tokens() changes, so indexes built with the old rules get rebuilt instead of silently
# mismatching.
NORMALIZATION_VERSION = 1

_LONG_DASH = "\u2014"  # internal marker (em dash); the output uses a spaced hyphen

_TRANSLATE = str.maketrans(
    {
        # Line breaks of every kind -> \n (the line-end hyphen rule needs them).
        "\r": "\n",
        "\x0b": "\n",
        "\x0c": "\n",
        "\x85": "\n",
        "\u2028": "\n",  # line separator
        "\u2029": "\n",  # paragraph separator
        # Single quotes, apostrophes and primes -> '
        "\u2018": "'",  # left single quotation mark
        "\u2019": "'",  # right single quotation mark
        "\u201a": "'",  # single low-9 quotation mark
        "\u201b": "'",  # single high-reversed-9 quotation mark
        "\u2032": "'",  # prime
        "\u2035": "'",  # reversed prime
        "\u02bc": "'",  # modifier letter apostrophe
        "\u00b4": "'",  # acute accent (OCR reads apostrophes as acute accents)
        "`": "'",  # grave accent (and as backticks)
        "\u2039": "'",  # single left-pointing angle quotation mark
        "\u203a": "'",  # single right-pointing angle quotation mark
        # Double quotes and primes -> "
        "\u201c": '"',  # left double quotation mark
        "\u201d": '"',  # right double quotation mark
        "\u201e": '"',  # double low-9 quotation mark
        "\u201f": '"',  # double high-reversed-9 quotation mark
        "\u2033": '"',  # double prime
        "\u2036": '"',  # reversed double prime
        "\u00ab": '"',  # left-pointing double angle quotation mark
        "\u00bb": '"',  # right-pointing double angle quotation mark
        # Hyphens -> -
        "\u2010": "-",  # hyphen
        "\u2011": "-",  # non-breaking hyphen
        "\u2043": "-",  # hyphen bullet
        "\ufe63": "-",  # small hyphen-minus
        "\uff0d": "-",  # full-width hyphen-minus
        # Long dashes -> one marker, turned into " - " below
        "\u2012": _LONG_DASH,  # figure dash
        "\u2013": _LONG_DASH,  # en dash
        "\u2014": _LONG_DASH,  # em dash
        "\u2015": _LONG_DASH,  # horizontal bar
        "\u2212": _LONG_DASH,  # minus sign
        "\u2e3a": _LONG_DASH,  # two-em dash
        "\u2e3b": _LONG_DASH,  # three-em dash
        "\ufe58": _LONG_DASH,  # small em dash
    }
)

_LETTER = r"[^\W\d_]"
# A soft hyphen at a line end is still a line-end hyphen; elsewhere it's just removed.
_SOFT_HYPHEN_AT_LINE_END = re.compile(r"\u00ad(?=[^\S\n]*\n)")
_LINE_END_HYPHEN = re.compile(rf"({_LETTER})-[^\S\n]*\n\s*({_LETTER})")
_IN_WORD_HYPHEN = re.compile(rf"(?<={_LETTER})-(?={_LETTER})")
_DOUBLE_HYPHEN = re.compile(r"-{2,}")
_LONG_DASH_RUN = re.compile(rf"\s*{_LONG_DASH}[\s{_LONG_DASH}]*")
_WHITESPACE = re.compile(r"\s+")
_APOSTROPHE = re.compile(r"'")
_WORD = re.compile(r"[^\W_]+")


def _is_invisible(char: str) -> bool:
    """Format characters (soft hyphen, zero-width, BOM, bidi marks) and non-space controls."""
    category = unicodedata.category(char)
    return category == "Cf" or (category == "Cc" and not char.isspace())


def _nfkc_casefold(text: str) -> str:
    # NFKC both sides of casefold: casefold can produce decomposed sequences NFKC recomposes.
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold())


def normalize(text: str) -> str:
    """The comparison form of ``text``: see the module docstring for the rules."""
    text = text.replace("\r\n", "\n").translate(_TRANSLATE)
    text = _SOFT_HYPHEN_AT_LINE_END.sub("-", text)
    text = "".join(char for char in text if not _is_invisible(char))
    text = _nfkc_casefold(text).translate(_TRANSLATE)  # NFKC can surface new dash/quote forms
    text = _LINE_END_HYPHEN.sub(r"\1\2", text)
    text = _DOUBLE_HYPHEN.sub(_LONG_DASH, text)
    text = _IN_WORD_HYPHEN.sub("", text)
    text = _LONG_DASH_RUN.sub(" - ", text)
    # Removing hyphens can join characters NFKC composes (e.g. Hangul jamo): settle that last.
    text = unicodedata.normalize("NFKC", text)
    return _WHITESPACE.sub(" ", text).strip()


def tokens(text: str) -> list[str]:
    """The words of ``normalize(text)``, punctuation dropped.

    Apostrophes are dropped inside words too (``don't`` -> ``dont``), because readers often
    type phrases without them (PRODUCT.md section 7: typed phrases tolerate missing punctuation).
    """
    return _WORD.findall(_APOSTROPHE.sub("", normalize(text)))
