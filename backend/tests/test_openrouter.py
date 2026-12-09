"""The OpenRouter adapters against faked HTTP responses (``httpx2.MockTransport``): no network,
no key, $0. What a real call looks like is checked by hand with ``bookapp render`` (RUT-37)."""

import base64
import json
import logging
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from pydantic import BaseModel, SecretStr, ValidationError

from adapters import (
    AdapterError,
    ImageRequest,
    InvalidOutputError,
    LLMRequest,
    LLMRole,
    Message,
    ProviderError,
    ProviderTimeoutError,
    RateLimitedError,
    RefusalError,
    build_router,
)
from adapters.fake.image import SCENE_PATH
from adapters.openrouter import OpenRouterClient, OpenRouterImageModel, OpenRouterLLM
from app.settings import Settings

pytestmark = pytest.mark.anyio

KEY = "sk-or-test-not-a-real-key-1234567890"
LLM_ID = "google/test-flash"
IMAGE_ID = "google/test-image"
SCENE = SCENE_PATH.read_bytes()

type Handler = Callable[[httpx2.Request], httpx2.Response]
type JSONBody = dict[str, Any]


class Answer(BaseModel):
    moment: int
    image_prompt: str


REQUEST = LLMRequest(
    prompt_id="prompt_writer",
    prompt_version=1,
    system="You write image prompts.",
    messages=(Message(role="user", content="The passage."),),
    max_output_tokens=300,
)


def client(handler: Handler) -> tuple[OpenRouterClient, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(record))
    return OpenRouterClient(SecretStr(KEY), http=http), seen


def chat(content: object, *, finish_reason: str = "stop", cost: object = 0.0042) -> JSONBody:
    return {
        "choices": [
            {
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish_reason,
            }
        ],
        "usage": {"prompt_tokens": 1200, "completion_tokens": 80, "cost": cost},
    }


def images(encoded: str | None, *, media_type: str = "image/png") -> JSONBody:
    data = [] if encoded is None else [{"b64_json": encoded, "media_type": media_type}]
    return {"data": data, "usage": {"prompt_tokens": 40, "completion_tokens": 1290, "cost": 0.039}}


def answer(body: JSONBody, status: int = 200, headers: dict[str, str] | None = None) -> Handler:
    return lambda _: httpx2.Response(status, json=body, headers=headers)


# The prompt writer's LLM


async def test_a_structured_answer_comes_back_with_its_usage_and_cost() -> None:
    content = json.dumps({"moment": 2, "image_prompt": "a quiet kitchen at dawn"})
    or_client, seen = client(answer(chat(content)))
    result = await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)

    assert result.output == Answer(moment=2, image_prompt="a quiet kitchen at dawn")
    assert str(result.model) == f"openrouter/{LLM_ID}@1"
    assert result.usage.input_tokens == 1200
    assert result.usage.output_tokens == 80
    assert result.usage.cost_usd == Decimal("0.0042")

    [request] = seen
    assert request.url == "https://openrouter.ai/api/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    assert KEY not in str(request.url)
    body = json.loads(request.content)
    assert body["model"] == LLM_ID
    assert body["messages"] == [
        {"role": "system", "content": "You write image prompts."},
        {"role": "user", "content": "The passage."},
    ]
    assert body["max_tokens"] == 300
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["response_format"]["json_schema"]["schema"] == Answer.model_json_schema()
    assert body["provider"] == {"require_parameters": True}


async def test_a_fenced_json_answer_is_accepted() -> None:
    content = '```json\n{"moment": 1, "image_prompt": "rain"}\n```'
    or_client, _ = client(answer(chat(content)))
    result = await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)
    assert result.output.image_prompt == "rain"


async def test_an_answer_outside_the_schema_is_invalid_output_and_still_costs() -> None:
    content = json.dumps({"moment": "the second one", "image_prompt": "SECRET-BOOK-WORDS"})
    or_client, _ = client(answer(chat(content)))
    with pytest.raises(InvalidOutputError) as caught:
        await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)
    assert caught.value.usage is not None
    assert caught.value.usage.cost_usd == Decimal("0.0042")
    assert "moment" in str(caught.value)
    assert "SECRET-BOOK-WORDS" not in str(caught.value)  # model output never goes in errors


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (chat(None, finish_reason="content_filter"), RefusalError),
        (chat(""), InvalidOutputError),
        ({"choices": [], "usage": {}}, ProviderError),
        ({"choices": [{"error": {"code": 502}, "finish_reason": "error"}]}, ProviderError),
    ],
)
async def test_answers_without_usable_content_raise(
    body: JSONBody, error: type[AdapterError]
) -> None:
    or_client, _ = client(answer(body))
    with pytest.raises(error):
        await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)


