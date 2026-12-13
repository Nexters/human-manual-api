"""correct payment approval times that were stored nine hours late

카카오페이는 승인 시각을 한국 시간으로, 시간대 표기 없이 보낸다. 그 값을 그대로
읽어 UTC로 저장해 온 탓에 모든 승인 시각이 아홉 시간 뒤로 기록됐다. 저녁에 들어온
결제가 다음 날로 넘어가, 어드민 대시보드의 결제 완료가 하루씩 밀려 보였다.

생성과 승인 사이가 한 시간을 넘는 줄만 고친다. 결제는 몇 분 안에 끝나므로 그보다
벌어진 줄은 이 버그로 밀린 것이고, 고친 코드가 먼저 올라간 뒤 이 마이그레이션이
돌아도 새 줄을 건드리지 않는다.

Revision ID: 20261213_09
Revises: 20261117_08
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261213_09"
down_revision: str | None = "20261117_08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SHIFT = "interval '9 hours'"
_SKEWED = "approved_at IS NOT NULL AND approved_at - created_at > interval '1 hour'"


def upgrade() -> None:
    op.execute(f"UPDATE payment_orders SET approved_at = approved_at - {_SHIFT} WHERE {_SKEWED}")


def downgrade() -> None:
    # 버그가 있던 코드로 되돌릴 때를 위해, 제자리에 있는 승인 시각을 다시 아홉 시간 뒤로 민다.
    op.execute(
        "UPDATE payment_orders SET approved_at = approved_at + "
        f"{_SHIFT} WHERE approved_at IS NOT NULL AND approved_at >= created_at "
        "AND approved_at - created_at <= interval '1 hour'"
    )
