"""Model adapters (real + fake) and router (PRODUCT.md §10, §12).

Every model call goes through ``ModelRouter``. Nothing outside ``adapters/`` imports a provider
SDK.
"""

from adapters.errors import (
    AdapterError,
    AllProvidersFailedError,
    FallbackError,
    FixtureMismatchError,
    InvalidOutputError,
    ProviderError,
    ProviderTimeoutError,
    RateLimitedError,
    RefusalError,
    UnsupportedSchemaError,
)
from adapters.factory import build_router
from adapters.protocols import LLM, Embedder, ImageModel
from adapters.router import LLMRole, ModelRouter, Route, Routed
from adapters.types import (
    EMBEDDING_DIMS,
    Attempt,
    BatchItem,
    BatchState,
    BatchStatus,
    EmbeddingResult,
    ImageRequest,
    ImageResult,
    LLMRequest,
    LLMResult,
    Message,
    ModelRef,
    Outcome,
    Usage,
)

__all__ = [
    "EMBEDDING_DIMS",
    "LLM",
    "AdapterError",
    "AllProvidersFailedError",
    "Attempt",
    "BatchItem",
    "BatchState",
    "BatchStatus",
    "Embedder",
    "EmbeddingResult",
    "FallbackError",
    "FixtureMismatchError",
    "ImageModel",
    "ImageRequest",
    "ImageResult",
    "InvalidOutputError",
    "LLMRequest",
    "LLMResult",
    "LLMRole",
    "Message",
    "ModelRef",
    "ModelRouter",
    "Outcome",
    "ProviderError",
    "ProviderTimeoutError",
    "RateLimitedError",
    "RefusalError",
    "Route",
    "Routed",
    "UnsupportedSchemaError",
    "Usage",
    "build_router",
]
