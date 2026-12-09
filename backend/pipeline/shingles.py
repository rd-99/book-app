"""The shingle index: where every 5-word run of a book starts (PRODUCT.md §7).

A book is one stream of words (``pipeline.normalize.tokens`` of each paragraph, in reading
order). A shingle is ``SHINGLE_SIZE`` consecutive words of that stream; shingles run across
paragraph breaks, because a photographed page does too. The index maps a 64-bit hash of each
shingle to the word position it starts at, so the matcher can find where a page of OCR text
sits in the book without scanning it.

It's built once at ingestion and stored in Postgres as two packed arrays sorted by hash (about
12 bytes per word of the book), then loaded into the matcher's memory on first use (§12 "Data
stores"). Hashes only: the stored index contains no book text.
"""

import hashlib
import sys
from array import array
from bisect import bisect_left
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from pipeline.normalize import tokens

# Changing this, or shingle_hash, makes stored indexes stale: the matcher rebuilds them.
SHINGLE_SIZE = 5

_HASHES = "Q"  # unsigned 64-bit
_POSITIONS = "I"  # unsigned 32-bit
_HASH_BYTES = 8
_POSITION_BYTES = 4
if array(_HASHES).itemsize != _HASH_BYTES or array(_POSITIONS).itemsize != _POSITION_BYTES:
    msg = "the shingle index needs 8-byte 'Q' and 4-byte 'I' arrays"  # pragma: no cover
    raise ImportError(msg)  # pragma: no cover


def shingle_hash(words: Sequence[str]) -> int:
    """A stable 64-bit hash of a run of words (the same on every machine and Python run)."""
    digest = hashlib.blake2b(" ".join(words).encode(), digest_size=_HASH_BYTES).digest()
    return int.from_bytes(digest, "little")


def shingle_hashes(words: Sequence[str]) -> list[int]:
    """The hash of the shingle starting at each word: ``len(words) - SHINGLE_SIZE + 1`` of them."""
    return [
        shingle_hash(words[start : start + SHINGLE_SIZE])
        for start in range(len(words) - SHINGLE_SIZE + 1)
    ]


def book_words(norms: Iterable[str]) -> tuple[list[str], list[int]]:
    """A book's word stream, and the position each paragraph starts at.

    ``norms`` are the paragraphs' normalized text in reading order. A paragraph with no words
    (an ornament) starts where the next one does. Words are interned: a novel repeats a few
    thousand distinct words, so the stream costs a pointer per word instead of a string.
    """
    words: list[str] = []
    starts: list[int] = []
    for norm in norms:
        starts.append(len(words))
        words.extend(sys.intern(word) for word in tokens(norm))
    return words, starts


@dataclass(frozen=True, slots=True)
class ShingleTable:
    """Shingle hashes in ascending order, each with the word position its shingle starts at."""

    hashes: array[int]
    positions: array[int]

    def __len__(self) -> int:
        return len(self.hashes)

    def lookup(self, shingle: int) -> list[int]:
        """Every position where a shingle with this hash starts (usually none or one)."""
        found = []
        at = bisect_left(self.hashes, shingle)
        while at < len(self.hashes) and self.hashes[at] == shingle:
            found.append(self.positions[at])
            at += 1
        return found

    def pack(self) -> tuple[bytes, bytes]:
        """``(hashes, positions)`` as little-endian bytes, for Postgres."""
        return _to_bytes(self.hashes), _to_bytes(self.positions)

    @classmethod
    def unpack(cls, hashes: bytes, positions: bytes) -> "ShingleTable":
        if len(hashes) % _HASH_BYTES or len(hashes) // _HASH_BYTES != len(positions) // (
            _POSITION_BYTES
        ):
            msg = "the stored shingle index is damaged: its hashes and positions don't line up"
            raise ValueError(msg)
        return cls(_from_bytes(_HASHES, hashes), _from_bytes(_POSITIONS, positions))


def build_shingles(words: Sequence[str]) -> ShingleTable:
    """The index of a word stream. A book shorter than one shingle has an empty index."""
    pairs = sorted((shingle, position) for position, shingle in enumerate(shingle_hashes(words)))
    return ShingleTable(
        array(_HASHES, [shingle for shingle, _ in pairs]),
        array(_POSITIONS, [position for _, position in pairs]),
    )


def _to_bytes(values: array[int]) -> bytes:
    if sys.byteorder == "big":  # pragma: no cover
        values = array(values.typecode, values)
        values.byteswap()
    return values.tobytes()


def _from_bytes(typecode: str, data: bytes) -> array[int]:
    values = array(typecode)
    values.frombytes(data)
    if sys.byteorder == "big":  # pragma: no cover
        values.byteswap()
    return values
