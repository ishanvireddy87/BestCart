"""Create the comparison history tables.

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "comparisons",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_text", sa.String(500), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("explanation_source", sa.String(20), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
    )
    op.create_table(
        "comparison_platforms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "comparison_id",
            sa.Integer(),
            sa.ForeignKey("comparisons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(50), nullable=False),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column("complete", sa.Boolean(), nullable=False),
        sa.Column("total_paise", sa.BigInteger(), nullable=True),
        sa.Column("items_subtotal_paise", sa.BigInteger(), nullable=True),
        sa.Column("fees_total_paise", sa.BigInteger(), nullable=True),
        sa.Column("discounts_total_paise", sa.BigInteger(), nullable=True),
        sa.Column("missing", sa.JSON(), nullable=False),
        sa.Column("problem", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_comparison_platforms_comparison_id", "comparison_platforms", ["comparison_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_comparison_platforms_comparison_id", table_name="comparison_platforms")
    op.drop_table("comparison_platforms")
    op.drop_table("comparisons")
