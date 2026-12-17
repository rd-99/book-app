import pytest

from pipeline.epub.labels import LabelKind, classify_label, parse_number


@pytest.mark.parametrize(
    ("label", "kind", "number"),
    [
        ("Chapter 12", LabelKind.CHAPTER, 12),
        ("CHAPTER XII", LabelKind.CHAPTER, 12),
        ("Chapter Twenty-Three", LabelKind.CHAPTER, 23),
        ("12. Ava", LabelKind.CHAPTER, 12),
        ("12", LabelKind.CHAPTER, 12),
        ("XIV", LabelKind.CHAPTER, 14),
        ("IV. The Ball", LabelKind.CHAPTER, 4),
        ("One", LabelKind.CHAPTER, 1),
        ("CANTO XXVII", LabelKind.CHAPTER, 27),
        ("Prologue", LabelKind.CHAPTER, None),
        ("Interlude", LabelKind.CHAPTER, None),
        ("Epilogue", LabelKind.EPILOGUE, None),
        ("Part Two", LabelKind.PART, 2),
        ("BOOK III", LabelKind.PART, 3),
        ("Copyright", LabelKind.MATTER, None),
        ("Acknowledgements", LabelKind.MATTER, None),
        ("About the Author", LabelKind.MATTER, None),
        ("Books by Ana Huang", LabelKind.MATTER, None),
        ("Also By This Author", LabelKind.MATTER, None),
        ("Keep in touch with the author", LabelKind.MATTER, None),
        ("A Note from the Author", LabelKind.MATTER, None),
        ("Letter to the Reader", LabelKind.MATTER, None),
        ("A Letter to My Readers", LabelKind.MATTER, None),
        ("Letter from the Publisher", LabelKind.MATTER, None),
        ("A Note on the Text", LabelKind.MATTER, None),
        ("Letter 4", LabelKind.CHAPTER, 4),
        ("Letter from Jane", LabelKind.CHAPTER, None),
        ("Title Page", LabelKind.MATTER, None),
        ("THE FULL PROJECT GUTENBERG™ LICENSE", LabelKind.MATTER, None),
        ("Contents", LabelKind.ASIDE, None),
        ("Map", LabelKind.ASIDE, None),
        ("Playlist", LabelKind.ASIDE, None),
        ("Sneak Peek: Book Two", LabelKind.TEASER, None),
        ("An Excerpt from The Next One", LabelKind.TEASER, None),
        # Ordinary chapter titles are unknown: kept when they sit inside the story.
        ("The Masquerade", None, None),
        ("I Will Find You", None, None),
        ("Book of Shadows", None, None),
        ("Introductions", None, None),
        ("", None, None),
    ],
)
def test_classify_label(label: str, kind: LabelKind | None, number: int | None) -> None:
    assert classify_label(label) == (kind, number)


@pytest.mark.parametrize(
    ("token", "value"),
    [
        ("7", 7),
        ("i", 1),
        ("iv", 4),
        ("xl", 40),
        ("mcmxc", 1990),
        ("nineteen", 19),
        ("twenty", 20),
        ("twentythree", 23),
        ("xii.", 12),
        ("iiii", None),
        ("ava", None),
        ("twentyten", None),
        ("", None),
    ],
)
def test_parse_number(token: str, value: int | None) -> None:
    assert parse_number(token) == value
