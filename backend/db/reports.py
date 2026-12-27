"""Images readers said look wrong (PRODUCT.md §13 "Report reasons"). Nobody reviews them: they're
counted for the §13 metrics.
"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class ReportReason(StrEnum):
    WRONG_MOMENT = "wrong_moment"
    CHARACTER_LOOKS_WRONG = "character_looks_wrong"
    SPOILER = "spoiler"
    SOMETHING_ELSE = "something_else"


class Report(Base):
    """One row per reader, image and reason, so a report sent twice counts once."""

    __tablename__ = "reports"

    render_id: Mapped[str] = mapped_column(
        Text, ForeignKey("renders.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    reason: Mapped[ReportReason] = mapped_column(
        Enum(
            ReportReason,
            name="report_reason",
            native_enum=False,
            create_constraint=True,
            length=32,
            values_callable=lambda kinds: [kind.value for kind in kinds],
        ),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
