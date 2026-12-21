"""The matcher: OCR or typed text -> the paragraphs of the book it came from (PRODUCT.md §7).

How a position resolves ("Resolving a position"):

1. The text is normalized into words (``pipeline.normalize.tokens``) and its 5-word shingles are
   looked up in the book's shingle index. Hits that agree on the same offset into the book form
   a candidate window.
2. The words are aligned against each window with ``rapidfuzz``. A word counts as matched when
   it's equal or a typo/OCR slip away from the book's word.
3. A candidate is the first to last matched paragraph. The cutoff is the last one (bottom of
   the page; for a two-page spread, bottom of the right-hand page).
4. A short typed phrase with a typo has no intact shingle, so short inputs with no good
   candidate fall back to a fuzzy scan of the whole book.

Confidence ("Confidence -> UX", "Edge cases to cover") is honest about three things: too few
matched words is low (a blurry photo); a poor score is low (the wrong book); several places
that match about equally well is medium with the candidates listed (epigraphs, refrains).

The result holds paragraph positions and scores, never text. ``match`` is a pure function over a
``BookIndex``; ``Matcher`` loads indexes from Postgres on first use and keeps them in memory
(§12 "Data stores").
"""

import asyncio
import logging
import re
import time
from bisect import bisect_right
from collections import OrderedDict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from rapidfuzz import fuzz, process
from rapidfuzz.distance import OSA, Levenshtein
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db import Paragraph, ShingleIndex
from pipeline.normalize import NORMALIZATION_VERSION, tokens
from pipeline.shingles import (
    SHINGLE_SIZE,
    ShingleTable,
    book_words,
    build_shingles,
    shingle_hashes,
)

logger = logging.getLogger(__name__)

# Candidate windows aligned per match: the best few are enough, the rest are noise.
_MAX_WINDOWS = 6
# Inputs up to this many words get the whole-book scan when the shingles find nothing good.
_SCAN_MAX_WORDS = 30
# The scan compares against overlapping chunks of the book, each twice the longest scanned
# input, so any such input lies whole inside at least one chunk.
_SCAN_CHUNK = 2 * _SCAN_MAX_WORDS
_SCAN_STRIDE = _SCAN_MAX_WORDS
_SCAN_CUTOFF = 70  # rapidfuzz partial_ratio, 0-100
_SCAN_LIMIT = 8
# Rough size of a Kindle location, in characters of text. Only used to rank near-equal
# candidates when the footer has a location and no total.
_LOCATION_CHARS = 120
# The footer only reorders candidates it separates by more than this share of the book: Kindle
# percentages count front and back matter that ingestion drops, so they drift by a few points.
_HINT_MARGIN = 0.10


class MatchInput(StrEnum):
    PHOTO = "photo"  # OCR of a page photo or screenshot
    PHRASE = "phrase"  # typed by the reader, at least 5 words


class Confidence(StrEnum):
    HIGH = "high"  # one confirm card
    MEDIUM = "medium"  # candidates to choose from
    LOW = "low"  # retake, or enter the position by hand


@dataclass(frozen=True, slots=True)
class MatchThresholds:
    """Starting values, tuned against the locate test set (§7). Set from ``BOOKAPP_MATCH_*``."""

    high: float = 0.8  # share of the input's words matched for high confidence
    medium: float = 0.5  # below this is low
    min_words_photo: int = 8  # "fewer than about 8 matched words counts as low"
    min_words_phrase: int = 4  # a phrase is at least 5 words; one may be plain wrong
    # Another place is a rival when it matches at least this share of the best one's words.
    rival_ratio: float = 0.85
    max_candidates: int = 3


DEFAULT_THRESHOLDS = MatchThresholds()


@dataclass(frozen=True, slots=True)
class Candidate:
    """A run of paragraphs the text matches. No text: positions and a score only."""

    first_seq: int
    last_seq: int  # the cutoff: bottom of the page
    confidence: float  # 0-1: the share of the input's words found here
    matched_words: int


@dataclass(frozen=True, slots=True)
class MatchResult:
    band: Confidence
    candidates: tuple[Candidate, ...]  # best first; empty when the band is low


