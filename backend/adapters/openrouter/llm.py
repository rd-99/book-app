"""A real LLM through OpenRouter's chat completions, with structured output (PRODUCT.md §10).

Used for the prompt writer (the ``director`` role). The answer must match the schema the caller
asks for; anything else is ``InvalidOutputError``, so the router can fall back.
"""

from collections.abc import Sequence

from pydantic import BaseModel, ValidationError

from adapters.errors import InvalidOutputError, ProviderError, RefusalError
from adapters.openrouter.client import JSON, PROVIDER, OpenRouterClient, error_for, usage_of
from adapters.types import BatchItem, BatchStatus, LLMRequest, LLMResult, ModelRef

# OpenRouter model ids name one model, so the version only changes if we decide it should.
MODEL_VERSION = "1"


def model_ref(model_id: str) -> ModelRef:
    return ModelRef(provider=PROVIDER, model=model_id, version=MODEL_VERSION)


class OpenRouterLLM:
    def __init__(
        self, client: OpenRouterClient, model_id: str, *, reasoning_effort: str | None = "low"
    ) -> None:
        self._client = client
        self._model = model_ref(model_id)
        # The prompt writer has ~1-3 s (§10 "Latency budget"), so keep thinking short.
        self._reasoning_effort = reasoning_effort

    @property
    def model(self) -> ModelRef:
        return self._model

    def body[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> JSON:
        """The chat completions request for ``request``, answering in ``schema``."""
        messages = [{"role": "system", "content": request.system}]
        messages += [{"role": m.role, "content": m.content} for m in request.messages]
        body: JSON = {
            "model": self._model.model,
            "messages": messages,
            "max_tokens": request.max_output_tokens,
            "temperature": request.temperature,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.prompt_id.replace(".", "_").replace("-", "_"),
                    "strict": True,
                    "schema": schema.model_json_schema(),
                },
            },
            # Only providers that honour the schema; never one that would ignore it.
            "provider": {"require_parameters": True},
        }
        if self._reasoning_effort is not None:
            body["reasoning"] = {"effort": self._reasoning_effort}
        return body

    async def generate[T: BaseModel](self, request: LLMRequest, schema: type[T]) -> LLMResult[T]:
        payload = await self._client.post("/chat/completions", self.body(request, schema))
        usage = usage_of(payload)
        choices = payload.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices else None
        if not isinstance(choice, dict):
            msg = "OpenRouter returned no choices"
            raise ProviderError(msg, usage=usage)
        if isinstance(choice.get("error"), dict):
            error = error_for(200, {"error": choice["error"]})
            error.usage = usage
            raise error
        message = choice.get("message")
        message = message if isinstance(message, dict) else {}
        if message.get("refusal") or choice.get("finish_reason") == "content_filter":
            msg = f"{self._model} declined to answer"
            raise RefusalError(msg, usage=usage)
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            msg = f"{self._model} returned no content (finish_reason={choice.get('finish_reason')})"
            raise InvalidOutputError(msg, usage=usage)
        try:
            output = schema.model_validate_json(_strip_fence(content))
        except ValidationError as error:
            # The error lists field names and problems only, never the content (book-derived).
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or '(root)'}: {e['type']}" for e in error.errors()
            )
            msg = f"{self._model} answered outside {schema.__name__}: {problems}"
            raise InvalidOutputError(msg, usage=usage) from None
        return LLMResult(output=output, model=self._model, usage=usage)

    async def submit_batch(self, items: Sequence[BatchItem], schema: type[BaseModel]) -> str:
        """Batches are for canon extraction, which is skipped for now (DEFERRED.md §8)."""
        raise NotImplementedError

    async def poll_batch[T: BaseModel](self, batch_id: str, schema: type[T]) -> BatchStatus[T]:
        raise NotImplementedError


def _strip_fence(content: str) -> str:
    """Some providers wrap JSON in a Markdown fence even in JSON mode."""
    text = content.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```")
    return text
