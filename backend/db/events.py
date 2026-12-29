"""The few things only the app can see (PRODUCT.md §12 "API surface": Events, §13 "Metrics").
They're counted for the §13 metrics and nothing else reads them.
"""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class EventName(StrEnum):
    MOMENT_OPENED_OFFLINE = "moment_opened_offline"


class Event(Base):
    """One row per event. The app makes the ID, so an event sent twice counts once."""

    __tablename__ = "events"
    __table_args__ = (CheckConstraint("seq >= 1", name="seq_positive"),)

    user_id: Mapped[str] = mapped_column(
        Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)  # unique for this reader, not for all
    name: Mapped[EventName] = mapped_column(
        Enum(
            EventName,
            name="event_name",
            native_enum=False,
            create_constraint=True,
            length=32,
            values_callable=lambda names: [name.value for name in names],
        )
    )
    # Which Moment: the app may not know its ID yet.
    book_id: Mapped[str] = mapped_column(
        Text, ForeignKey("books.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # by the phone's clock
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