@dataclass(frozen=True, slots=True)
class BookIndex:
    """One book in the matcher's memory: its word stream, paragraph starts and shingle index."""

    book_id: str
    words: tuple[str, ...]
    paragraph_seqs: tuple[int, ...]
    paragraph_starts: tuple[int, ...]  # word position each paragraph starts at
    shingles: ShingleTable
    chunks: tuple[str, ...]  # overlapping runs of words, for the whole-book scan
    char_count: int

    @classmethod
    def build(
        cls,
        book_id: str,
        paragraphs: Iterable[tuple[int, str]],
        shingles: ShingleTable | None = None,
    ) -> "BookIndex":
        """From ``(seq, norm)`` in reading order. ``shingles`` is the stored index, if any.

        A stored index that doesn't fit these words (wrong count) is rebuilt, not trusted.
        """
        rows = list(paragraphs)
        words, starts = book_words(norm for _, norm in rows)
        if shingles is None or len(shingles) != max(0, len(words) - SHINGLE_SIZE + 1):
            shingles = build_shingles(words)
        chunks = tuple(
            " ".join(words[start : start + _SCAN_CHUNK])
            for start in range(0, len(words), _SCAN_STRIDE)
        )
        return cls(
            book_id=book_id,
            words=tuple(words),
            paragraph_seqs=tuple(seq for seq, _ in rows),
            paragraph_starts=tuple(starts),
            shingles=shingles,
            chunks=chunks,
            char_count=sum(len(word) + 1 for word in words),
        )

    def seq_at(self, position: int) -> int:
        """The paragraph that holds the word at ``position``."""
        return self.paragraph_seqs[bisect_right(self.paragraph_starts, position) - 1]


@dataclass(frozen=True, slots=True)
class _Span:
    """An alignment: input words ``q_first..q_last`` found at book words ``b_first..b_last``."""

    q_first: int
    q_last: int
    b_first: int
    b_last: int
    matched: int


def match(
    index: BookIndex,
    text: str,
    footer_hint: str | None = None,
    *,
    kind: MatchInput = MatchInput.PHOTO,
    thresholds: MatchThresholds = DEFAULT_THRESHOLDS,
) -> MatchResult:
    """Where ``text`` sits in the book. ``text`` is raw: OCR with its line breaks, or as typed.

    ``footer_hint`` is a Kindle footer ("Location 2345", "42%"). It only orders candidates that
    match about equally well; it never makes a match more confident.
    """
    started = time.perf_counter()
    query = tokens(text)
    result = _match(index, query, footer_hint, kind, thresholds)
    # Counts and timings only: the text itself is never logged.
    logger.info(
        "match %s: %s of %d words -> %s, %d candidate(s), %.1f ms",
        index.book_id,
        kind.value,
        len(query),
        result.band.value,
        len(result.candidates),
        (time.perf_counter() - started) * 1000,
    )
    return result


def _match(
    index: BookIndex,
    query: list[str],
    footer_hint: str | None,
    kind: MatchInput,
    thresholds: MatchThresholds,
) -> MatchResult:
    low = MatchResult(Confidence.LOW, ())
    if len(query) < SHINGLE_SIZE or not index.words:
        return low
    good = thresholds.medium * len(query)
    spans = _from_shingles(index, query)
    if len(query) <= _SCAN_MAX_WORDS and not any(span.matched >= good for span in spans):
        spans += _from_scan(index, query)
    spans = sorted(_merge(spans, len(query)), key=lambda span: (-span.matched, span.b_first))
    if not spans:
        return low

    best = spans[0]
    min_words = (
        thresholds.min_words_photo if kind is MatchInput.PHOTO else thresholds.min_words_phrase
    )
    if best.matched < min_words or best.matched < good:
        return low

    rivals = [
        span
        for span in spans
        if span.matched >= thresholds.rival_ratio * best.matched and span.matched >= good
    ]
    rivals = _by_hint(rivals, index, footer_hint)
    candidates = _candidates(index, rivals, len(query))[: thresholds.max_candidates]
    if len(candidates) > 1:
        return MatchResult(Confidence.MEDIUM, candidates)
    band = Confidence.HIGH if candidates[0].confidence >= thresholds.high else Confidence.MEDIUM
    return MatchResult(band, candidates)


def _from_shingles(index: BookIndex, query: Sequence[str]) -> list[_Span]:
    """Align against the windows the shingle index points at."""
    # A hit at book position p for the shingle at input position i sits on offset p - i. A page
    # of text keeps roughly one offset; it shifts a little where OCR drops or adds words.
    hits = sorted(
        (position - at, at)
        for at, shingle in enumerate(shingle_hashes(query))
        for position in index.shingles.lookup(shingle)
    )
    if not hits:
        return []
    tolerance = 12 + len(query) // 8
    groups: list[tuple[int, int, set[int]]] = []  # lowest offset, highest offset, input positions
    for offset, at in hits:
        if groups and offset - groups[-1][1] <= tolerance:
            low, _, seen = groups[-1]
            seen.add(at)
            groups[-1] = (low, offset, seen)
        else:
            groups.append((offset, offset, {at}))
    groups.sort(key=lambda group: -len(group[2]))

    slack = 8 + len(query) // 10
    spans = []
    for low, high, _ in groups[:_MAX_WINDOWS]:
        span = _align(index, query, low - slack, high + len(query) + slack)
        if span is not None:
            spans.append(span)
    return spans


