import struct
import zlib

import pytest

from adapters import ImageRequest
from adapters.fake import FAKE_IMAGE_MODEL, FakeImageModel

pytestmark = pytest.mark.anyio


async def test_same_prompt_and_seed_give_the_same_bytes() -> None:
    request = ImageRequest(prompt="A lighthouse at dusk.", seed=3)
    first = await FakeImageModel().render(request)
    second = await FakeImageModel().render(request)
    assert first.image == second.image


async def test_returns_a_valid_png_of_the_stated_size_at_no_cost() -> None:
    result = await FakeImageModel().render(ImageRequest(prompt="A lighthouse at dusk."))
    assert result.media_type == "image/png"
    assert result.model == FAKE_IMAGE_MODEL
    assert result.usage.cost_usd == 0
    assert result.width < result.height  # portrait, like the phone screen

    data = result.image
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    chunks, offset = {}, 8
    while offset < len(data):
        (length,) = struct.unpack(">I", data[offset : offset + 4])
        kind, body = data[offset + 4 : offset + 8], data[offset + 8 : offset + 8 + length]
        (crc,) = struct.unpack(">I", data[offset + 8 + length : offset + 12 + length])
        assert zlib.crc32(kind + body) == crc
        chunks[kind] = chunks.get(kind, b"") + body
        offset += 12 + length
    width, height, depth, colour = struct.unpack(">IIBB", chunks[b"IHDR"][:10])
    assert (width, height) == (result.width, result.height)
    assert (depth, colour) == (8, 2)  # 8-bit RGB
    pixels = zlib.decompress(chunks[b"IDAT"])
    assert len(pixels) == height * (1 + width * 3)


def test_requests_need_a_prompt() -> None:
    with pytest.raises(ValueError, match="at least 1 character"):
        ImageRequest(prompt="")
