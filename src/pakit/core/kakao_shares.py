from hashlib import sha256

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pakit.core.models import AssessmentResultRecord, KakaoShareCredit


async def credit_count(db: AsyncSession, code: str) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(KakaoShareCredit)
            .where(KakaoShareCredit.result_code == code)
        )
        or 0
    )


async def credit_share(
    db: AsyncSession, code: str, room: str, share: str, event: str, limit: int
) -> None:
    # Serialize even the first two callbacks when no credit row exists yet.
    async with db.begin():
        result = await db.scalar(
            select(AssessmentResultRecord.id)
            .where(
                AssessmentResultRecord.result_code == code,
                AssessmentResultRecord.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if result is None or await credit_count(db, code) >= limit:
            return
        await db.execute(
            insert(KakaoShareCredit)
            .values(
                result_code=code,
                room_digest=sha256(f"{code}:{room}".encode()).hexdigest(),
                share_id=share,
                event_digest=sha256(event.encode()).hexdigest(),
            )
            .on_conflict_do_nothing()
        )
