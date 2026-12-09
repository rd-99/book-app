"""The matcher on test book 1, kept at the repo root. Local only: EPUBs are gitignored, so the
tests are skipped when the file isn't there. Assertions use positions and timings, never text.

Run with ``-s --log-cli-level=INFO`` to see each match's time (RUT-19: under 1 s).
"""

import logging
import time
from functools import cache
from pathlib import Path

import pytest

from pipeline.epub import parse_epub
from pipeline.matcher import BookIndex, Confidence, MatchInput, match
from tests.test_matcher import ocr

REPO_ROOT = Path(__file__).resolve().parents[2]
TWISTED_LOVE = "Twisted_Love.epub"
PAGE_WORDS = 300
MAX_SECONDS = 1.0  # PRODUCT.md §7: under 1 s from server match to response

logger = logging.getLogger(__name__)


@cache
def book() -> tuple[BookIndex, tuple[str, ...]]:
    path = REPO_ROOT / TWISTED_LOVE
    if not path.exists():
        pytest.skip(f"{TWISTED_LOVE} isn't in the repo root (local-only test)")
    parsed = parse_epub(path)
    started = time.perf_counter()
    index = BookIndex.build("bk_twisted", ((p.seq, p.norm) for p in parsed.paragraphs))
    logger.info(
        "indexed %d words in %.0f ms", len(index.words), (time.perf_counter() - started) * 1000
    )
    return index, tuple(p.text for p in parsed.paragraphs)


def pages(texts: tuple[str, ...], count: int) -> list[tuple[int, int, str]]:
    """``count`` page-sized runs of paragraphs spread over the book: (first seq, last seq, text)."""
    found = []
    for k in range(count):
        first = 1 + k * (len(texts) - 40) // count
        last, total = first, len(texts[first - 1].split())
        while total < PAGE_WORDS:
            last += 1
            total += len(texts[last - 1].split())
        found.append((first, last, "\n".join(texts[first - 1 : last])))
    return found


def timed_match(index: BookIndex, text: str, **options: MatchInput) -> tuple[object, float]:
    started = time.perf_counter()
    result = match(index, text, **options)
    return result, time.perf_counter() - started


def test_clear_and_noisy_pages_resolve_in_under_a_second() -> None:
    index, texts = book()
    slowest = 0.0
    for number, (first, last, text) in enumerate(pages(texts, 40)):
        clear, seconds = timed_match(index, text)
        slowest = max(slowest, seconds)
        assert clear.band is Confidence.HIGH, (first, last)
        assert [(c.first_seq, c.last_seq) for c in clear.candidates] == [(first, last)]

        noisy, seconds = timed_match(index, ocr(text, number))
        slowest = max(slowest, seconds)
        assert noisy.band is Confidence.HIGH, (first, last)
        (found,) = noisy.candidates
        # Noise can eat a one-word paragraph at an edge, but the cutoff never moves forward.
        assert last - 1 <= found.last_seq <= last, (first, last)
        assert first <= found.first_seq <= first + 1, (first, last)
    logger.info("slowest page match: %.1f ms", slowest * 1000)
    assert slowest < MAX_SECONDS


def test_a_typed_phrase_with_a_typo_resolves_in_under_a_second() -> None:
    index, texts = book()
    slowest, resolved, tried = 0.0, 0, 0
    for first, _, _ in pages(texts, 40):
        seq, words = next(
            (seq, texts[seq - 1].split())
            for seq in range(first, len(texts))
            if len(texts[seq - 1].split()) >= 20
        )
        phrase = words[6:13]
        phrase[3] = phrase[3][:-1] + "x"  # a typo in the middle: no intact 5-word run is left
        result, seconds = timed_match(index, " ".join(phrase), kind=MatchInput.PHRASE)
        slowest = max(slowest, seconds)
        tried += 1
        # A common phrase can sit in several places (medium): the right one must be offered.
        resolved += any(c.first_seq <= seq <= c.last_seq for c in result.candidates)
    logger.info("slowest phrase match: %.1f ms; %d of %d resolved", slowest * 1000, resolved, tried)
    assert slowest < MAX_SECONDS
    assert resolved >= tried * 0.9


def test_a_page_of_another_book_is_low() -> None:
    index, _ = book()
    other = REPO_ROOT / "Dante's_Inferno-Dante_Alighieri.epub"
    if not other.exists():
        pytest.skip("the second book isn't in the repo root (local-only test)")
    texts = tuple(p.text for p in parse_epub(other).paragraphs)
    for first, last, text in pages(texts, 20):
        assert match(index, text).band is Confidence.LOW, (first, last)
        assert match(index, ocr(text, first)).band is Confidence.LOW, (first, last)