async def test_a_refusal_message_is_a_refusal() -> None:
    body = chat(None)
    body["choices"][0]["message"]["refusal"] = "I can't help with that."
    or_client, _ = client(answer(body))
    with pytest.raises(RefusalError):
        await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)


async def test_a_missing_cost_is_recorded_as_zero_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    content = json.dumps({"moment": 1, "image_prompt": "rain"})
    or_client, _ = client(answer(chat(content, cost=None)))
    with caplog.at_level(logging.WARNING):
        result = await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)
    assert result.usage.cost_usd == 0
    assert "no usage.cost" in caplog.text


# The image model


async def test_an_image_comes_back_decoded_with_its_size_and_cost() -> None:
    or_client, seen = client(answer(images(base64.b64encode(SCENE).decode())))
    model = OpenRouterImageModel(or_client, IMAGE_ID, aspect_ratio="3:4", resolution="1K")
    result = await model.render(ImageRequest(prompt="a lighthouse", seed=42))

    assert result.image == SCENE
    assert result.media_type == "image/png"
    assert (result.width, result.height) > (0, 0)
    assert result.usage.cost_usd == Decimal("0.039")
    assert str(result.model) == f"openrouter/{IMAGE_ID}@1"

    [request] = seen
    assert request.url == "https://openrouter.ai/api/v1/images"
    assert json.loads(request.content) == {
        "model": IMAGE_ID,
        "prompt": "a lighthouse",
        "aspect_ratio": "3:4",
        "resolution": "1K",
        "n": 1,
        "response_format": "b64_json",
    }


async def test_no_image_is_a_refusal() -> None:
    or_client, _ = client(answer(images(None)))
    with pytest.raises(RefusalError) as caught:
        await OpenRouterImageModel(or_client, IMAGE_ID).render(ImageRequest(prompt="x"))
    assert caught.value.usage is not None  # it was billed, so it's recorded


@pytest.mark.parametrize("encoded", ["not base64!", base64.b64encode(b"GIF89a....").decode()])
async def test_an_unreadable_image_is_a_provider_error(encoded: str) -> None:
    or_client, _ = client(answer(images(encoded)))
    with pytest.raises(ProviderError):
        await OpenRouterImageModel(or_client, IMAGE_ID).render(ImageRequest(prompt="x"))


# Errors, for both endpoints


def error_body(code: int, message: str = "nope", **metadata: object) -> JSONBody:
    error: JSONBody = {"code": code, "message": message}
    if metadata:
        error["metadata"] = metadata
    return {"error": error}


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (403, error_body(403, error_type="content_policy_violation"), RefusalError),
        (403, error_body(403, reasons=["violence"], flagged_input="..."), RefusalError),
        (403, error_body(403, "key disabled"), ProviderError),
        (401, error_body(401, "bad key"), ProviderError),
        (402, error_body(402, "insufficient credits"), ProviderError),
        (408, error_body(408), ProviderTimeoutError),
        (500, error_body(500), ProviderError),
        (502, error_body(502, error_type="provider_unavailable"), ProviderError),
        (503, error_body(503), ProviderError),
        (200, error_body(502, "failed upstream"), ProviderError),  # an error inside a 200
        (200, error_body(429, error_type="rate_limit_exceeded"), RateLimitedError),
    ],
)
async def test_error_responses_map_to_adapter_errors(
    status: int, body: JSONBody, expected: type[AdapterError]
) -> None:
    or_client, _ = client(answer(body, status))
    with pytest.raises(expected) as caught:
        await OpenRouterImageModel(or_client, IMAGE_ID).render(ImageRequest(prompt="x"))
    assert type(caught.value) is expected


async def test_a_rate_limit_says_when_to_retry() -> None:
    or_client, _ = client(answer(error_body(429, "slow down"), 429, {"Retry-After": "12"}))
    with pytest.raises(RateLimitedError) as caught:
        await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)
    assert caught.value.retry_after_s == 12


