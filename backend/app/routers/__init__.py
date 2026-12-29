"""HTTP routers. Product endpoints go under ``/v1``; operational ones (``/healthz``) do not."""

from app.routers import (
    catalog,
    events,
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
    "events",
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
