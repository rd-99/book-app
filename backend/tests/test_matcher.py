"""The matcher on synthetic books with synthetic noise (PRODUCT.md §7 "Resolving a position",
"Confidence -> UX", "Edge cases to cover"). No database and no real book text.
"""

import logging
import random
from functools import cache

import pytest

from pipeline.matcher import (
    BookIndex,
    Candidate,
    Confidence,
    MatchInput,
    MatchResult,
    MatchThresholds,
    footer_fraction,
    match,
)
from pipeline.normalize import normalize, tokens

COMMON = ["the", "a", "and", "of", "to", "in", "she", "he", "was", "it", "don't", "couldn't"]
SYLLABLES = ["ka", "lo", "mi", "ren", "tas", "vu", "del", "shi", "bor", "nev", "qua", "zel", "or"]
EPIGRAPH = "Every river remembers the mountain that first let it go."
HEADER = "A SYNTHETIC BOOK"


@cache
def vocabulary() -> tuple[str, ...]:
    rng = random.Random(7)  # noqa: S311
    made_up = {"".join(rng.choices(SYLLABLES, k=rng.randint(2, 4))) for _ in range(900)}
    return tuple(sorted(made_up))


def sentence(rng: random.Random, length: int) -> str:
    words = [
        rng.choice(COMMON) if rng.random() < 0.3 else rng.choice(vocabulary())
        for _ in range(length)
    ]
    return " ".join(words).capitalize() + rng.choice([".", ".", "!", "?"])


def paragraph(rng: random.Random) -> str:
    if rng.random() < 0.2:
        return f"“{sentence(rng, rng.randint(1, 4))}”"
    return " ".join(sentence(rng, rng.randint(6, 18)) for _ in range(rng.randint(1, 6)))


@cache
def book_text(
    seed: int = 1, count: int = 600, epigraph_at: tuple[int, ...] = ()
) -> tuple[str, ...]:
    """Paragraph texts of a made-up book; ``epigraph_at`` are seqs that hold the same epigraph."""
    rng = random.Random(seed)  # noqa: S311
    texts = [paragraph(rng) for _ in range(count)]
    for seq in epigraph_at:
        texts[seq - 1] = EPIGRAPH
    return tuple(texts)


@cache
def book(seed: int = 1, count: int = 600, epigraph_at: tuple[int, ...] = ()) -> BookIndex:
    texts = book_text(seed, count, epigraph_at)
    return BookIndex.build(
        f"bk_test{seed}", ((seq, normalize(text)) for seq, text in enumerate(texts, start=1))
    )


def page(first: int, last: int, *, seed: int = 1, epigraph_at: tuple[int, ...] = ()) -> str:
    """Paragraphs ``first..last`` as a reader would see them: one per line."""
    return "\n".join(book_text(seed, epigraph_at=epigraph_at)[first - 1 : last])


def ocr(text: str, seed: int = 0, *, rate: float = 0.08, width: int = 48) -> str:
    """What Vision might return: wrapped lines, line-end hyphens, and misread, dropped or
    invented words at about ``rate``."""
    rng = random.Random(seed)  # noqa: S311
    words = []
    for word in text.split():
        roll = rng.random()
        if roll < rate / 2 and len(word) > 3:
            at = rng.randrange(len(word))
            word = word[:at] + rng.choice("xqz") + word[at + 1 :]  # noqa: PLW2901
        elif roll < rate * 0.75:  # dropped
            continue
        elif roll < rate:  # a smudge read as a word
            words.append("zzq")
        words.append(word)
    lines, line = [], ""
    for word in words:
        if len(line) + len(word) + 1 <= width:
            line = f"{line} {word}".strip()
        elif len(word) >= 8 and word.isalpha():
            lines.append(f"{line} {word[:4]}-".strip())
            line = word[4:]
        else:
            lines.append(line)
            line = word
    return "\n".join([*lines, line])


def only(result: MatchResult) -> Candidate:
    assert len(result.candidates) == 1
    return result.candidates[0]


def test_a_clear_page_is_high_confidence_at_the_right_paragraphs() -> None:
    result = match(book(), page(200, 206))
    assert result.band is Confidence.HIGH
    found = only(result)
    assert (found.first_seq, found.last_seq) == (200, 206)
    assert found.confidence == 1.0
    assert found.matched_words == len(tokens(page(200, 206)))


@pytest.mark.parametrize("seed", range(8))
def test_a_noisy_page_still_resolves(seed: int) -> None:
    first = 40 + seed * 60
    result = match(book(), ocr(page(first, first + 7), seed))
    assert result.band is Confidence.HIGH
    found = only(result)
    assert (found.first_seq, found.last_seq) == (first, first + 7)
    assert found.confidence < 1.0


def test_the_cutoff_is_the_paragraph_the_page_ends_in_and_never_later() -> None:
    # The page starts and ends mid-paragraph, and the OCR picked up a line of chrome after it
    # made of words that are common in the book.
    words = page(300, 304).split()
    text = " ".join(words[5:-9]) + "\nthe and of to in she was"
    found = only(match(book(), text))
    assert (found.first_seq, found.last_seq) == (300, 304)


