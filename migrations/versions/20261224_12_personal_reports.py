"""Owner-only personal report snapshots."""

import sqlalchemy as sa
from alembic import op

revision = "20261224_12"
down_revision = "20261223_11"


def upgrade() -> None:
    op.create_table(
        "personal_reports",
        sa.Column(
            "order_id",
            sa.String(32),
            sa.ForeignKey("payment_orders.order_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("nickname", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("prompt_version", sa.String(64), nullable=False),
        sa.Column("profile_version", sa.String(64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("personal_reports")
