"""Values that cross the adapter boundary: requests, results, usage (PRODUCT.md §10)."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Beat embeddings: 768 numbers per beat, stored as pgvector half-precision (PRODUCT.md §8).
EMBEDDING_DIMS = 768


class ModelRef(BaseModel):
    """Which model answered. Goes into cost records and cache keys."""

    model_config = ConfigDict(frozen=True)

    provider: str
    model: str
    version: str

    def __str__(self) -> str:
        return f"{self.provider}/{self.model}@{self.version}"


class Usage(BaseModel):
    """Tokens and cost of one call, ready for a cost record. Fakes report $0."""

    model_config = ConfigDict(frozen=True)

    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: Decimal = Field(ge=0)

    @classmethod
    def zero(cls) -> "Usage":
        return cls(input_tokens=0, output_tokens=0, cost_usd=Decimal(0))

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cost_usd=self.cost_usd + other.cost_usd,
        )


class Message(BaseModel):
    model_config = ConfigDict(frozen=True)

    role: Literal["user", "assistant"]
    content: str


class LLMRequest(BaseModel):
    """One structured-output call.

    ``prompt_id`` and ``prompt_version`` name the prompt template that produced this request.
    Fixtures, evals and cost records group by them, so change the version whenever the prompt
    or its output schema changes.
    """

    model_config = ConfigDict(frozen=True)

    # Used in fixture paths, so kept to a safe alphabet.
    prompt_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_.-]*$", max_length=100)
    prompt_version: int = Field(ge=1)
    system: str
    messages: tuple[Message, ...] = Field(min_length=1)
    max_output_tokens: int = Field(default=4096, ge=1)
    temperature: float = Field(default=0.0, ge=0, le=2)

    @property
    def prompt_key(self) -> str:
        return f"{self.prompt_id}@v{self.prompt_version}"

    def input_hash(self) -> str:
        """SHA-256 of everything sent to the model except the prompt name, as canonical JSON."""
        payload = self.model_dump(mode="json", exclude={"prompt_id", "prompt_version"})
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class LLMResult[T: BaseModel]:
    output: T  # already validated against the requested schema
    model: ModelRef
    usage: Usage


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vectors: tuple[tuple[float, ...], ...]  # one per input text, in order
    model: ModelRef
    usage: Usage


class ImageRequest(BaseModel):
    """One scene render. On the simple path an image comes from the prompt alone: no reference
    images and no edits (PRODUCT.md §10; those come back with reference sheets, DEFERRED.md §10).

    ``seed`` picks the variant: the same prompt and seed should give the same image wherever the
    provider allows it.
    """

    model_config = ConfigDict(frozen=True)

    prompt: str = Field(min_length=1)
    seed: int = Field(default=0, ge=0)


@dataclass(frozen=True, slots=True)
class ImageResult:
    image: bytes  # encoded as the provider returned it; ``media_type`` says how
    media_type: str  # e.g. "image/png"
    width: int
    height: int
    model: ModelRef
    usage: Usage


@dataclass(frozen=True, slots=True)
class BatchItem:
    """One request in a batch. ``custom_id`` comes back with its result, as in provider APIs."""

    custom_id: str
    request: LLMRequest


class BatchState(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


@dataclass(frozen=True, slots=True)
class BatchStatus[T: BaseModel]:
    state: BatchState
    # Filled when completed. Each item either succeeded or failed on its own.
    results: dict[str, "LLMResult[T] | Exception"]


class Outcome(StrEnum):
    OK = "ok"
    TIMEOUT = "timeout"
    ERROR = "error"
    REFUSAL = "refusal"
    INVALID_OUTPUT = "invalid_output"
    RATE_LIMITED = "rate_limited"


@dataclass(frozen=True, slots=True)
class Attempt:
    """One provider call made by the router, successful or not. Failed attempts can cost too."""

    model: ModelRef
    outcome: Outcome
    usage: Usage | None
    elapsed_ms: int
    detail: str = ""


def total_usage(attempts: Sequence[Attempt]) -> Usage:
    total = Usage.zero()
    for attempt in attempts:
        if attempt.usage is not None:
            total += attempt.usage
    return total