async def test_each_call_waits_the_adapter_timeout_not_the_shared_clients_default() -> None:
    seen: list[httpx2.Request] = []

    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=chat('{"title": "x"}'))

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(record)) as http:
        or_client = OpenRouterClient(SecretStr(KEY), http=http, timeout_s=65.0)
        await or_client.post("/chat/completions", {})
    assert seen[0].extensions["timeout"]["read"] == 65.0


async def test_a_body_that_isnt_json_is_a_provider_error() -> None:
    or_client, _ = client(lambda _: httpx2.Response(502, text="<html>Bad gateway</html>"))
    with pytest.raises(ProviderError, match="HTTP 502"):
        await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)


async def test_a_long_provider_message_is_cut_short() -> None:
    or_client, _ = client(answer(error_body(500, "x" * 5000), 500))
    with pytest.raises(ProviderError) as caught:
        await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)
    assert len(str(caught.value)) < 400


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (httpx2.ReadTimeout, ProviderTimeoutError),
        (httpx2.ConnectTimeout, ProviderTimeoutError),
        (httpx2.ConnectError, ProviderError),
    ],
)
async def test_transport_failures_map_to_adapter_errors(
    raised: type[httpx2.TransportError], expected: type[AdapterError]
) -> None:
    def fail(request: httpx2.Request) -> httpx2.Response:
        raise raised(f"failed talking to {request.url} with {KEY}", request=request)

    or_client, _ = client(fail)
    with pytest.raises(expected) as caught:
        await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)
    assert KEY not in str(caught.value)
    assert caught.value.__cause__ is None  # the original (with the URL and headers) is dropped


async def test_the_key_never_reaches_errors_or_logs(caplog: pytest.LogCaptureFixture) -> None:
    handlers = [
        answer(error_body(401, "bad key"), 401),
        answer(error_body(429), 429),
        answer(chat("not json")),
        answer(images(None)),
    ]
    with caplog.at_level(logging.DEBUG):
        for handler in handlers:
            or_client, _ = client(handler)
            with pytest.raises(AdapterError) as caught:
                await OpenRouterLLM(or_client, LLM_ID).generate(REQUEST, Answer)
            assert KEY not in str(caught.value)
            assert KEY not in repr(caught.value)
    assert KEY not in caplog.text


def test_a_client_needs_a_key() -> None:
    with pytest.raises(ValueError, match="API key"):
        OpenRouterClient(SecretStr(""))


# Settings and the factory


def test_real_adapters_need_a_key() -> None:
    with pytest.raises(ValidationError, match="BOOKAPP_OPENROUTER_API_KEY"):
        Settings(model_adapters="real")
    with pytest.raises(ValidationError, match="BOOKAPP_OPENROUTER_API_KEY"):
        Settings(model_adapters="real", openrouter_api_key="")


def test_the_key_stays_out_of_the_settings_repr() -> None:
    settings = Settings(model_adapters="real", openrouter_api_key=KEY)
    assert KEY not in repr(settings)
    assert KEY not in str(settings.model_dump())


def test_real_settings_put_openrouter_behind_the_prompt_writer_and_image_roles() -> None:
    settings = Settings(
        model_adapters="real",
        openrouter_api_key=KEY,
        prompt_model=LLM_ID,
        image_model=IMAGE_ID,
    )
    router = build_router(settings)  # builds without touching the network
    assert str(router.llm_model(LLMRole.DIRECTOR)) == f"openrouter/{LLM_ID}@1"
    assert str(router.image_model) == f"openrouter/{IMAGE_ID}@1"
    # Roles that are skipped for now stay on fakes.
    assert router.llm_model(LLMRole.EXTRACTION).provider == "fake"


async def test_a_real_router_calls_openrouter_through_the_given_client() -> None:
    content = json.dumps({"moment": 1, "image_prompt": "rain"})
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=chat(content))

    settings = Settings(model_adapters="real", openrouter_api_key=KEY, prompt_model=LLM_ID)
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handle)) as http:
        router = build_router(settings, http=http)
        routed = await router.generate(LLMRole.DIRECTOR, REQUEST, Answer)
    assert routed.result.output.image_prompt == "rain"
    assert routed.usage.cost_usd == Decimal("0.0042")
    assert len(seen) == 1
