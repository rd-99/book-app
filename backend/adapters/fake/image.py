"""Fake image model: always the same checked-in placeholder scene. $0, offline, instant.

The bytes never depend on the prompt or seed, so they're trivially the same for the same input.
Tests that need to tell renders apart compare render keys, not image bytes.
"""

import struct
from pathlib import Path

from adapters.types import ImageRequest, ImageResult, ModelRef, Usage

FAKE_IMAGE_MODEL = ModelRef(provider="fake", model="fake-image", version="1")
SCENE_PATH = Path(__file__).parent / "scene.png"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _png_size(data: bytes) -> tuple[int, int]:
    if not data.startswith(_PNG_SIGNATURE) or data[12:16] != b"IHDR":
        msg = f"{SCENE_PATH} isn't a PNG"
        raise ValueError(msg)
    width, height = struct.unpack(">II", data[16:24])
    return width, height


class FakeImageModel:
    def __init__(self) -> None:
        self._image = SCENE_PATH.read_bytes()
        self._width, self._height = _png_size(self._image)

    @property
    def model(self) -> ModelRef:
        return FAKE_IMAGE_MODEL

    async def render(self, request: ImageRequest) -> ImageResult:
        return ImageResult(
            image=self._image,
            media_type="image/png",
            width=self._width,
            height=self._height,
            model=FAKE_IMAGE_MODEL,
            usage=Usage.zero(),
        )
