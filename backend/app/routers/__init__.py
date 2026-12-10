"""HTTP routers. Product endpoints go under ``/v1``; operational ones (``/healthz``) do not."""

from app.routers import health, images, locate, renders

__all__ = ["health", "images", "locate", "renders"]
