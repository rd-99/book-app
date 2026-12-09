import asyncio
from collections.abc import Sequence
from decimal import Decimal

import pytest
from pydantic import BaseModel, ValidationError

from adapters import (
    AllProvidersFailedError,
    EmbeddingResult,
    ImageRequest,
    ImageResult,
    InvalidOutputError,
    LLMRequest,
    LLMResult,
    LLMRole,
    ModelRef,
    ModelRouter,
    Outcome,
    ProviderError,
    ProviderTimeoutError,
    RateLimitedError,
    RefusalError,
    Route,
    Usage,
    build_router,
)
from adapters.fake import FakeEmbedder, FakeImageModel, FakeLLM
from app.settings import Settings
from tests.helpers import request

pytestmark = pytest.mark.anyio

BILLED = Usage(input_tokens=10, output_tokens=0, cost_usd=Decimal("0.01"))


class Answer(BaseModel):
    text: str


class ScriptedLLM:
    """Fails (or hangs) on purpose, then answers like the fake."""

    def __init__(self, name: str, error: Exception | None = None, *, hang: bool = False) -> None:
        self._model = ModelRef(provider="scripted", model=name, version="1")
        self._error = error
        self._hang = hang
        self._inner = FakeLLM()
        self.calls = 0

    @property
    def model(self) -> ModelRef:
        return self._model

    async def generate[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> LLMResult[T]:
        self.calls += 1
        if self._hang:
            await asyncio.sleep(3600)
        if self._error is not None:
            raise self._error
        result = await self._inner.generate(request, schema)
        return LLMResult(output=result.output, model=self._model, usage=result.usage)

    async def submit_batch(self, items: object, schema: object) -> str:
        raise NotImplementedError

    async def poll_batch(self, batch_id: str, schema: object) -> object:
        raise NotImplementedError


class FailingEmbedder(FakeEmbedder):
    async def embed(self, texts: Sequence[str]) -> EmbeddingResult:
        raise ProviderError("embedding service down")


class ScriptedImageModel:
    """Fails (or hangs) on purpose, then draws like the fake."""

    def __init__(self, name: str, error: Exception | None = None, *, hang: bool = False) -> None:
        self._model = ModelRef(provider="scripted", model=name, version="1")
        self._error = error
        self._hang = hang
        self._inner = FakeImageModel()
        self.calls = 0

    @property
    def model(self) -> ModelRef:
        return self._model

    async def render(self, request: ImageRequest) -> ImageResult:
        self.calls += 1
        if self._hang:
            await asyncio.sleep(3600)
        if self._error is not None:
            raise self._error
        result = await self._inner.render(request)
        return ImageResult(
            image=result.image,
            media_type=result.media_type,
            width=result.width,
            height=result.height,
            model=self._model,
            usage=BILLED,
        )


def router_for(
    primary: ScriptedLLM, fallback: ScriptedLLM | None, timeout_s: float = 5
) -> ModelRouter:
    route = Route(primary=primary, fallback=fallback, timeout_s=timeout_s)
    return ModelRouter(
        llm=dict.fromkeys(LLMRole, route),
        embedding=Route(primary=FakeEmbedder()),
        image=Route(primary=FakeImageModel()),
    )


def image_router_for(
    primary: ScriptedImageModel, fallback: ScriptedImageModel | None, timeout_s: float = 5
) -> ModelRouter:
    return ModelRouter(
        llm=dict.fromkeys(LLMRole, Route(primary=FakeLLM())),
        embedding=Route(primary=FakeEmbedder()),
        image=Route(primary=primary, fallback=fallback, timeout_s=timeout_s),
    )


SCENE = ImageRequest(prompt="A lighthouse at dusk, seen from the beach.", seed=1)


async def generate(router: ModelRouter) -> object:
    return await router.generate(LLMRole.EXTRACTION, request(), Answer)


async def test_primary_answers_and_fallback_is_untouched() -> None:
    primary, fallback = ScriptedLLM("primary"), ScriptedLLM("fallback")
    routed = await router_for(primary, fallback).generate(LLMRole.DIRECTOR, request(), Answer)
    assert routed.result.model == primary.model
    assert [a.outcome for a in routed.attempts] == [Outcome.OK]
    assert fallback.calls == 0


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (ProviderError("503 from provider"), Outcome.ERROR),
        (RefusalError("declined"), Outcome.REFUSAL),
        (InvalidOutputError("not the schema"), Outcome.INVALID_OUTPUT),
        (ProviderTimeoutError("provider said timeout"), Outcome.TIMEOUT),
    ],
)
async def test_primary_failure_falls_back(error: Exception, outcome: Outcome) -> None:
    primary, fallback = ScriptedLLM("primary", error), ScriptedLLM("fallback")
    routed = await router_for(primary, fallback).generate(LLMRole.EXTRACTION, request(), Answer)
    assert routed.result.model == fallback.model
    assert [a.outcome for a in routed.attempts] == [outcome, Outcome.OK]
    assert [a.model for a in routed.attempts] == [primary.model, fallback.model]


