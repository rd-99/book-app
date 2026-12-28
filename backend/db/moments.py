"""What a reader has images of (PRODUCT.md §11 "Screens": Moments, §12 "Data stores").

Renders are shared between readers (one row per ``render_key``), so whose they are is kept here.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Text, UniqueConstraint, func
from sqlalchemy import false as sql_false
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Moment(Base):
    """A place in a book where a reader asked for an image. Every image they ask for there, in
    any style or with a tweak, belongs to the same Moment."""

    __tablename__ = "moments"
    __table_args__ = (
        UniqueConstraint("user_id", "book_id", "seq"),
        CheckConstraint("seq >= 1", name="seq_positive"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "mo_7f3k9q2m4x"
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id", ondelete="CASCADE"))
    book_id: Mapped[str] = mapped_column(
        Text, ForeignKey("books.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)  # its renders' cutoff_seq
    favorite: Mapped[bool] = mapped_column(server_default=sql_false())
    # The image the reader chose to stand for it; none until they choose.
    shown_render_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("renders.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MomentRender(Base):
    """An image the reader asked for, finished or not."""

    __tablename__ = "moment_renders"

    moment_id: Mapped[str] = mapped_column(
        Text, ForeignKey("moments.id", ondelete="CASCADE"), primary_key=True
    )
    render_id: Mapped[str] = mapped_column(
        Text, ForeignKey("renders.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
