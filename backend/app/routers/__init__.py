"""HTTP routers. Product endpoints go under ``/v1``; operational ones (``/healthz``) do not."""

from app.routers import (
    catalog,
    health,
    images,
    imports,
    library,
    locate,
    moments,
    push,
    renders,
    reports,
    styles,
)

__all__ = [
    "catalog",
    "health",
    "images",
    "imports",
    "library",
    "locate",
    "moments",
    "push",
    "renders",
    "reports",
    "styles",
]
