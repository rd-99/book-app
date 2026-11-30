"""catalog tables

Book, Chapter, Paragraph and PageMap (PRODUCT.md §7 "Data model"), written by
``bookapp ingest add``. Child rows are keyed by (book_id, parser id) and go with their book.

Revision ID: 1e98d93b6807
Revises: 033fdbb9e2d4
Create Date: 2026-11-30 17:32:55.344309
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "1e98d93b6807"
down_revision: str | Sequence[str] | None = "033fdbb9e2d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "books",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("authors", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False),
        sa.Column("isbn", sa.Text(), nullable=True),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("page_source", sa.Text(), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "processing",
                "ready",
                "failed",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("source_sha256", sa.Text(), nullable=False),
        sa.Column("epub_key", sa.Text(), nullable=False),
        sa.Column("normalization_version", sa.Integer(), nullable=False),
        sa.Column("parse_report", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("left(epub_key, 1) <> '/'", name=op.f("ck_books_epub_key_is_relative")),
        sa.CheckConstraint("word_count >= 0", name=op.f("ck_books_word_count_not_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_books")),
        sa.UniqueConstraint("isbn", name=op.f("uq_books_isbn")),
        sa.UniqueConstraint("source_sha256", name=op.f("uq_books_source_sha256")),
    )
    op.create_table(
        "chapters",
        sa.Column("book_id", sa.Text(), nullable=False),
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("first_seq", sa.Integer(), nullable=False),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.CheckConstraint('"order" >= 1', name=op.f("ck_chapters_order_positive")),
        sa.CheckConstraint(
            "first_seq >= 1 AND first_seq <= last_seq", name=op.f("ck_chapters_seq_range")
        ),
        sa.ForeignKeyConstraint(
            ["book_id"], ["books.id"], name=op.f("fk_chapters_book_id_books"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("book_id", "id", name=op.f("pk_chapters")),
        sa.UniqueConstraint("book_id", "order", name=op.f("uq_chapters_book_id_order")),
    )
    op.create_table(
        "page_map",
        sa.Column("book_id", sa.Text(), nullable=False),
        sa.Column("page", sa.Text(), nullable=False),
        sa.Column("first_seq", sa.Integer(), nullable=False),
        sa.CheckConstraint("first_seq >= 1", name=op.f("ck_page_map_first_seq_positive")),
        sa.ForeignKeyConstraint(
            ["book_id"], ["books.id"], name=op.f("fk_page_map_book_id_books"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("book_id", "page", name=op.f("pk_page_map")),
    )
    op.create_table(
        "paragraphs",
        sa.Column("book_id", sa.Text(), nullable=False),
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("chapter_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("norm", sa.Text(), nullable=False),
        sa.Column("scene_break_before", sa.Boolean(), nullable=False),
        sa.CheckConstraint("seq >= 1", name=op.f("ck_paragraphs_seq_positive")),
        sa.ForeignKeyConstraint(
            ["book_id", "chapter_id"],
            ["chapters.book_id", "chapters.id"],
            name=op.f("fk_paragraphs_book_id_chapters"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("book_id", "id", name=op.f("pk_paragraphs")),
        sa.UniqueConstraint("book_id", "seq", name=op.f("uq_paragraphs_book_id_seq")),
    )
    op.create_index(
        op.f("ix_paragraphs_book_id_chapter_id"),
        "paragraphs",
        ["book_id", "chapter_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_paragraphs_book_id_chapter_id"), table_name="paragraphs")
    op.drop_table("paragraphs")
    op.drop_table("page_map")
    op.drop_table("chapters")
    op.drop_table("books")
