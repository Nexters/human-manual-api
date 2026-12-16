"""keep a report's edition and the buyer's concern out of each other's cache

Revision ID: 20261217_10
Revises: 20261213_09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261217_10"
down_revision: str | None = "20261213_09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "uq_romantic_report_generation_input"
TABLE = "romantic_relationship_reports"
SHARED = (
    "mine_result_code",
    "partner_result_code",
    "mine_gender",
    "partner_gender",
)
TAIL = ("prompt_version", "profile_version", "model")


def upgrade() -> None:
    # 관계 유형을 묻기 전에 만들어진 설명서는 모두 연인본이다.
    op.add_column(
        TABLE,
        sa.Column(
            "relationship_kind",
            sa.String(length=16),
            nullable=False,
            server_default="romantic",
        ),
    )
    # 고민은 묻기 전이었으므로 옛 설명서의 지문은 빈 문자열이다.
    op.add_column(
        TABLE,
        sa.Column("concern_digest", sa.String(length=32), nullable=False, server_default=""),
    )
    op.drop_constraint(CONSTRAINT, TABLE, type_="unique")
    op.create_unique_constraint(
        CONSTRAINT, TABLE, [*SHARED, "relationship_kind", "concern_digest", *TAIL]
    )


def downgrade() -> None:
    # 같은 두 사람의 연인본과 친구본, 또는 고민만 다른 두 글이 함께 있으면
    # 좁아진 제약을 다시 걸 수 없다. 되돌리기 전에 한쪽을 지워야 한다.
    op.drop_constraint(CONSTRAINT, TABLE, type_="unique")
    op.create_unique_constraint(CONSTRAINT, TABLE, [*SHARED, *TAIL])
    op.drop_column(TABLE, "concern_digest")
    op.drop_column(TABLE, "relationship_kind")
