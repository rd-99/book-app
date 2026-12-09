"""Cost records: one row per model call, failed ones included (PRODUCT.md §10 "Cost").

Every attempt the router makes becomes a row, so a render's cost adds up its prompt-writer and
image calls, retries and refusals included. Server only: no API returns these.
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from adapters.types import Outcome
from db.base import Base


class Step(StrEnum):
    """Which step of a render made the call (§10 "The real-time path")."""

    PROMPT_WRITER = "prompt_writer"
    IMAGE = "image"


def _enum[E: StrEnum](kind: type[E], name: str) -> Enum:
    return Enum(
        kind,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=16,
        values_callable=lambda kinds: [k.value for k in kinds],
    )


class ModelCall(Base):
    __tablename__ = "model_calls"
    __table_args__ = (
        CheckConstraint("elapsed_ms >= 0", name="elapsed_ms_not_negative"),
        CheckConstraint("cost_usd >= 0", name="cost_usd_not_negative"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    render_id: Mapped[str] = mapped_column(
        Text, ForeignKey("renders.id", ondelete="CASCADE"), index=True
    )
    step: Mapped[Step] = mapped_column(_enum(Step, "model_call_step"))
    model: Mapped[str] = mapped_column(Text)  # "provider/model@version"
    outcome: Mapped[Outcome] = mapped_column(_enum(Outcome, "model_call_outcome"))
    # Null when the provider reported nothing for the call (a timeout, a dropped connection).
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    elapsed_ms: Mapped[int] = mapped_column(Integer)
    detail: Mapped[str] = mapped_column(Text, server_default="")  # why it failed, if it did
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