def _from_scan(index: BookIndex, query: Sequence[str]) -> list[_Span]:
    """Fuzzy-scan the whole book for a short input (a typed phrase with typos)."""
    found = process.extract(
        " ".join(query),
        index.chunks,
        scorer=fuzz.partial_ratio,
        score_cutoff=_SCAN_CUTOFF,
        limit=_SCAN_LIMIT,
    )
    spans = []
    for _, _, chunk in found:
        start = chunk * _SCAN_STRIDE
        span = _align(index, query, start, start + _SCAN_CHUNK)
        if span is not None:
            spans.append(span)
    return spans


def _align(index: BookIndex, query: Sequence[str], start: int, end: int) -> _Span | None:
    """Align the input's words with book words ``start..end`` and keep the solid part."""
    start = max(0, start)
    window = index.words[start:end]
    pairs: list[tuple[int, int]] = []  # (input position, window position) of matched words
    for op in Levenshtein.opcodes(query, window):
        if op.tag == "equal":
            pairs.extend(
                zip(range(op.src_start, op.src_end), range(op.dest_start, op.dest_end), strict=True)
            )
        elif op.tag == "replace":
            pairs.extend(
                (at, position)
                for at, position in zip(
                    range(op.src_start, op.src_end), range(op.dest_start, op.dest_end), strict=False
                )
                if _close(query[at], window[position])
            )
    # The ends of the match decide the cutoff, so they must be solid: a matched word next to
    # another matched word. A lone common word ("the") past the page's end doesn't count.
    solid = [
        k
        for k, (at, position) in enumerate(pairs)
        if (k > 0 and pairs[k - 1] == (at - 1, position - 1))
        or (k + 1 < len(pairs) and pairs[k + 1] == (at + 1, position + 1))
    ]
    if not solid:
        return None
    first, last = solid[0], solid[-1]
    q_first, w_first = pairs[first]
    q_last, w_last = pairs[last]
    matched = last - first + 1
    # The alignment may have paired an edge word with the same word elsewhere in the window (it
    # costs the same). Take back the words that directly continue the match.
    while q_first > 0 and w_first > 0 and _same(query[q_first - 1], window[w_first - 1]):
        q_first, w_first, matched = q_first - 1, w_first - 1, matched + 1
    while (
        q_last + 1 < len(query)
        and w_last + 1 < len(window)
        and _same(query[q_last + 1], window[w_last + 1])
    ):
        q_last, w_last, matched = q_last + 1, w_last + 1, matched + 1
    return _Span(
        q_first=q_first,
        q_last=q_last,
        b_first=start + w_first,
        b_last=start + w_last,
        matched=matched,
    )


def _same(typed: str, word: str) -> bool:
    return typed == word or _close(typed, word)


def _close(typed: str, word: str) -> bool:
    """Whether ``typed`` is a typo or OCR slip of ``word``: one edit, or two in a long word."""
    longest = max(len(typed), len(word))
    if longest <= 2:  # noqa: PLR2004 - "a" and "i" aren't typos of each other
        return False
    allowed = 1 if longest <= 5 else 2  # noqa: PLR2004
    # OSA counts swapped neighbours ("teh") as one edit.
    return OSA.distance(typed, word, score_cutoff=allowed) <= allowed


def _merge(spans: list[_Span], query_length: int) -> list[_Span]:
    """Join spans that are one place in the book.

    Two spans next to each other in the book are either the same match found twice (they use
    the same input words: keep the better one) or two parts of one page or spread (different
    input words: join them). OCR can read a spread's right-hand page first, which lands here.
    """
    gap = 20 + query_length // 4
    merged: list[_Span] = []
    for span in sorted(spans, key=lambda span: span.b_first):
        last = merged[-1] if merged else None
        if last is None or span.b_first > last.b_last + gap:
            merged.append(span)
            continue
        shared = min(span.q_last, last.q_last) - max(span.q_first, last.q_first) + 1
        smaller = min(span.q_last - span.q_first, last.q_last - last.q_first) + 1
        if 2 * shared > smaller:
            merged[-1] = max(last, span, key=lambda each: each.matched)
        else:
            merged[-1] = _Span(
                q_first=min(span.q_first, last.q_first),
                q_last=max(span.q_last, last.q_last),
                b_first=min(span.b_first, last.b_first),
                b_last=max(span.b_last, last.b_last),
                matched=min(query_length, span.matched + last.matched - max(shared, 0)),
            )
    return merged


def _candidates(
    index: BookIndex, spans: Iterable[_Span], query_length: int
) -> tuple[Candidate, ...]:
    # One per last paragraph: that's the position the reader picks, so two would look the same.
    found: dict[int, Candidate] = {}
    for span in spans:
        candidate = Candidate(
            first_seq=index.seq_at(span.b_first),
            last_seq=index.seq_at(span.b_last),
            confidence=round(min(1.0, span.matched / query_length), 3),
            matched_words=span.matched,
        )
        found.setdefault(candidate.last_seq, candidate)
    return tuple(found.values())