async def test_primary_that_hangs_past_the_timeout_falls_back() -> None:
    primary, fallback = ScriptedLLM("primary", hang=True), ScriptedLLM("fallback")
    routed = await router_for(primary, fallback, timeout_s=0.05).generate(
        LLMRole.EXTRACTION, request(), Answer
    )
    assert routed.result.model == fallback.model
    assert routed.attempts[0].outcome is Outcome.TIMEOUT


async def test_rate_limit_goes_to_the_caller_without_fallback() -> None:
    primary = ScriptedLLM("primary", RateLimitedError("slow down", retry_after_s=20))
    fallback = ScriptedLLM("fallback")
    with pytest.raises(RateLimitedError) as caught:
        await generate(router_for(primary, fallback))
    assert caught.value.retry_after_s == 20
    assert [a.outcome for a in caught.value.attempts] == [Outcome.RATE_LIMITED]
    assert fallback.calls == 0


async def test_both_failing_raises_with_every_attempt_and_its_cost() -> None:
    primary = ScriptedLLM("primary", RefusalError("declined", usage=BILLED))
    fallback = ScriptedLLM("fallback", ProviderError("down", usage=BILLED))
    with pytest.raises(AllProvidersFailedError) as caught:
        await generate(router_for(primary, fallback))
    error = caught.value
    assert [a.outcome for a in error.attempts] == [Outcome.REFUSAL, Outcome.ERROR]
    assert error.usage == BILLED + BILLED


async def test_no_fallback_configured_raises_after_one_attempt() -> None:
    with pytest.raises(AllProvidersFailedError) as caught:
        await generate(router_for(ScriptedLLM("primary", ProviderError("down")), None))
    assert len(caught.value.attempts) == 1


async def test_successful_call_counts_failed_attempts_in_usage() -> None:
    primary = ScriptedLLM("primary", RefusalError("declined", usage=BILLED))
    routed = await router_for(primary, ScriptedLLM("fallback")).generate(
        LLMRole.EXTRACTION, request(), Answer
    )
    answer_usage = routed.result.usage
    assert routed.usage == BILLED + answer_usage


async def test_cancellation_propagates_and_skips_the_fallback() -> None:
    primary, fallback = ScriptedLLM("primary", hang=True), ScriptedLLM("fallback")
    task = asyncio.create_task(generate(router_for(primary, fallback)))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert fallback.calls == 0


async def test_programming_errors_are_not_treated_as_provider_failures() -> None:
    primary = ScriptedLLM("primary", KeyError("bug in adapter"))
    fallback = ScriptedLLM("fallback")
    with pytest.raises(KeyError):
        await generate(router_for(primary, fallback))
    assert fallback.calls == 0


async def test_embedding_falls_back_too() -> None:
    router = ModelRouter(
        llm=dict.fromkeys(LLMRole, Route(primary=FakeLLM())),
        embedding=Route(primary=FailingEmbedder(), fallback=FakeEmbedder()),
        image=Route(primary=FakeImageModel()),
    )
    routed = await router.embed(["a beat"])
    assert [a.outcome for a in routed.attempts] == [Outcome.ERROR, Outcome.OK]
    assert len(routed.result.vectors) == 1


