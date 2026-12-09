import struct

import pytest

from adapters.fake.image import SCENE_PATH
from adapters.image_size import UnknownImageError, image_size


def jpeg(width: int, height: int) -> bytes:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    sof = b"\xff\xc0" + struct.pack(">HBHH", 17, 8, height, width) + b"\x00" * 10
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def webp(chunk: bytes, payload: bytes) -> bytes:
    body = b"WEBP" + chunk + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(body)) + body


def test_png() -> None:
    media_type, width, height = image_size(SCENE_PATH.read_bytes())
    assert media_type == "image/png"
    assert width > 0
    assert height > 0


def test_jpeg() -> None:
    assert image_size(jpeg(768, 1024)) == ("image/jpeg", 768, 1024)


def test_webp_extended() -> None:
    payload = b"\x00" * 4 + (767).to_bytes(3, "little") + (1023).to_bytes(3, "little")
    assert image_size(webp(b"VP8X", payload)) == ("image/webp", 768, 1024)


def test_webp_lossless() -> None:
    bits = (768 - 1) | ((1024 - 1) << 14)
    payload = b"\x2f" + bits.to_bytes(4, "little") + b"\x00" * 8
    assert image_size(webp(b"VP8L", payload)) == ("image/webp", 768, 1024)


def test_webp_lossy() -> None:
    payload = b"\x00" * 3 + b"\x9d\x01\x2a" + struct.pack("<HH", 768, 1024) + b"\x00" * 4
    assert image_size(webp(b"VP8 ", payload)) == ("image/webp", 768, 1024)


@pytest.mark.parametrize("data", [b"", b"GIF89a" + b"\x00" * 40, b"\xff\xd8\xff\xd9", b"RIFF"])
def test_anything_else_is_refused(data: bytes) -> None:
    with pytest.raises(UnknownImageError):
        image_size(data)
