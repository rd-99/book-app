"""The stored shingle index of each book (PRODUCT.md §7 "Resolving a position", §12 "Data stores").

One row per book, written at ingestion: ``pipeline.shingles.ShingleTable.pack()``. The matcher
loads it into memory the first time the book is matched. It holds hashes and word positions,
no book text.
"""

from sqlalchemy import CheckConstraint, ForeignKey, Integer, LargeBinary, Text
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class ShingleIndex(Base):
    __tablename__ = "shingle_indexes"
    __table_args__ = (
        CheckConstraint("shingle_size >= 1", name="shingle_size_positive"),
        # 8-byte hashes, 4-byte positions, one of each per shingle.
        CheckConstraint(
            "octet_length(hashes) = 2 * octet_length(positions)", name="hashes_match_positions"
        ),
    )

    book_id: Mapped[str] = mapped_column(
        Text, ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    # What the index was built with. If either differs from the code's, the index is stale.
    shingle_size: Mapped[int] = mapped_column(Integer)
    normalization_version: Mapped[int] = mapped_column(Integer)
    hashes: Mapped[bytes] = mapped_column(LargeBinary)  # little-endian uint64, ascending
    positions: Mapped[bytes] = mapped_column(LargeBinary)  # little-endian uint32, same order
