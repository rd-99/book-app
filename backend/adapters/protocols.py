"""The adapter interfaces. One implementation per provider, plus the fakes (PRODUCT.md §10)."""

from collections.abc import Sequence
from typing import Protocol

from pydantic import BaseModel

from adapters.types import (
    BatchItem,
    BatchStatus,
    EmbeddingResult,
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    ModelRef,
)


class LLM(Protocol):
    @property
    def model(self) -> ModelRef: ...

    async def generate[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> LLMResult[T]:
        """One call whose output is validated against ``schema``.

        Raises ``ProviderTimeoutError``, ``ProviderError``, ``RefusalError``,
        ``InvalidOutputError`` or ``RateLimitedError``.
        """
        ...

    async def submit_batch(self, items: Sequence[BatchItem], schema: type[BaseModel]) -> str:
        """Submit requests that share one output schema for offline processing; returns an id."""
        ...

    async def poll_batch[T: BaseModel](self, batch_id: str, schema: type[T]) -> BatchStatus[T]:
        """Current state of a batch, with per-item results once it completes."""
        ...


class Embedder(Protocol):
    @property
    def model(self) -> ModelRef: ...

    @property
    def dims(self) -> int: ...

    async def embed(self, texts: Sequence[str]) -> EmbeddingResult:
        """One vector of ``dims`` floats per text, in order."""
        ...


class ImageModel(Protocol):
    @property
    def model(self) -> ModelRef: ...

    async def render(self, request: ImageRequest) -> ImageResult:
        """Draw one image from the prompt.

        Raises ``ProviderTimeoutError``, ``ProviderError``, ``RefusalError`` or
        ``RateLimitedError``.
        """
        ...