_X_OF_Y = re.compile(r"(?:loc(?:ation)?|page|p)\.?\s*(\d[\d,]*)\s*(?:of|/)\s*(\d[\d,]*)", re.I)
_PERCENT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")
_LOCATION = re.compile(r"loc(?:ation)?\.?\s*(\d[\d,]*)", re.I)


def footer_fraction(footer_hint: str | None, char_count: int) -> float | None:
    """How far into the book a Kindle footer says the page is (0-1), or None if it doesn't say.

    Reads "Location 2345 of 6000", "Page 87 of 320", "42%" and a bare "Location 2345" (a rough
    estimate from the book's length).
    """
    if not footer_hint:
        return None
    fraction: float | None = None
    if found := _X_OF_Y.search(footer_hint):
        total = _number(found[2])
        fraction = _number(found[1]) / total if total else None
    elif found := _PERCENT.search(footer_hint):
        fraction = float(found[1]) / 100
    elif (found := _LOCATION.search(footer_hint)) and char_count:
        fraction = min(1.0, _number(found[1]) * _LOCATION_CHARS / char_count)
    if fraction is None or not 0 <= fraction <= 1:
        return None
    return fraction


def _number(digits: str) -> int:
    return int(digits.replace(",", ""))


def _by_hint(rivals: list[_Span], index: BookIndex, footer_hint: str | None) -> list[_Span]:
    """Put the rival nearest the footer's position first, when the footer clearly picks one."""
    fraction = footer_fraction(footer_hint, index.char_count)
    if fraction is None or len(rivals) < 2:  # noqa: PLR2004
        return rivals

    def distance(span: _Span) -> float:
        return abs(span.b_first / len(index.words) - fraction)

    nearest, runner_up = sorted(rivals, key=distance)[:2]
    if distance(runner_up) - distance(nearest) <= _HINT_MARGIN:
        return rivals
    return sorted(rivals, key=distance)


class BookNotFoundError(LookupError):
    """The book has no paragraphs to match against."""


async def load_index(session: AsyncSession, book_id: str) -> BookIndex:
    """Read a book's words and stored shingle index from Postgres. Raises ``BookNotFoundError``."""
    rows = (
        await session.execute(
            select(Paragraph.seq, Paragraph.norm)
            .where(Paragraph.book_id == book_id)
            .order_by(Paragraph.seq)
        )
    ).all()
    if not rows:
        msg = f"{book_id} isn't in the catalog"
        raise BookNotFoundError(msg)
    stored = await session.get(ShingleIndex, book_id)
    shingles = None
    if (
        stored is not None
        and stored.shingle_size == SHINGLE_SIZE
        and stored.normalization_version == NORMALIZATION_VERSION
    ):
        shingles = ShingleTable.unpack(stored.hashes, stored.positions)
    else:
        # Books added before the index existed, or built with older rules: still matchable.
        logger.warning("%s has no current shingle index; building it in memory", book_id)
    paragraphs = [(seq, norm) for seq, norm in rows]
    return await asyncio.to_thread(BookIndex.build, book_id, paragraphs, shingles)


class Matcher:
    """Matches against books held in memory, loading each from Postgres the first time.

    Keeps the ``max_books`` most recently used (about 3 MB for a 90,000-word novel).
    """

    def __init__(
        self, thresholds: MatchThresholds = DEFAULT_THRESHOLDS, *, max_books: int = 32
    ) -> None:
        if max_books < 1:
            msg = "the matcher must keep at least one book"
            raise ValueError(msg)
        self._thresholds = thresholds
        self._max_books = max_books
        self._books: OrderedDict[str, BookIndex] = OrderedDict()
        self._loading = asyncio.Lock()

    @property
    def loaded(self) -> tuple[str, ...]:
        """The books in memory, least recently used first."""
        return tuple(self._books)

    def forget(self, book_id: str) -> None:
        """Drop a book from memory, because it was deleted."""
        self._books.pop(book_id, None)

    async def index(self, session: AsyncSession, book_id: str) -> BookIndex:
        async with self._loading:  # one load at a time, so a book is never loaded twice
            if book_id not in self._books:
                self._books[book_id] = await load_index(session, book_id)
                while len(self._books) > self._max_books:
                    self._books.popitem(last=False)
            self._books.move_to_end(book_id)
            return self._books[book_id]

    async def match(
        self,
        session: AsyncSession,
        book_id: str,
        text: str,
        footer_hint: str | None = None,
        *,
        kind: MatchInput = MatchInput.PHOTO,
    ) -> MatchResult:
        index = await self.index(session, book_id)
        # CPU-bound: keep the event loop free.
        return await asyncio.to_thread(
            match, index, text, footer_hint, kind=kind, thresholds=self._thresholds
        )
