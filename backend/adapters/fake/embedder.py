"""Fake embedder: a deterministic unit vector from a hash of the text. $0, offline.

It carries no meaning: only identical texts are close. Values are rounded to half precision,
the precision pgvector stores beat embeddings in, so what Postgres returns equals what we sent.
"""

import hashlib
import math
import struct
from collections.abc import Sequence
from decimal import Decimal

from adapters.types import EMBEDDING_DIMS, EmbeddingResult, ModelRef, Usage

FAKE_EMBEDDER = ModelRef(provider="fake", model="fake-embedder", version="1")
CHARS_PER_TOKEN = 4


def fake_vector(text: str, dims: int = EMBEDDING_DIMS) -> tuple[float, ...]:
    raw = hashlib.shake_256(text.encode()).digest(dims * 2)
    halves = struct.unpack(f"<{dims}H", raw)
    values = [(half - 32768) / 32768 for half in halves]  # uniform in [-1, 1)
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    unit = [v / norm for v in values]
    return struct.unpack(f"<{dims}e", struct.pack(f"<{dims}e", *unit))  # round to float16


class FakeEmbedder:
    def __init__(self, dims: int = EMBEDDING_DIMS) -> None:
        self._dims = dims

    @property
    def model(self) -> ModelRef:
        return FAKE_EMBEDDER

    @property
    def dims(self) -> int:
        return self._dims

    async def embed(self, texts: Sequence[str]) -> EmbeddingResult:
        usage = Usage(
            input_tokens=sum(len(text) // CHARS_PER_TOKEN + 1 for text in texts),
            output_tokens=0,
            cost_usd=Decimal(0),
        )
        vectors = tuple(fake_vector(text, self._dims) for text in texts)
        return EmbeddingResult(vectors=vectors, model=FAKE_EMBEDDER, usage=usage)
