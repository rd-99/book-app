"""Errors adapters raise. The router falls back on the ``Fallback*`` family only."""

from adapters.types import Attempt, Usage


class AdapterError(Exception):
    """A model call failed. ``usage`` is set when the provider billed for it anyway."""

    def __init__(self, message: str, *, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.usage = usage
        # Filled in by the router: every call it made before giving up.
        self.attempts: tuple[Attempt, ...] = ()


class FallbackError(AdapterError):
    """A failure the router answers by trying the fallback provider (PRODUCT.md §10)."""


class ProviderTimeoutError(FallbackError):
    pass


class ProviderError(FallbackError):
    """5xx, connection failures, malformed responses: anything not covered below."""


class RefusalError(FallbackError):
    """The provider declined to answer."""


class InvalidOutputError(FallbackError):
    """The model answered, but not in the requested schema."""


class RateLimitedError(AdapterError):
    """Not a fallback case: the caller requeues the job (PRODUCT.md §10 "Failure handling")."""

    def __init__(
        self, message: str, *, retry_after_s: float | None = None, usage: Usage | None = None
    ) -> None:
        super().__init__(message, usage=usage)
        self.retry_after_s = retry_after_s


class AllProvidersFailedError(AdapterError):
    """Primary and fallback both failed. ``attempts`` says how."""


class FixtureMismatchError(Exception):
    """A fake-LLM fixture no longer fits its schema. A bug to fix, never a fallback case."""


class UnsupportedSchemaError(TypeError):
    """The fake can't build a valid placeholder for this schema (e.g. a regex ``pattern``)."""
