"""The prompt writer (PRODUCT.md §8 "The prompt writer" and "Tests")."""

from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from adapters import LLMRequest, LLMResult, LLMRole, ModelRouter, Route, build_router
from adapters.fake import FakeEmbedder, FakeImageModel, FakeLLM
from adapters.storage import Bucket, LocalStorage
from app.settings import Settings
from pipeline.prompt_writer import (
    PROMPT_ID,
    PROMPT_VERSION,
    READER_IS_HERE,
    answer_schema,
    build_request,
    system_prompt,
    write_prompt,
)
from pipeline.window import MAX_WORDS, TextWindow, WindowParagraph, load_window, parsed_window
from tests.test_epub_books import TWISTED_LOVE, book
from tests.test_window import stored_book

pytestmark = pytest.mark.anyio

STYLE = "Soft watercolor, muted colours."


class RecordingLLM(FakeLLM):
    """The fake LLM, keeping every request it receives."""

    def __init__(self) -> None:
        super().__init__()
        self.requests: list[LLMRequest] = []

    async def generate[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> LLMResult[T]:
        self.requests.append(request)
        return await super().generate(request, schema)


def router_with(llm: FakeLLM) -> ModelRouter:
    return ModelRouter(
        llm=dict.fromkeys(LLMRole, Route(primary=llm)),
        embedding=Route(primary=FakeEmbedder()),
        image=Route(primary=FakeImageModel()),
    )


def sent_words(request: LLMRequest) -> set[str]:
    return set(" ".join([request.system, *(m.content for m in request.messages)]).split())


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.PRIVATE)


async def test_no_model_request_contains_text_past_the_cutoff(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    # Every word of the synthetic book is unique to its paragraph, so a word from a later
    # paragraph in a request means that paragraph leaked. The middle chapter is over the cap.
    book_id, rows = await stored_book(db_session, storage, sizes=(10, 110, 10))
    llm = RecordingLLM()
    router = router_with(llm)
    for cutoff in rows:
        window = await load_window(db_session, book_id, cutoff.seq)
        await write_prompt(router, window, style_prompt=STYLE, tweak="make it night")
        words = sent_words(llm.requests[-1])
        leaked = [row.seq for row in rows if row.seq > cutoff.seq and words & set(row.text.split())]
        assert leaked == [], f"cutoff {cutoff.seq}"
        assert set(cutoff.text.split()) <= words  # the reader's own paragraph is there
    assert len(llm.requests) == len(rows)


async def test_the_drawn_paragraph_is_inside_the_window(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id, rows = await stored_book(db_session, storage)
    router = router_with(FakeLLM())
    for cutoff in rows:
        window = await load_window(db_session, book_id, cutoff.seq)
        routed = await write_prompt(router, window, style_prompt=STYLE)
        scene = routed.result
        assert scene.seq in {paragraph.seq for paragraph in window.paragraphs}
        assert scene.seq <= cutoff.seq
        assert scene.prompt
        assert scene.model.provider == "fake"
        assert routed.usage.cost_usd == 0


async def test_the_same_position_gives_the_same_request_hash(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id, rows = await stored_book(db_session, storage)
    cutoff = rows[14].seq

    async def request_hash(seq: int, style: str = STYLE, tweak: str | None = None) -> str:
        window = await load_window(db_session, book_id, seq)
        return build_request(window, style_prompt=style, tweak=tweak).input_hash()

    assert await request_hash(cutoff) == await request_hash(cutoff)
    assert await request_hash(cutoff) != await request_hash(cutoff + 1)
    assert await request_hash(cutoff) != await request_hash(cutoff, style="Anime.")
    assert await request_hash(cutoff) != await request_hash(cutoff, tweak="closer")


def test_the_request_numbers_paragraphs_and_marks_the_reader_last() -> None:
    window = TextWindow(
        "Book", "1. Ava", (WindowParagraph(7, "First one."), WindowParagraph(8, "Second one."))
    )
    request = build_request(window, style_prompt=STYLE)
    content = request.messages[0].content
    assert content.index("[1] First one.") < content.index("[2] Second one.")
    assert content.index("[2] Second one.") < content.index(READER_IS_HERE)
    assert "Chapter: 1. Ava" in content
    assert "Tweak: none" in content
    assert (request.prompt_id, request.prompt_version) == (PROMPT_ID, PROMPT_VERSION)


def test_the_prompt_file_carries_the_rules() -> None:
    prompt = system_prompt()
    assert '"I" is this chapter\'s narrator' in prompt  # first-person chapters (§8)
    assert "indistinct" in prompt  # people the passage doesn't name
    assert "only what the passage states or clearly implies" in prompt


@pytest.mark.parametrize("moment", [0, 4])
def test_an_answer_outside_the_window_is_invalid(moment: int) -> None:
    with pytest.raises(ValidationError):
        answer_schema(3).model_validate({"moment": moment, "image_prompt": "x", "avoid": []})


def test_the_answer_schema_tells_the_model_the_range() -> None:
    moment = answer_schema(3).model_json_schema()["properties"]["moment"]
    assert (moment["minimum"], moment["maximum"]) == (1, 3)


async def test_twisted_love_on_the_fake_llm() -> None:
    """Local only. Asserts positions, counts and hashes, never text, so a failure can't print
    a passage."""
    parsed = book(TWISTED_LOVE)
    chapter_of = {paragraph.seq: paragraph.chapter_id for paragraph in parsed.paragraphs}
    words_at = {paragraph.seq: len(paragraph.text.split()) for paragraph in parsed.paragraphs}
    router = build_router(Settings())
    checked = 0
    for chapter in parsed.chapters:
        middle = (chapter.first_seq + chapter.last_seq) // 2
        for cutoff in sorted({chapter.first_seq, middle, chapter.last_seq}):
            window = parsed_window(parsed, cutoff)
            window_seqs = [paragraph.seq for paragraph in window.paragraphs]
            assert window_seqs[-1] == cutoff
            assert window_seqs == list(range(window_seqs[0], cutoff + 1))
            assert {chapter_of[seq] for seq in window_seqs} == {chapter.id}
            if window_seqs[0] > chapter.first_seq:  # trimmed: one more paragraph wouldn't fit
                assert window.word_count + words_at[window_seqs[0] - 1] > MAX_WORDS
            assert window.word_count <= MAX_WORDS or len(window_seqs) == 1

            first = build_request(window, style_prompt=STYLE).input_hash()
            again = build_request(parsed_window(parsed, cutoff), style_prompt=STYLE).input_hash()
            assert first == again

            scene = (await write_prompt(router, window, style_prompt=STYLE)).result
            assert scene.seq in window_seqs
            checked += 1
    assert checked > 100