def test_short_dialogue_paragraphs_match_across_their_breaks() -> None:
    texts = book_text()
    start = next(
        seq
        for seq in range(1, len(texts) - 2)
        if all(len(tokens(text)) < 5 for text in texts[seq - 1 : seq + 1])
    )
    result = match(book(), page(start - 1, start + 2))
    assert result.band is Confidence.HIGH
    found = only(result)
    assert (found.first_seq, found.last_seq) == (start - 1, start + 2)


def test_fewer_than_eight_matched_words_from_a_photo_is_low() -> None:
    six_words = " ".join(page(120, 121).split()[:6])
    assert match(book(), six_words) == MatchResult(Confidence.LOW, ())
    # The same words typed are a phrase, which only has to be five words.
    typed = match(book(), six_words, kind=MatchInput.PHRASE)
    assert typed.band is Confidence.HIGH
    assert only(typed).first_seq == 120


def test_a_blurry_photo_is_low() -> None:
    assert match(book(), ocr(page(200, 206), rate=1.6)).band is Confidence.LOW


def test_the_wrong_book_is_low() -> None:
    # Another book in the same language: the same vocabulary, different sentences.
    other = page(200, 206, seed=2)
    assert match(book(), other) == MatchResult(Confidence.LOW, ())
    assert match(book(), ocr(other, 3)) == MatchResult(Confidence.LOW, ())
    typed = " ".join(other.split()[:7])
    assert match(book(), typed, kind=MatchInput.PHRASE) == MatchResult(Confidence.LOW, ())


EPIGRAPHS = (50, 250, 450)


def test_repeated_text_is_medium_with_each_place_as_a_candidate() -> None:
    result = match(book(epigraph_at=EPIGRAPHS), EPIGRAPH)
    assert result.band is Confidence.MEDIUM
    assert [(c.first_seq, c.last_seq) for c in result.candidates] == [(s, s) for s in EPIGRAPHS]
    assert {c.confidence for c in result.candidates} == {1.0}


def test_matches_that_end_in_the_same_paragraph_are_one_candidate() -> None:
    """The position is the last paragraph, so a second one there would be the same choice twice."""
    start, end = "Stay with me until", "the morning comes, my love."
    texts = [
        *book_text()[:9],
        f"{book_text()[9]} {start}",
        f"{end} {page(11, 16)} {start} {end}",  # the phrase runs into this, then repeats in it
    ]
    index = BookIndex.build("bk_twice", enumerate(texts, start=1))
    result = match(index, f"{start} {end}", kind=MatchInput.PHRASE)
    assert only(result).last_seq == 11
    assert result.band is Confidence.HIGH


def test_repeated_text_with_the_page_around_it_is_high() -> None:
    result = match(book(epigraph_at=EPIGRAPHS), ocr(page(247, 253, epigraph_at=EPIGRAPHS), 5))
    assert result.band is Confidence.HIGH
    found = only(result)
    assert (found.first_seq, found.last_seq) == (247, 253)


def test_at_most_three_candidates() -> None:
    many = (50, 150, 250, 350, 450)
    result = match(book(epigraph_at=many), EPIGRAPH)
    assert result.band is Confidence.MEDIUM
    assert len(result.candidates) == 3


@pytest.mark.parametrize(
    ("footer", "first"),
    [
        ("Location 2345 · 42%", 250),
        ("78%", 450),
        ("Loc 310 of 4,000", 50),
        ("Page 7 of 100", 50),
        (None, 50),
        ("12 mins left in chapter", 50),  # says nothing about the position
    ],
)
def test_the_kindle_footer_ranks_candidates(footer: str | None, first: int) -> None:
    result = match(book(epigraph_at=EPIGRAPHS), EPIGRAPH, footer)
    assert result.band is Confidence.MEDIUM  # a hint orders; it never raises confidence
    assert result.candidates[0].first_seq == first
    assert sorted(c.first_seq for c in result.candidates) == list(EPIGRAPHS)


def test_a_footer_that_doesnt_clearly_pick_one_leaves_the_order_alone() -> None:
    # Kindle percentages count front and back matter, so they drift: 55% is between the
    # candidates at about 42% and 75% of this book, not clearly either.
    index = book(epigraph_at=EPIGRAPHS)
    result = match(index, EPIGRAPH, "55%")
    assert [c.first_seq for c in result.candidates] == list(EPIGRAPHS)


def test_a_bare_location_is_a_rough_position() -> None:
    index = book(epigraph_at=EPIGRAPHS)
    late = int(index.char_count * 0.75 / 120)
    result = match(index, EPIGRAPH, f"Location {late}")
    assert result.candidates[0].first_seq == 450


@pytest.mark.parametrize(
    ("footer", "expected"),
    [
        ("42%", 0.42),
        ("Location 2345 of 4690", 0.5),
        ("Loc 1,000/4,000 25%", 0.25),
        ("Page 30 of 300", 0.1),
        ("Location 500", 0.5),
        ("Location 99999", 1.0),
        ("142%", None),
        ("Location 5 of 0", None),
        ("Location 9 of 3", None),
        ("", None),
        (None, None),
        ("Chapter 12", None),
    ],
)
def test_footer_fraction(footer: str | None, expected: float | None) -> None:
    assert footer_fraction(footer, char_count=120_000) == expected


