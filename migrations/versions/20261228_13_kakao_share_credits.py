"""Count distinct KakaoTalk rooms per result."""

import sqlalchemy as sa
from alembic import op

revision = "20261228_13"
down_revision = "20261224_12"


def upgrade() -> None:
    op.create_table(
        "kakao_share_credits",
        sa.Column(
            "result_code",
            sa.String(8),
            sa.ForeignKey("assessment_results.result_code", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("room_digest", sa.String(64), primary_key=True),
        sa.Column("share_id", sa.String(36), nullable=False),
        sa.Column("event_digest", sa.String(64), nullable=False, unique=True),
        sa.UniqueConstraint("result_code", "share_id"),
    )


def downgrade() -> None:
    op.drop_table("kakao_share_credits")
