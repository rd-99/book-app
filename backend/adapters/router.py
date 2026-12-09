"""Picks the model for each role and falls back on failure (PRODUCT.md §10 "Failure handling").

- Timeout, provider error, refusal, or output that doesn't match the schema: try the fallback.
  If that fails too, raise ``AllProvidersFailedError``.
- Rate limit: raise ``RateLimitedError`` at once. The caller requeues the job; the fallback
  isn't touched.
- Cancellation: propagates untouched.

Every call returns all its attempts with their usage, so cost records include failed calls.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import BaseModel

from adapters.errors import (
    AllProvidersFailedError,
    FallbackError,
    InvalidOutputError,
    ProviderTimeoutError,
    RateLimitedError,
    RefusalError,
)
from adapters.protocols import LLM, Embedder, ImageModel
from adapters.types import (
    Attempt,
    EmbeddingResult,
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    ModelRef,
    Outcome,
    Usage,
    total_usage,
)

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_S = 30.0  # PRODUCT.md §10: fall back on a timeout over 30 s


class LLMRole(StrEnum):
    """LLM roles from PRODUCT.md §10 "Model roles". Scene renders have one route of their own."""

    EXTRACTION = "extraction"
    EDIT_PARSING = "edit_parsing"
    DIRECTOR = "director"


@dataclass(frozen=True, slots=True)
class Route[A]:
    primary: A
    fallback: A | None = None
    timeout_s: float = DEFAULT_TIMEOUT_S


@dataclass(frozen=True, slots=True)
class Routed[R]:
    result: R
    attempts: tuple[Attempt, ...] = field(default=())

    @property
    def usage(self) -> Usage:
        """Everything this call cost, failed attempts included."""
        return total_usage(self.attempts)


_OUTCOMES: tuple[tuple[type[FallbackError], Outcome], ...] = (
    (ProviderTimeoutError, Outcome.TIMEOUT),
    (RefusalError, Outcome.REFUSAL),
    (InvalidOutputError, Outcome.INVALID_OUTPUT),
)


def _outcome(error: FallbackError) -> Outcome:
    return next((o for kind, o in _OUTCOMES if isinstance(error, kind)), Outcome.ERROR)


class ModelRouter:
    def __init__(
        self,
        llm: Mapping[LLMRole, Route[LLM]],
        embedding: Route[Embedder],
        image: Route[ImageModel],
    ) -> None:
        missing = set(LLMRole) - set(llm)
        if missing:
            msg = f"No route for LLM roles: {sorted(missing)}"
            raise ValueError(msg)
        self._llm = dict(llm)
        self._embedding = embedding
        self._image = image

    async def generate[T: BaseModel](
        self, role: LLMRole, request: LLMRequest, schema: type[T]
    ) -> Routed[LLMResult[T]]:
        route = self._llm[role]

        async def call(adapter: LLM) -> LLMResult[T]:
            return await adapter.generate(request, schema)

        return await _run(route, call, role.value, lambda result: result.usage)

    async def embed(self, texts: Sequence[str]) -> Routed[EmbeddingResult]:
        async def call(adapter: Embedder) -> EmbeddingResult:
            return await adapter.embed(texts)

        return await _run(self._embedding, call, "embedding", lambda result: result.usage)

    async def render(
        self, request: ImageRequest, *, fallback_on_refusal: bool = True
    ) -> Routed[ImageResult]:
        """Draw a scene. The one image job on the simple path (PRODUCT.md §10).

        With ``fallback_on_refusal=False`` a refusal raises ``RefusalError`` (with its attempts)
        instead of trying the fallback, so the caller can rephrase first (§10 "Failure handling").
        """

        async def call(adapter: ImageModel) -> ImageResult:
            return await adapter.render(request)

        stop_on = () if fallback_on_refusal else (RefusalError,)
        return await _run(self._image, call, "image", lambda result: result.usage, stop_on)

    def llm_model(self, role: LLMRole) -> ModelRef:
        """The primary model for ``role``: what a render key records (§10 "Caching")."""
        return self._llm[role].primary.model

    @property
    def image_model(self) -> ModelRef:
        return self._image.primary.model

    def batch_llm(self, role: LLMRole) -> LLM:
        """The primary LLM for batch jobs. Batches don't fall back per call: the extraction
        runner resubmits failed items."""
        return self._llm[role].primary


class _HasModel:
    model: ModelRef


def _attempt(
    adapter: _HasModel,
    outcome: Outcome,
    usage: Usage | None,
    started: float,
    detail: object = "",
) -> Attempt:
    elapsed_ms = round((time.monotonic() - started) * 1000)
    return Attempt(adapter.model, outcome, usage, elapsed_ms, str(detail))


async def _run[A: _HasModel, R](
    route: Route[A],
    call: Callable[[A], Awaitable[R]],
    role: str,
    usage_of: Callable[[R], Usage],
    stop_on: tuple[type[FallbackError], ...] = (),
) -> Routed[R]:
    attempts: list[Attempt] = []
    adapters = [route.primary] if route.fallback is None else [route.primary, route.fallback]
    for adapter in adapters:
        started = time.monotonic()
        try:
            async with asyncio.timeout(route.timeout_s):
                result = await call(adapter)
        except TimeoutError:
            failure = (Outcome.TIMEOUT, None, f"no answer within {route.timeout_s:g} s")
        except RateLimitedError as error:
            attempts.append(_attempt(adapter, Outcome.RATE_LIMITED, error.usage, started, error))
            error.attempts = tuple(attempts)
            raise
        except FallbackError as error:
            if isinstance(error, stop_on):
                attempts.append(_attempt(adapter, _outcome(error), error.usage, started, error))
                error.attempts = tuple(attempts)
                raise
            failure = (_outcome(error), error.usage, str(error))
        else:
            attempts.append(_attempt(adapter, Outcome.OK, usage_of(result), started))
            return Routed(result, tuple(attempts))
        attempts.append(_attempt(adapter, *failure[:2], started, failure[2]))
        logger.warning(
            "Model call failed: role=%s model=%s outcome=%s", role, adapter.model, failure[0]
        )

    msg = f"All providers failed for {role}: " + ", ".join(
        f"{attempt.model} {attempt.outcome}" for attempt in attempts
    )
    error = AllProvidersFailedError(msg, usage=total_usage(attempts))
    error.attempts = tuple(attempts)
    raise error
