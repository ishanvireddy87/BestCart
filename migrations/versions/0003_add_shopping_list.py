"""Add the saved shopping list.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "list_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.String(120), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("size_label", sa.String(40), nullable=False),
        sa.Column("platform", sa.String(50), nullable=False),
        sa.Column("listing_id", sa.String(160), nullable=False),
        sa.Column("price_paise", sa.BigInteger(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "product_id", name="uq_list_user_product"),
    )
    op.create_index("ix_list_items_user_id", "list_items", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_list_items_user_id", table_name="list_items")
    op.drop_table("list_items")
