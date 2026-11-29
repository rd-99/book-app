"""The parser on real EPUBs kept at the repo root. Local only: EPUBs are gitignored, so each
test is skipped when its file isn't there. Assertions use counts, labels and hashes, never
book text, so a failure can't print a passage.
"""

import hashlib
from functools import cache
from pathlib import Path

import pytest

from pipeline.epub import ParsedBook, parse_epub

REPO_ROOT = Path(__file__).resolve().parents[2]
TWISTED_LOVE = "Twisted_Love.epub"  # Vellum/calibre, EPUB 2, one chapter per file
DANTE = "Dante's_Inferno-Dante_Alighieri.epub"  # Sigil/Gutenberg verse, cantos share files
CRIME = "crimepunishment00dostuoft.epub"  # Internet Archive OCR scan, one block per page


@cache
def book(name: str) -> ParsedBook:
    path = REPO_ROOT / name
    if not path.exists():
        pytest.skip(f"{name} isn't in the repo root (local-only test)")
    return parse_epub(path)


def fingerprint(parsed: ParsedBook) -> str:
    digest = hashlib.sha256()
    for paragraph in parsed.paragraphs:
        digest.update(f"{paragraph.id}|{paragraph.seq}|{paragraph.norm}\n".encode())
    return digest.hexdigest()


@pytest.mark.parametrize("name", [TWISTED_LOVE, DANTE, CRIME])
def test_the_same_file_gives_the_same_ids_and_seq(name: str) -> None:
    first = book(name)
    again = parse_epub(REPO_ROOT / name)
    assert fingerprint(again) == fingerprint(first)
    assert again.report == first.report


def test_twisted_love() -> None:
    parsed = book(TWISTED_LOVE)
    report = parsed.report
    assert report.ok, report.problems
    assert report.warnings == ()
    assert report.chapter_count == 44
    assert report.word_count == pytest.approx(92_000, rel=0.03)
    assert report.paragraph_count == pytest.approx(3_398, rel=0.02)
    assert report.scene_break_count == 15
    assert parsed.pages == ()
    assert parsed.page_source is None
    assert parsed.chapters[0].title == "1. Ava"
    assert parsed.chapters[-1].title == "Epilogue"
    assert [e.title for e in report.excluded] == [
        "Copyright",
        "Dedication",
        "Contents",
        "Playlist",
        "Synopsis",
        "Books by Ana Huang",
        "Keep in touch with Ana Huang",
        "Acknowledgments",
        "About the Author",
    ]
    assert parsed.isbn == "9781735056654"


def test_dante() -> None:
    parsed = book(DANTE)
    report = parsed.report
    assert report.ok, report.problems
    assert report.chapter_count == 34
    assert parsed.chapters[0].title == "CANTO I"
    assert parsed.chapters[26].title == "CANTO XVII"  # the TOC's typo for XXVII, kept
    assert parsed.chapters[-1].title == "CANTO XXXIV"
    assert report.word_count == pytest.approx(36_400, rel=0.03)
    # Each canto is one <p>; blank lines split it into verse paragraphs.
    assert report.paragraph_count == pytest.approx(433, rel=0.03)
    assert {e.reason for e in report.excluded} == {
        "before the first TOC entry",  # title page and the "List of Cantos"
        "marked as titlepage",  # the download site's page after the last canto
    }


def test_ocr_scan_is_rejected() -> None:
    report = book(CRIME).report
    assert not report.ok
    assert report.chapter_count == 0
    assert report.problems[0].startswith("no chapters found")
    assert report.problems[1].startswith("no paragraph structure")