def spread(left: str, right: str) -> str:
    return f"{HEADER}\n{left}\n212\n\nAN AUTHOR NAME\n{right}\n213"


def test_a_two_page_spread_cuts_off_at_the_bottom_of_the_right_page() -> None:
    text = spread(ocr(page(210, 215), 1), ocr(page(216, 222), 2))
    result = match(book(), text)
    assert result.band is Confidence.HIGH
    found = only(result)
    assert (found.first_seq, found.last_seq) == (210, 222)


def test_a_spread_read_right_page_first_resolves_the_same() -> None:
    text = spread(ocr(page(216, 222), 2), ocr(page(210, 215), 1))
    result = match(book(), text)
    assert result.band is Confidence.HIGH
    found = only(result)
    assert (found.first_seq, found.last_seq) == (210, 222)


def long_paragraph() -> tuple[int, list[str]]:
    """A paragraph with plenty of words, and its words as written."""
    for seq, text in enumerate(book_text(), start=1):
        if seq > 100 and len(text.split()) > 30:
            return seq, text.split()
    raise AssertionError


def typo(word: str) -> str:
    return word[:-2] + word[-1] + word[-2] if len(word) > 3 else word + "x"


@pytest.mark.parametrize("length", [5, 6, 9, 14])
@pytest.mark.parametrize("wrong", [0, 2, 4])
def test_a_typed_phrase_tolerates_a_typo_anywhere(length: int, wrong: int) -> None:
    seq, words = long_paragraph()
    phrase = words[10 : 10 + length]
    phrase[wrong] = typo(phrase[wrong])
    result = match(book(), " ".join(phrase), kind=MatchInput.PHRASE)
    assert result.band is Confidence.HIGH
    found = only(result)
    assert (found.first_seq, found.last_seq) == (seq, seq)  # the end of the phrase's paragraph


def test_a_typed_phrase_tolerates_missing_punctuation_and_case() -> None:
    texts = book_text()
    seq, text = next(
        (seq, text)
        for seq, text in enumerate(texts, start=1)
        if "don't" in text.split()[:12] and len(text.split()) > 12
    )
    typed = " ".join(text.split()[:12]).upper().replace("'", "").replace(".", "")
    found = only(match(book(), typed, kind=MatchInput.PHRASE))
    assert (found.first_seq, found.last_seq) == (seq, seq)


def test_a_phrase_with_two_typos_and_a_wrong_word_is_still_found() -> None:
    seq, words = long_paragraph()
    phrase = words[4:12]
    phrase[1] = typo(phrase[1])
    phrase[5] = typo(phrase[5])
    phrase[3] = "banana"
    result = match(book(), " ".join(phrase), kind=MatchInput.PHRASE)
    assert result.band is Confidence.HIGH
    assert only(result).first_seq == seq
    assert only(result).confidence == 0.875


@pytest.mark.parametrize("text", ["", "   \n", "the", "she was in the", "?!... --"])
@pytest.mark.parametrize("kind", list(MatchInput))
def test_too_little_text_is_low(text: str, kind: MatchInput) -> None:
    assert match(book(), text, kind=kind) == MatchResult(Confidence.LOW, ())


def test_an_empty_book_matches_nothing() -> None:
    empty = BookIndex.build("bk_empty", [(1, "* * *")])
    assert match(empty, page(200, 206)) == MatchResult(Confidence.LOW, ())


def test_thresholds_set_the_bands() -> None:
    text = ocr(page(200, 206), 4, rate=0.5)
    score = match(book(), text, thresholds=MatchThresholds(high=0.01, medium=0.01))
    assert score.band is Confidence.HIGH
    achieved = only(score).confidence
    assert 0.5 < achieved < 0.9

    def band(high: float, medium: float) -> Confidence:
        return match(book(), text, thresholds=MatchThresholds(high=high, medium=medium)).band

    assert band(achieved, 0.1) is Confidence.HIGH
    assert band(achieved + 0.01, 0.1) is Confidence.MEDIUM
    assert band(1.0, achieved + 0.01) is Confidence.LOW
    strict = MatchThresholds(min_words_photo=10_000)
    assert match(book(), page(200, 206), thresholds=strict).band is Confidence.LOW


def test_a_match_logs_counts_and_time_but_no_text(caplog: pytest.LogCaptureFixture) -> None:
    text = page(200, 206)
    with caplog.at_level(logging.INFO, logger="pipeline.matcher"):
        match(book(), text)
    (record,) = caplog.records
    message = record.getMessage()
    assert message.startswith(f"match bk_test1: photo of {len(tokens(text))} words -> high, 1 ")
    assert message.endswith(" ms")
    assert not set(vocabulary()) & set(message.split())


def test_words_are_shared_in_memory() -> None:
    words = book().words
    assert len({id(word) for word in words}) == len(set(words))
