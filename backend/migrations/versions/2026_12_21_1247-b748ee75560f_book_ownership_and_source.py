"""book ownership and source

Revision ID: b748ee75560f
Revises: a58279c678eb
Create Date: 2026-12-21 12:47:59.617692
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b748ee75560f"
down_revision: str | Sequence[str] | None = "a58279c678eb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Every book so far was added to the shelf with `bookapp ingest add`, so it's public. The
    # default is only for those rows: from here on, whoever adds a book says which it is.
    op.add_column(
        "books",
        sa.Column(
            "ownership",
            sa.Enum(
                "public",
                "private",
                name="ownership",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            server_default="public",
            nullable=False,
        ),
    )
    op.alter_column("books", "ownership", server_default=None)
    op.add_column("books", sa.Column("owner_id", sa.Text(), nullable=True))
    op.add_column("books", sa.Column("source_site", sa.Text(), nullable=True))
    op.add_column("books", sa.Column("source_url", sa.Text(), nullable=True))
    op.drop_constraint(op.f("uq_books_isbn"), "books", type_="unique")
    op.drop_constraint(op.f("uq_books_source_sha256"), "books", type_="unique")
    op.create_index(op.f("ix_books_owner_id"), "books", ["owner_id"], unique=False)
    op.create_index(
        "uq_books_owner_source_sha256",
        "books",
        ["owner_id", "source_sha256"],
        unique=True,
        postgresql_where=sa.text("ownership = 'private'"),
    )
    op.create_index(
        "uq_books_public_isbn",
        "books",
        ["isbn"],
        unique=True,
        postgresql_where=sa.text("ownership = 'public'"),
    )
    op.create_index(
        "uq_books_public_source_sha256",
        "books",
        ["source_sha256"],
        unique=True,
        postgresql_where=sa.text("ownership = 'public'"),
    )
    op.create_foreign_key(
        op.f("fk_books_owner_id_users"), "books", "users", ["owner_id"], ["id"], ondelete="RESTRICT"
    )
    # Autogenerate doesn't see check constraints.
    op.create_check_constraint(
        op.f("ck_books_private_has_owner"),
        "books",
        "(ownership = 'private') = (owner_id IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_books_source_is_public_only"),
        "books",
        "ownership = 'public' OR (source_site IS NULL AND source_url IS NULL)",
    )


def downgrade() -> None:
    # Without ownership every book is on the shelf, so readers' own books can't stay. Their
    # rows go here; their files (EPUBs and images) are left in storage.
    op.execute("DELETE FROM books WHERE ownership = 'private'")
    op.drop_constraint(op.f("ck_books_source_is_public_only"), "books", type_="check")
    op.drop_constraint(op.f("ck_books_private_has_owner"), "books", type_="check")
    op.drop_constraint(op.f("fk_books_owner_id_users"), "books", type_="foreignkey")
    op.drop_index(
        "uq_books_public_source_sha256",
        table_name="books",
        postgresql_where=sa.text("ownership = 'public'"),
    )
    op.drop_index(
        "uq_books_public_isbn", table_name="books", postgresql_where=sa.text("ownership = 'public'")
    )
    op.drop_index(
        "uq_books_owner_source_sha256",
        table_name="books",
        postgresql_where=sa.text("ownership = 'private'"),
    )
    op.drop_index(op.f("ix_books_owner_id"), table_name="books")
    op.create_unique_constraint(
        op.f("uq_books_source_sha256"),
        "books",
        ["source_sha256"],
        postgresql_nulls_not_distinct=False,
    )
    op.create_unique_constraint(
        op.f("uq_books_isbn"), "books", ["isbn"], postgresql_nulls_not_distinct=False
    )
    op.drop_column("books", "source_url")
    op.drop_column("books", "source_site")
    op.drop_column("books", "owner_id")
    op.drop_column("books", "ownership")
