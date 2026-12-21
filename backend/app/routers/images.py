"""Serves the images bucket at ``/img/<key>`` on the laptop (PRODUCT.md §12 "Data stores").

Later a CDN in front of the bucket serves the same keys and this route goes unused: point
``BOOKAPP_IMAGE_BASE_URL`` at the CDN. Keys are unguessable and never change content, so the
response may be cached forever. Only rendered images and style previews are served, nothing else
in the bucket.
"""

from fastapi import APIRouter, HTTPException, Response, status

from adapters.storage import InvalidKeyError, ObjectNotFoundError, validate_key
from app.dependencies import ImagesDep
from pipeline.styles import PREVIEW_PREFIX

router = APIRouter(tags=["images"])

SERVED_PREFIXES = ("renders/", PREVIEW_PREFIX)
MEDIA_TYPES = {".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg"}
CACHE_FOREVER = "public, max-age=31536000, immutable"


@router.get("/img/{key:path}", include_in_schema=False)
async def get_image(key: str, images: ImagesDep) -> Response:
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, "image not found")
    suffix = key[key.rfind(".") :] if "." in key else ""
    if not key.startswith(SERVED_PREFIXES) or suffix not in MEDIA_TYPES:
        raise not_found
    try:
        data = await images.get(validate_key(key))
    except (InvalidKeyError, ObjectNotFoundError):
        raise not_found from None
    return Response(data, media_type=MEDIA_TYPES[suffix], headers={"Cache-Control": CACHE_FOREVER})
