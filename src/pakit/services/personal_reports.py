import asyncio
import logging
from datetime import datetime
from secrets import token_urlsafe

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pakit.api.schemas.assessment_submissions import AssessmentSubmissionInput
from pakit.core.models import AssessmentResultRecord, PaymentOrderRecord, PersonalReportRecord
from pakit.core.openai_personal_report import PERSONAL_MODEL, generate_personal_report
from pakit.core.payment_repository import SqlAlchemyPaymentRepository
from pakit.domain.assessment_submission import AssessmentSubmission
from pakit.services.payment_service import (
    PERSONAL_REPORT_PRODUCT_CODE,
    PaymentMineResultNotFoundError,
    PaymentMineResultRetestRequiredError,
    PaymentResultNotOwnedError,
)
from pakit.services.personal_profile_builder import (
    PROFILE_VERSION,
    PROMPT_VERSION,
    build_personal_prompt,
)


async def personal_source(
    session: AsyncSession, user_id: int, code: str, *, paid: bool = False
) -> AssessmentSubmission:
    result = await session.scalar(
        select(AssessmentResultRecord).where(AssessmentResultRecord.result_code == code)
    )
    if result is None or (not paid and result.deleted_at is not None):
        raise PaymentMineResultNotFoundError
    if result.user_id != user_id:
        raise PaymentResultNotOwnedError
    try:
        submission = AssessmentSubmissionInput.model_validate(
            {
                **(result.response_snapshot or {}),
                "participant": result.result_snapshot.get("participant"),
            }
        ).to_domain()
        build_personal_prompt(submission)
        return submission
    except (ValueError, KeyError, TypeError) as exc:
        raise PaymentMineResultRetestRequiredError from exc


async def fulfill_personal_order(
    sessions: async_sessionmaker[AsyncSession],
    order_id: str,
    user_id: int,
    claimed_at: datetime,
    submission: AssessmentSubmission,
    api_key: str,
) -> None:
    # 모델을 기다리는 동안 DB 연결을 점유하지 않는다.
    async with sessions() as session:
        try:
            content = await asyncio.to_thread(generate_personal_report, submission, api_key)
            saved = await session.scalar(
                update(PaymentOrderRecord)
                .where(
                    PaymentOrderRecord.order_id == order_id,
                    PaymentOrderRecord.user_id == user_id,
                    PaymentOrderRecord.product_code == PERSONAL_REPORT_PRODUCT_CODE,
                    PaymentOrderRecord.status == "APPROVED",
                    PaymentOrderRecord.report_claimed_at == claimed_at,
                    PaymentOrderRecord.fulfillment_reference.is_(None),
                )
                .values(fulfillment_reference=token_urlsafe(12), report_claimed_at=None)
                .returning(PaymentOrderRecord.order_id)
            )
            if saved:
                session.add(
                    PersonalReportRecord(
                        order_id=order_id,
                        nickname=submission.nickname,
                        content=content,
                        model=PERSONAL_MODEL,
                        prompt_version=PROMPT_VERSION,
                        profile_version=PROFILE_VERSION,
                    )
                )
                await session.commit()
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "Personal report generation failed (%s)", type(exc).__name__
            )
            await session.rollback()
            await SqlAlchemyPaymentRepository(session).release_report_slot(
                order_id, user_id, claimed_at
            )
