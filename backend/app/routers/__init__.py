"""HTTP routers. Product endpoints go under ``/v1``; operational ones (``/healthz``) do not."""

from app.routers import catalog, health, images, library, locate, push, renders

__all__ = ["catalog", "health", "images", "library", "locate", "push", "renders"]
