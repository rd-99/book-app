from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import pytest
from pydantic import BaseModel, Field

from adapters import UnsupportedSchemaError
from adapters.fake import placeholder


class Trait(BaseModel):
    kind: Literal["hair", "eyes", "build"]
    value: Annotated[str, Field(min_length=3, max_length=40)]
    confidence: Annotated[float, Field(gt=0, le=1)]


class Node(BaseModel):
    label: str
    children: list["Node"] = Field(default_factory=list)


class Entity(BaseModel):
    id: UUID
    name: str
    aliases: Annotated[list[str], Field(min_length=2, max_length=3)]
    traits: list[Trait]
    first_paragraph: Annotated[int, Field(ge=1, le=3398)]
    role: Literal["focal", "present", "background"]
    nickname: str | None
    span: tuple[int, int]
    seen_at: datetime
    tree: Node
    note: str = "default kept"


def test_placeholder_is_valid_for_a_complex_schema() -> None:
    entity = placeholder(Entity, seed="s")
    assert len(entity.aliases) == 2
    assert 1 <= entity.first_paragraph <= 3398
    assert entity.nickname is None
    assert entity.note == "default kept"
    assert all(0 < trait.confidence <= 1 for trait in entity.traits)
    assert all(3 <= len(trait.value) <= 40 for trait in entity.traits)


def test_placeholder_is_deterministic_per_seed() -> None:
    first = placeholder(Entity, seed="same").model_dump_json()
    assert placeholder(Entity, seed="same").model_dump_json() == first
    assert placeholder(Entity, seed="other").model_dump_json() != first


def test_fields_get_different_values() -> None:
    entity = placeholder(Entity, seed="s")
    assert entity.aliases[0] != entity.aliases[1]


class WithPattern(BaseModel):
    code: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


def test_unsupported_schema_raises_clearly() -> None:
    with pytest.raises(UnsupportedSchemaError, match="pattern"):
        placeholder(WithPattern, seed="s")
