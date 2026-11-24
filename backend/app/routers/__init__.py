"""HTTP routers. Product endpoints go under ``/v1``; operational ones (``/healthz``) do not."""

from app.routers import health

__all__ = ["health"]