async def test_image_primary_draws_and_fallback_is_untouched() -> None:
    primary, fallback = ScriptedImageModel("primary"), ScriptedImageModel("fallback")
    routed = await image_router_for(primary, fallback).render(SCENE)
    assert routed.result.model == primary.model
    assert [a.outcome for a in routed.attempts] == [Outcome.OK]
    assert routed.usage == BILLED
    assert fallback.calls == 0


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (ProviderError("503 from provider"), Outcome.ERROR),
        (RefusalError("declined"), Outcome.REFUSAL),
        (ProviderTimeoutError("provider said timeout"), Outcome.TIMEOUT),
    ],
)
async def test_image_primary_failure_falls_back(error: Exception, outcome: Outcome) -> None:
    primary, fallback = ScriptedImageModel("primary", error), ScriptedImageModel("fallback")
    routed = await image_router_for(primary, fallback).render(SCENE)
    assert routed.result.model == fallback.model
    assert [a.outcome for a in routed.attempts] == [outcome, Outcome.OK]


async def test_image_primary_that_hangs_past_the_timeout_falls_back() -> None:
    primary, fallback = ScriptedImageModel("primary", hang=True), ScriptedImageModel("fallback")
    routed = await image_router_for(primary, fallback, timeout_s=0.05).render(SCENE)
    assert routed.result.model == fallback.model
    assert routed.attempts[0].outcome is Outcome.TIMEOUT


async def test_image_rate_limit_goes_to_the_caller_without_fallback() -> None:
    primary = ScriptedImageModel("primary", RateLimitedError("slow down", retry_after_s=20))
    fallback = ScriptedImageModel("fallback")
    with pytest.raises(RateLimitedError) as caught:
        await image_router_for(primary, fallback).render(SCENE)
    assert [a.outcome for a in caught.value.attempts] == [Outcome.RATE_LIMITED]
    assert fallback.calls == 0


async def test_image_both_failing_raises_with_every_attempt_and_its_cost() -> None:
    primary = ScriptedImageModel("primary", RefusalError("declined", usage=BILLED))
    fallback = ScriptedImageModel("fallback", ProviderError("down"))
    with pytest.raises(AllProvidersFailedError) as caught:
        await image_router_for(primary, fallback).render(SCENE)
    assert [a.outcome for a in caught.value.attempts] == [Outcome.REFUSAL, Outcome.ERROR]
    assert caught.value.usage == BILLED


async def test_image_refusal_can_go_to_the_caller_to_rephrase_first() -> None:
    primary = ScriptedImageModel("primary", RefusalError("declined", usage=BILLED))
    fallback = ScriptedImageModel("fallback")
    router = image_router_for(primary, fallback)
    with pytest.raises(RefusalError) as caught:
        await router.render(SCENE, fallback_on_refusal=False)
    assert [a.outcome for a in caught.value.attempts] == [Outcome.REFUSAL]
    assert caught.value.attempts[0].usage == BILLED
    assert fallback.calls == 0


async def test_image_other_failures_still_fall_back_when_refusals_dont() -> None:
    primary = ScriptedImageModel("primary", ProviderError("503"))
    fallback = ScriptedImageModel("fallback")
    routed = await image_router_for(primary, fallback).render(SCENE, fallback_on_refusal=False)
    assert routed.result.model == fallback.model


def test_the_router_names_its_primary_models() -> None:
    router = image_router_for(ScriptedImageModel("primary"), ScriptedImageModel("fallback"))
    assert router.image_model.model == "primary"
    assert router.llm_model(LLMRole.DIRECTOR).provider == "fake"


def test_every_llm_role_needs_a_route() -> None:
    with pytest.raises(ValueError, match="director"):
        ModelRouter(
            llm={LLMRole.EXTRACTION: Route(primary=FakeLLM())},
            embedding=Route(primary=FakeEmbedder()),
            image=Route(primary=FakeImageModel()),
        )


async def test_default_settings_build_an_all_fake_router() -> None:
    router = build_router(Settings())
    routed = await router.generate(LLMRole.EXTRACTION, request(), Answer)
    assert routed.result.model.provider == "fake"
    assert routed.usage.cost_usd == 0
    assert router.batch_llm(LLMRole.EXTRACTION).model.provider == "fake"
    rendered = await router.render(SCENE)
    assert rendered.result.model.provider == "fake"
    assert rendered.usage.cost_usd == 0


def test_real_adapters_are_rejected_until_they_exist() -> None:
    with pytest.raises(ValidationError, match="RUT-37"):
        Settings(model_adapters="real")
