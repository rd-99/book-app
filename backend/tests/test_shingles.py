"""The shingle index: hashing, lookup and the packed form stored in Postgres (PRODUCT.md §7)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pipeline.shingles import (
    SHINGLE_SIZE,
    ShingleTable,
    book_words,
    build_shingles,
    shingle_hash,
    shingle_hashes,
)

WORDS = [
    "it",
    "was",
    "the",
    "best",
    "of",
    "times",
    "it",
    "was",
    "the",
    "worst",
    "of",
    "times",
    "it",
    "was",
    "the",
    "best",
    "of",
    "times",
]


def test_the_hash_is_stable_across_runs_and_machines() -> None:
    # Stored indexes depend on this value: changing shingle_hash makes every one of them stale.
    assert shingle_hash(["it", "was", "the", "best", "of"]) == 7_718_327_752_538_460_673
    assert shingle_hash(["it", "was", "the", "best", "of"]) != shingle_hash(
        ["it", "was", "the", "best", "off"]
    )


def test_one_shingle_starts_at_each_word_that_has_four_after_it() -> None:
    assert len(shingle_hashes(WORDS)) == len(WORDS) - SHINGLE_SIZE + 1
    assert shingle_hashes(WORDS[:4]) == []
    assert len(build_shingles(WORDS[:4])) == 0
    assert len(build_shingles([])) == 0


def test_lookup_finds_every_place_a_shingle_starts() -> None:
    table = build_shingles(WORDS)
    assert table.lookup(shingle_hash(["it", "was", "the", "best", "of"])) == [0, 12]
    assert table.lookup(shingle_hash(["it", "was", "the", "worst", "of"])) == [6]
    assert table.lookup(shingle_hash(["of", "times", "it", "was", "the"])) == [4, 10]
    assert table.lookup(shingle_hash(["it", "was", "the", "best", "off"])) == []
    assert table.lookup(0) == []
    assert table.lookup(2**64 - 1) == []
    assert list(table.hashes) == sorted(table.hashes)


@given(st.lists(st.sampled_from(["a", "b", "c", "dd", "eee"]), max_size=60))
def test_pack_round_trips(words: list[str]) -> None:
    table = build_shingles(words)
    hashes, positions = table.pack()
    assert len(hashes) == 8 * len(table)
    assert len(positions) == 4 * len(table)
    assert ShingleTable.unpack(hashes, positions) == table
    assert sorted(table.positions) == list(range(len(table)))
    for position in range(len(table)):
        assert position in table.lookup(shingle_hash(words[position : position + SHINGLE_SIZE]))


@pytest.mark.parametrize(
    ("hashes", "positions"),
    [(b"\0" * 8, b""), (b"\0" * 7, b"\0" * 4), (b"\0" * 16, b"\0" * 4), (b"", b"\0" * 4)],
)
def test_a_damaged_stored_index_is_refused(hashes: bytes, positions: bytes) -> None:
    with pytest.raises(ValueError, match="damaged"):
        ShingleTable.unpack(hashes, positions)


def test_book_words_runs_across_paragraphs() -> None:
    words, starts = book_words(['"stop."', "* * *", '"make me."', "she didn't move at all"])
    assert words == ["stop", "make", "me", "she", "didnt", "move", "at", "all"]
    assert starts == [0, 1, 1, 3]  # the ornament has no words: it starts where the next one does
    assert len(build_shingles(words)) == 4
