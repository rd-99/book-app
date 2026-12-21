"""Art styles (PRODUCT.md §9 "Styles"; §12 "API surface": ``/styles``).

Every reader gets the presets, plus the styles they described themselves. A preset's prompt is
never returned; a custom style's description is the reader's own words, so it is.
"""

from typing import Annotated

from fastapi import APIRouter, status
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.dependencies import ReaderDep, SessionDep, SettingsDep
from app.settings import Settings
from db import Style
from pipeline import styles

router = APIRouter(prefix="/v1", tags=["styles"])


def _storable(text: str) -> str:
    if "\0" in text:  # Postgres can't store it
        msg = "has a character that can't be used"
        raise ValueError(msg)
    return text


class StyleOut(BaseModel):
    id: str
    name: str
    description: str | None = Field(
        description="What the reader wrote, for a style of their own; null for a preset"
    )
    previews: list[str] = Field(
        description="Image URLs that show the style. Empty for a reader's own style."
    )


class StylesOut(BaseModel):
    styles: list[StyleOut] = Field(
        description="The presets in display order, then the reader's own, oldest first"
    )


class StyleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=styles.MAX_NAME_LENGTH),
        AfterValidator(_storable),
    ]
    description: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=styles.MIN_DESCRIPTION_LENGTH,
            max_length=styles.MAX_DESCRIPTION_LENGTH,
        ),
        AfterValidator(_storable),
    ] = Field(description="How images in this style look, e.g. 'charcoal sketch on rough paper'")


def _out(style: Style, settings: Settings) -> StyleOut:
    base = settings.image_base_url.rstrip("/")
    return StyleOut(
        id=style.id,
        name=style.name,
        description=None if style.owner_id is None else style.prompt,
        previews=[f"{base}/{key}" for key in style.preview_keys],
    )


@router.get("/styles")
async def list_styles(session: SessionDep, reader: ReaderDep, settings: SettingsDep) -> StylesOut:
    """The styles the reader can pick from."""
    found = await styles.list_styles(session, reader)
    return StylesOut(styles=[_out(style, settings) for style in found])


@router.post("/styles", status_code=status.HTTP_201_CREATED)
async def create_style(
    body: StyleRequest, session: SessionDep, reader: ReaderDep, settings: SettingsDep
) -> StyleOut:
    """Save a style the reader describes in words. It's theirs alone, and works in any book."""
    style = await styles.create_style(session, reader, body.name, body.description)
    await session.commit()
    return _out(style, settings)
