"""Shared by the render tests: synthetic books, test doubles and committed-data cleanup."""

from collections.abc import Iterable

from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

import db
from adapters import (
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    LLMRole,
    ModelRef,
    ModelRouter,
    RefusalError,
    Route,
)
from adapters.fake import FakeEmbedder, FakeImageModel, FakeLLM
from adapters.protocols import ImageModel
from adapters.storage import Storage
from pipeline.ingest import ingest_epub
from tests.epub_builder import Doc, build_epub, chapter

STYLE_ID = "st_watercolor"
OTHER_STYLE_ID = "st_anime"


async def add_book(session: AsyncSession, storage: Storage, tag: str, count: int = 10) -> str:
    """Two chapters of ``count`` 60-word paragraphs (enough words to pass the parser's
    self-check). ``tag`` makes its words, and so its file, unique."""
    docs = [
        Doc("ch1.xhtml", chapter("s1", "Chapter 1", f"{tag}a", count=count, size=60)),
        Doc("ch2.xhtml", chapter("s2", "Chapter 2", f"{tag}b", count=count, size=60)),
    ]
    toc = [("Chapter 1", "ch1.xhtml#s1"), ("Chapter 2", "ch2.xhtml#s2")]
    result = await ingest_epub(build_epub(docs, toc), session=session, storage=storage)
    return result.book_id


async def delete_books(engine: AsyncEngine, book_ids: Iterable[str]) -> None:
    """Remove committed books; their chapters, paragraphs and renders cascade."""
    ids = list(book_ids)
    if ids:
        async with engine.begin() as connection:
            await connection.execute(delete(db.Book).where(db.Book.id.in_(ids)))


class RecordingLLM(FakeLLM):
    """The fake LLM, keeping every request it receives."""

    def __init__(self) -> None:
        super().__init__()
        self.requests: list[LLMRequest] = []

    async def generate[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> LLMResult[T]:
        self.requests.append(request)
        return await super().generate(request, schema)


class RefusingImageModel:
    """Refuses its first ``refusals`` calls (or raises ``error`` every time), then draws."""

    def __init__(
        self, name: str = "refusing", refusals: int = 0, error: Exception | None = None
    ) -> None:
        self._model = ModelRef(provider="scripted", model=name, version="1")
        self._refusals = refusals
        self._error = error
        self._inner = FakeImageModel()
        self.prompts: list[str] = []

    @property
    def model(self) -> ModelRef:
        return self._model

    async def render(self, request: ImageRequest) -> ImageResult:
        self.prompts.append(request.prompt)
        if self._error is not None:
            raise self._error
        if len(self.prompts) <= self._refusals:
            msg = "declined"
            raise RefusalError(msg)
        result = await self._inner.render(request)
        return ImageResult(
            image=result.image,
            media_type=result.media_type,
            width=result.width,
            height=result.height,
            model=self._model,
            usage=result.usage,
        )


def router_for(
    image: ImageModel | None = None,
    fallback: ImageModel | None = None,
    llm: FakeLLM | None = None,
) -> ModelRouter:
    return ModelRouter(
        llm=dict.fromkeys(LLMRole, Route(primary=llm or FakeLLM())),
        embedding=Route(primary=FakeEmbedder()),
        image=Route(primary=image or FakeImageModel(), fallback=fallback),
    )
