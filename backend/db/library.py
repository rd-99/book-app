"""Readers and their libraries (PRODUCT.md §7 "Data model": UserBook; §12 "Data stores").

No accounts yet: RUT-11's device tokens are skipped, because sign-in will come with OAuth.
Until then there's one built-in reader, ``us_local``, created by the migration, and every
request acts as it (``app.dependencies.get_reader``). OAuth will swap in the signed-in reader
there; these tables stay as they are.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base

LOCAL_READER_ID = "us_local"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "us_7f3k9q2m4x"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserBook(Base):
    """A book in a reader's library, and how far they've read (§7 "Progress")."""

    __tablename__ = "user_books"
    __table_args__ = (CheckConstraint("furthest_seq >= 0", name="furthest_seq_not_negative"),)

    user_id: Mapped[str] = mapped_column(
        Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    book_id: Mapped[str] = mapped_column(
        Text, ForeignKey("books.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # The last paragraph read; 0 is "not started" (seq starts at 1, §7 "Parser rules").
    furthest_seq: Mapped[int] = mapped_column(Integer, server_default="0")
    # The style this book's new images are drawn in; none for the reader's default (§9 "Styles").
    style_id: Mapped[str | None] = mapped_column(Text, ForeignKey("styles.id", ondelete="SET NULL"))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
