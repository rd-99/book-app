import math
import struct

import pytest

from adapters import EMBEDDING_DIMS
from adapters.fake import FakeEmbedder

pytestmark = pytest.mark.anyio


async def test_vectors_have_768_dims_and_unit_length() -> None:
    result = await FakeEmbedder().embed(["the masquerade dance", "a quiet library"])
    assert len(result.vectors) == 2
    for vector in result.vectors:
        assert len(vector) == EMBEDDING_DIMS
        assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, abs_tol=1e-3)


async def test_same_text_gives_byte_identical_vectors() -> None:
    first = await FakeEmbedder().embed(["the masquerade dance"])
    second = await FakeEmbedder().embed(["the masquerade dance"])
    pack = struct.Struct(f"<{EMBEDDING_DIMS}d").pack
    assert pack(*first.vectors[0]) == pack(*second.vectors[0])


async def test_different_texts_give_different_vectors() -> None:
    result = await FakeEmbedder().embed(["one", "two"])
    assert result.vectors[0] != result.vectors[1]


async def test_values_survive_half_precision_unchanged() -> None:
    """pgvector halfvec stores float16, so the fake already produces float16 values."""
    (vector,) = (await FakeEmbedder().embed(["x"])).vectors
    pack = f"<{EMBEDDING_DIMS}e"
    assert struct.unpack(pack, struct.pack(pack, *vector)) == vector


async def test_costs_nothing() -> None:
    result = await FakeEmbedder().embed(["x"])
    assert result.usage.cost_usd == 0
