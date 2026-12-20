"""Where to push, and who's waiting for what (PRODUCT.md §12 "Real-time flow on the server").

Rows about a render last only as long as it's being drawn: the worker removes them when it's over.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class PushToken(Base):
    """A phone that gets a reader's notifications."""

    __tablename__ = "push_tokens"

    token: Mapped[str] = mapped_column(Text, primary_key=True)  # from iOS, as hexadecimal
    user_id: Mapped[str] = mapped_column(
        Text, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LiveActivityToken(Base):
    """One Live Activity on one phone, showing one render being drawn."""

    __tablename__ = "live_activity_tokens"

    token: Mapped[str] = mapped_column(Text, primary_key=True)
    render_id: Mapped[str] = mapped_column(
        Text, ForeignKey("renders.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RenderWaiter(Base):
    """A reader to notify when a render is ready. Renders are shared between readers (one row per
    ``render_key``), so who asked is kept here."""

    __tablename__ = "render_waiters"

    render_id: Mapped[str] = mapped_column(
        Text, ForeignKey("renders.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
