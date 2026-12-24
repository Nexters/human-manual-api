"""Revocable excerpts of paid relationship reports."""

import sqlalchemy as sa
from alembic import op

revision = "20261223_11"
down_revision = "20261217_10"


def upgrade() -> None:
    op.create_table(
        "report_shares",
        sa.Column(
            "order_id",
            sa.String(32),
            sa.ForeignKey("payment_orders.order_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("token", sa.String(43), nullable=False, unique=True),
        sa.Column(
            "report_code",
            sa.String(12),
            sa.ForeignKey("romantic_relationship_reports.report_code", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sections", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("report_shares")
