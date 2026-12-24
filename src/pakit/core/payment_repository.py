from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Any, cast

from sqlalchemy import CursorResult, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pakit.core.models import AssessmentResultRecord, PaymentOrderRecord
from pakit.services.payment_service import (
    PERSONAL_REPORT_NAME,
    PERSONAL_REPORT_PRICE_KRW,
    PERSONAL_REPORT_PRODUCT_CODE,
    REPORT_CLAIM_TIMEOUT_SECONDS,
    ROMANTIC_REPORT_PRICE_KRW,
    ROMANTIC_REPORT_PRODUCT_CODE,
    PaymentApprovalResult,
    PaymentOrder,
    PaymentOrderStateError,
    PaymentRepository,
    PaymentStatus,
    PersonalReportPurchase,
    ResultAccess,
    RomanticReportPurchase,
    item_name_for,
)


class SqlAlchemyPaymentRepository(PaymentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_approved_for_user(self, user_id: int) -> list[PaymentOrder]:
        records = (
            await self._session.scalars(
                select(PaymentOrderRecord)
                .where(
                    PaymentOrderRecord.user_id == user_id,
                    PaymentOrderRecord.status == "APPROVED",
                )
                .order_by(
                    PaymentOrderRecord.approved_at.desc(),
                    PaymentOrderRecord.id.desc(),
                )
            )
        ).all()
        return [_stored(record) for record in records]

    async def get_result_access(
        self, user_id: int, mine_result_code: str, partner_result_code: str
    ) -> ResultAccess:
        records = (
            await self._session.scalars(
                select(AssessmentResultRecord).where(
                    AssessmentResultRecord.result_code.in_((mine_result_code, partner_result_code))
                )
            )
        ).all()
        by_code = {record.result_code: record for record in records}
        mine = by_code.get(mine_result_code)
        return ResultAccess(
            mine_exists=mine is not None,
            mine_owned_by_user=mine is not None and mine.user_id == user_id,
            partner_exists=partner_result_code in by_code,
        )

    async def find_approved_romantic_report_order(
        self, user_id: int, mine_result_code: str, partner_result_code: str
    ) -> PaymentOrder | None:
        records = (
            await self._session.scalars(
                select(PaymentOrderRecord)
                .where(
                    PaymentOrderRecord.user_id == user_id,
                    PaymentOrderRecord.product_code == ROMANTIC_REPORT_PRODUCT_CODE,
                    PaymentOrderRecord.status == "APPROVED",
                )
                .order_by(
                    PaymentOrderRecord.approved_at.desc(),
                    PaymentOrderRecord.created_at.desc(),
                )
            )
        ).all()
        matching = [
            record
            for record in records
            if str(record.product_payload.get("mine_result_code")) == mine_result_code
            and str(record.product_payload.get("partner_result_code")) == partner_result_code
        ]
        fulfilled = next(
            (record for record in matching if record.fulfillment_reference is not None),
            None,
        )
        selected = fulfilled or (matching[0] if matching else None)
        return _stored(selected) if selected is not None else None

    async def approved_personal(self, user_id: int, code: str) -> PaymentOrder | None:
        record = await self._session.scalar(
            select(PaymentOrderRecord).where(
                PaymentOrderRecord.user_id == user_id,
                PaymentOrderRecord.product_code == PERSONAL_REPORT_PRODUCT_CODE,
                PaymentOrderRecord.status == "APPROVED",
                PaymentOrderRecord.product_payload["mine_result_code"].as_string() == code,
            )
        )
        return _stored(record) if record else None

    async def lock_personal_purchase(self, order: PaymentOrder) -> PaymentOrder:
        # 서로 다른 결제창에서 돌아와도 같은 결과에 대해 승인 요청은 한 번만 보낸다.
        code = order.purchase.mine_result_code
        result = await self._session.scalar(
            select(AssessmentResultRecord)
            .where(
                AssessmentResultRecord.result_code == code,
                AssessmentResultRecord.user_id == order.user_id,
            )
            .with_for_update()
        )
        if result is None or order.amount != PERSONAL_REPORT_PRICE_KRW:
            raise PaymentOrderStateError
        existing = await self.approved_personal(order.user_id, code)
        if existing:
            return existing
        current = await self._session.scalar(
            select(PaymentOrderRecord)
            .where(
                PaymentOrderRecord.order_id == order.order_id,
                PaymentOrderRecord.user_id == order.user_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if current is None:
            raise PaymentOrderStateError
        return _stored(current)

    async def _create_personal_order(
        self, user_id: int, purchase: PersonalReportPurchase
    ) -> PaymentOrder:
        record = PaymentOrderRecord(
            order_id=token_urlsafe(18),
            user_id=user_id,
            product_code=PERSONAL_REPORT_PRODUCT_CODE,
            product_name=PERSONAL_REPORT_NAME,
            product_payload={
                "mine_result_code": purchase.mine_result_code,
                "mine_gender": purchase.mine_gender,
            },
            amount=PERSONAL_REPORT_PRICE_KRW,
            currency="KRW",
            status="CREATED",
        )
        self._session.add(record)
        await self._session.commit()
        await self._session.refresh(record)
        return _stored(record)

    async def create_order(
        self, user_id: int, purchase: RomanticReportPurchase | PersonalReportPurchase
    ) -> PaymentOrder:
        if isinstance(purchase, PersonalReportPurchase):
            return await self._create_personal_order(user_id, purchase)
        record = PaymentOrderRecord(
            order_id=token_urlsafe(18),
            user_id=user_id,
            product_code=ROMANTIC_REPORT_PRODUCT_CODE,
            product_name=item_name_for(purchase.relationship_kind),
            product_payload={
                "mine_result_code": purchase.mine_result_code,
                "partner_result_code": purchase.partner_result_code,
                "mine_gender": purchase.mine_gender,
                "partner_gender": purchase.partner_gender,
                "relationship_kind": purchase.relationship_kind,
                "concern": purchase.concern,
            },
            amount=ROMANTIC_REPORT_PRICE_KRW,
            currency="KRW",
            status="CREATED",
        )
        self._session.add(record)
        await self._session.commit()
        await self._session.refresh(record)
        return _stored(record)

    async def set_ready(self, order_id: str, tid: str) -> PaymentOrder:
        record = await self._get(order_id)
        if record is None or record.status != "CREATED":
            raise RuntimeError("결제 준비 상태를 저장할 수 없습니다.")
        record.kakaopay_tid = tid
        record.status = "READY"
        await self._session.commit()
        await self._session.refresh(record)
        return _stored(record)

    async def set_failed(self, order_id: str, user_id: int) -> PaymentOrder | None:
        return await self._set_terminal_status(order_id, user_id, "FAILED")

    async def set_canceled(self, order_id: str, user_id: int) -> PaymentOrder | None:
        return await self._set_terminal_status(order_id, user_id, "CANCELED")

    async def get_for_user(self, order_id: str, user_id: int) -> PaymentOrder | None:
        record = await self._session.scalar(
            select(PaymentOrderRecord).where(
                PaymentOrderRecord.order_id == order_id,
                PaymentOrderRecord.user_id == user_id,
            )
        )
        return _stored(record) if record is not None else None

    async def set_approved(
        self,
        order_id: str,
        user_id: int,
        approval: PaymentApprovalResult,
    ) -> PaymentOrder | None:
        record = await self._session.scalar(
            select(PaymentOrderRecord)
            .where(
                PaymentOrderRecord.order_id == order_id,
                PaymentOrderRecord.user_id == user_id,
            )
            .with_for_update()
        )
        if record is None:
            return None
        if record.status == "APPROVED":
            return _stored(record)
        if record.status != "READY":
            return None
        record.status = "APPROVED"
        record.kakaopay_aid = approval.aid
        record.payment_method_type = approval.payment_method_type
        record.approved_at = approval.approved_at
        await self._session.commit()
        await self._session.refresh(record)
        return _stored(record)

    async def claim_report_slot(self, order_id: str, user_id: int) -> datetime | None:
        """설명서 생성을 시작할 권리를 잡고 선점 시각을 돌려준다. 실패하면 None이다.

        끊긴 생성(서버 재시작·배포 등)이 주문을 영구히 막지 않도록,
        선점한 지 REPORT_CLAIM_TIMEOUT_SECONDS가 지난 자리는 다시 잡을 수 있다.
        """
        now = datetime.now(UTC)
        stale_before = now - timedelta(seconds=REPORT_CLAIM_TIMEOUT_SECONDS)
        result = cast(
            "CursorResult[Any]",
            await self._session.execute(
                update(PaymentOrderRecord)
                .where(
                    PaymentOrderRecord.order_id == order_id,
                    PaymentOrderRecord.user_id == user_id,
                    PaymentOrderRecord.status == "APPROVED",
                    PaymentOrderRecord.fulfillment_reference.is_(None),
                    or_(
                        PaymentOrderRecord.report_claimed_at.is_(None),
                        PaymentOrderRecord.report_claimed_at < stale_before,
                    ),
                )
                .values(report_claimed_at=now)
            ),
        )
        await self._session.commit()
        return now if result.rowcount == 1 else None

    async def release_report_slot(self, order_id: str, user_id: int, claimed_at: datetime) -> None:
        """생성에 실패했을 때 선점을 푼다.

        `claimed_at`으로 범위를 좁혀, 선점이 이미 만료되어 다른 요청이 가져간 뒤라면
        그쪽 생성을 건드리지 않는다.
        """
        await self._session.execute(
            update(PaymentOrderRecord)
            .where(
                PaymentOrderRecord.order_id == order_id,
                PaymentOrderRecord.user_id == user_id,
                PaymentOrderRecord.fulfillment_reference.is_(None),
                PaymentOrderRecord.report_claimed_at == claimed_at,
            )
            .values(report_claimed_at=None)
        )
        await self._session.commit()

    async def attach_report(
        self, order_id: str, user_id: int, report_code: str
    ) -> PaymentOrder | None:
        record = await self._session.scalar(
            select(PaymentOrderRecord)
            .where(
                PaymentOrderRecord.order_id == order_id,
                PaymentOrderRecord.user_id == user_id,
                PaymentOrderRecord.status == "APPROVED",
            )
            .with_for_update()
        )
        if record is None:
            return None
        record.fulfillment_reference = report_code
        record.report_claimed_at = None
        await self._session.commit()
        await self._session.refresh(record)
        return _stored(record)

    async def _get(self, order_id: str) -> PaymentOrderRecord | None:
        record: PaymentOrderRecord | None = await self._session.scalar(
            select(PaymentOrderRecord).where(PaymentOrderRecord.order_id == order_id)
        )
        return record

    async def _set_terminal_status(
        self, order_id: str, user_id: int, status: str
    ) -> PaymentOrder | None:
        record = await self._session.scalar(
            select(PaymentOrderRecord)
            .where(
                PaymentOrderRecord.order_id == order_id,
                PaymentOrderRecord.user_id == user_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if record is None:
            return None
        if record.status != "APPROVED":
            record.status = status
            await self._session.commit()
            await self._session.refresh(record)
        return _stored(record)


def _optional_text(value: object) -> str | None:
    """나중에 생긴 칸이라, 옛 주문의 페이로드에는 아예 없다."""
    return value if isinstance(value, str) and value else None


def _stored(record: PaymentOrderRecord) -> PaymentOrder:
    payload = record.product_payload
    return PaymentOrder(
        order_id=record.order_id,
        user_id=record.user_id,
        product_code=record.product_code,
        product_name=record.product_name,
        purchase=PersonalReportPurchase(
            str(payload["mine_result_code"]), _optional_text(payload.get("mine_gender"))
        )
        if record.product_code == PERSONAL_REPORT_PRODUCT_CODE
        else RomanticReportPurchase(
            mine_result_code=str(payload["mine_result_code"]),
            partner_result_code=str(payload["partner_result_code"]),
            mine_gender=str(payload["mine_gender"]),
            partner_gender=str(payload["partner_gender"]),
            relationship_kind=_optional_text(payload.get("relationship_kind")),
            concern=_optional_text(payload.get("concern")),
        ),
        amount=record.amount,
        status=cast(PaymentStatus, record.status),
        tid=record.kakaopay_tid,
        aid=record.kakaopay_aid,
        fulfillment_reference=record.fulfillment_reference,
        created_at=record.created_at,
        approved_at=record.approved_at,
    )
