"""Page numbers, chapter points and Confirm-card labels (PRODUCT.md §7 "Resolving a position").

Pure functions: no database. The endpoint is covered in ``test_locate_api.py``.
"""

import pytest

from db import Chapter
from pipeline.locate import (
    ChapterPoint,
    Page,
    UnknownPageError,
    chapter_at,
    chapter_name,
    chapter_point,
    page_at,
    page_cutoff,
    position_label,
    reading_order,
)


def chapter(order: int, first_seq: int, last_seq: int, title: str | None = "") -> Chapter:
    title = f"Chapter {order}" if title == "" else title
    return Chapter(
        book_id="bk_test",
        id=f"c{order}",
        order=order,
        title=title,
        first_seq=first_seq,
        last_seq=last_seq,
    )


CHAPTERS = [chapter(1, 1, 10), chapter(2, 11, 20), chapter(3, 21, 43)]
PAGES = [Page("1", 1), Page("2", 5), Page("3", 12), Page("4", 30)]


def test_a_page_ends_one_paragraph_before_the_next_page_starts() -> None:
    # Page 2 starts inside paragraph 5, so page 1 ends with paragraph 4: the paragraph that runs
    # over onto page 2 isn't counted as read.
    assert page_cutoff(PAGES, "1", CHAPTERS) == ("1", 4)
    assert page_cutoff(PAGES, "2", CHAPTERS) == ("2", 11)  # a page can end in the next chapter
    assert page_cutoff(PAGES, " 3 ", CHAPTERS) == ("3", 29)


def test_the_last_page_ends_with_the_chapter_it_starts_in() -> None:
    assert page_cutoff(PAGES, "4", CHAPTERS) == ("4", 43)
    assert page_cutoff([Page("7", 8)], "7", CHAPTERS) == ("7", 10)


def test_two_pages_that_start_in_one_long_paragraph_never_round_forward() -> None:
    pages = reading_order([Page("7", 12), Page("6", 10), Page("5", 10), Page("4", 6)])
    assert [page.label for page in pages] == ["4", "5", "6", "7"]
    # Page 5 starts and ends inside paragraph 10, so it adds nothing finished.
    assert page_cutoff(pages, "5", CHAPTERS) == ("5", 9)
    assert page_cutoff(pages, "6", CHAPTERS) == ("6", 11)
    # Nothing finished yet at all: the first paragraph, since a position is at least 1.
    assert page_cutoff([Page("1", 1), Page("2", 1)], "1", CHAPTERS) == ("1", 1)


def test_roman_numerals_sort_by_value_and_match_in_any_case() -> None:
    pages = reading_order([Page("1", 3), Page("xii", 2), Page("xi", 2), Page("ix", 1)])
    assert [page.label for page in pages] == ["ix", "xi", "xii", "1"]
    assert page_cutoff(pages, "XI", CHAPTERS) == ("xi", 1)


@pytest.mark.parametrize("label", ["5", "0", "", "two", "1.5"])
def test_a_page_the_list_doesnt_have_is_unknown(label: str) -> None:
    with pytest.raises(UnknownPageError):
        page_cutoff(PAGES, label, CHAPTERS)


def test_the_page_at_a_position_is_the_last_one_that_has_started() -> None:
    assert page_at(PAGES, 4) == "1"
    assert page_at(PAGES, 5) == "2"
    assert page_at(PAGES, 43) == "4"
    assert page_at([Page("1", 3)], 2) is None  # before the first numbered page
    assert page_at([], 5) is None  # no page list
    assert page_at(reading_order([Page("6", 10), Page("5", 10)]), 10) == "6"


def test_chapter_points() -> None:
    second = CHAPTERS[1]
    assert chapter_point(second, ChapterPoint.START) == 11
    assert chapter_point(second, ChapterPoint.MIDDLE) == 15  # rounded back, never forward
    assert chapter_point(second, ChapterPoint.END) == 20
    one_paragraph = chapter(4, 44, 44)
    assert {chapter_point(one_paragraph, point) for point in ChapterPoint} == {44}


def test_the_chapter_holding_a_position() -> None:
    assert [chapter_at(CHAPTERS, seq).id for seq in (1, 10, 11, 43)] == ["c1", "c1", "c2", "c3"]
    with pytest.raises(LookupError):
        chapter_at(CHAPTERS, 44)
    with pytest.raises(LookupError):
        chapter_at(CHAPTERS, 0)


def test_labels_use_the_toc_title_and_the_page() -> None:
    masquerade = chapter(12, 11, 20, "12.  The Masquerade ")
    assert position_label(masquerade, 15, "214") == "12. The Masquerade · p. 214"
    assert position_label(chapter(13, 11, 20, "Epilogue"), 20, "xii") == "Epilogue · p. xii"


def test_labels_without_a_page_list_say_how_far_into_the_chapter() -> None:
    second = CHAPTERS[1]
    assert position_label(second, 11, None) == "Chapter 2 · 10% in"
    assert position_label(second, 15, None) == "Chapter 2 · 50% in"
    assert position_label(second, 20, None) == "Chapter 2 · 100% in"


@pytest.mark.parametrize("title", [None, "", "   "])
def test_a_chapter_without_a_title_is_named_by_its_place(title: str | None) -> None:
    untitled = chapter(3, 21, 43, None)
    untitled.title = title
    assert chapter_name(untitled) == "Chapter 3"
