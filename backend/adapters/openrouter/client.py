"""The OpenRouter HTTP client shared by the LLM and image adapters (PRODUCT.md §10, §12).

Plain HTTP, no SDK: two endpoints (chat completions and images), and tests can answer every
request with ``httpx2.MockTransport``, so they never reach the network.

The API key is sent only in the ``Authorization`` header. It never goes into a URL, a log line or
an error message, and nothing here logs request or response bodies (they hold book text).
"""

import logging
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx2
from pydantic import SecretStr

from adapters.errors import (
    AdapterError,
    ProviderError,
    ProviderTimeoutError,
    RateLimitedError,
    RefusalError,
)
from adapters.types import Usage

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
PROVIDER = "openrouter"
# Provider messages go into errors, which end up in logs and the renders table. Keep them short.
MAX_MESSAGE_CHARS = 300
# OpenRouter's typed errors that mean "the model or its safety filter declined".
_REFUSAL_TYPES = {"content_policy_violation", "refusal", "moderation"}
_TIMEOUT_STATUSES = {408, 504}
_FORBIDDEN = 403
_TOO_MANY_REQUESTS = 429

type JSON = dict[str, Any]


class OpenRouterClient:
    """POSTs JSON to OpenRouter and maps its failures onto the adapter errors."""

    def __init__(
        self,
        api_key: SecretStr,
        *,
        base_url: str = DEFAULT_BASE_URL,
        http: httpx2.AsyncClient | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        if not api_key.get_secret_value():
            msg = "an OpenRouter API key is required"
            raise ValueError(msg)
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._http = http
        self._timeout_s = timeout_s

    def _client(self) -> httpx2.AsyncClient:
        # Created on first use: the API process builds the router but never calls a model.
        if self._http is None:
            self._http = httpx2.AsyncClient(timeout=self._timeout_s)
        return self._http

    async def post(self, path: str, body: JSON) -> JSON:
        """The response JSON of a successful call. Raises the adapter errors otherwise."""
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        try:
            # Per call, so a shared client's own default (5 s in httpx) never cuts a call short.
            response = await self._client().post(
                f"{self._base_url}{path}", json=body, headers=headers, timeout=self._timeout_s
            )
        except httpx2.TimeoutException as error:
            msg = f"OpenRouter didn't answer in time ({type(error).__name__})"
            raise ProviderTimeoutError(msg) from None
        except httpx2.TransportError as error:
            msg = f"couldn't reach OpenRouter ({type(error).__name__})"
            raise ProviderError(msg) from None

        try:
            payload = response.json()
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            msg = f"OpenRouter returned HTTP {response.status_code} without a JSON object"
            raise ProviderError(msg)
        if response.status_code >= httpx2.codes.BAD_REQUEST or "error" in payload:
            # An error can also come back inside a 200 (OpenRouter docs, "Errors").
            raise error_for(response.status_code, payload, response.headers.get("Retry-After"))
        return payload


def error_for(status: int, payload: JSON, retry_after: str | None = None) -> AdapterError:
    """The adapter error for an OpenRouter error body ``{"error": {code, message, metadata}}``."""
    error = payload.get("error")
    error = error if isinstance(error, dict) else {}
    code = error.get("code")
    if isinstance(code, int) and status < httpx2.codes.BAD_REQUEST:
        status = code  # an error inside a 200 carries the real status as its code
    metadata = error.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    error_type = metadata.get("error_type")
    message = f"OpenRouter HTTP {status}"
    if isinstance(error_type, str):
        message += f" {error_type}"
    text = error.get("message")
    if isinstance(text, str) and text:
        message += f": {text[:MAX_MESSAGE_CHARS]}"

    if status == _TOO_MANY_REQUESTS or error_type == "rate_limit_exceeded":
        return RateLimitedError(message, retry_after_s=_seconds(retry_after))
    if error_type in _REFUSAL_TYPES or (status == _FORBIDDEN and "reasons" in metadata):
        return RefusalError(message)
    if status in _TIMEOUT_STATUSES or error_type == "timeout":
        return ProviderTimeoutError(message)
    return ProviderError(message)


def _seconds(value: str | None) -> float | None:
    try:
        return max(float(value), 0.0) if value is not None else None
    except ValueError:
        return None


def usage_of(payload: JSON) -> Usage:
    """Tokens and the USD cost OpenRouter reports for the call (``usage.cost``)."""
    usage = payload.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    cost = _decimal(usage.get("cost"))
    if cost is None:
        logger.warning("OpenRouter response has no usage.cost; recording $0 for this call")
        cost = Decimal(0)
    return Usage(
        input_tokens=_count(usage.get("prompt_tokens")),
        output_tokens=_count(usage.get("completion_tokens")),
        cost_usd=cost,
    )


def _count(value: object) -> int:
    return value if isinstance(value, int) and value >= 0 else 0


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 else None
