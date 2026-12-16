import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from pakit.core.models import (
    AssessmentResultRecord,
    Base,
    PaymentOrderRecord,
    UserRecord,
)
from pakit.core.payment_repository import SqlAlchemyPaymentRepository
from pakit.services.payment_service import (
    REPORT_CLAIM_TIMEOUT_SECONDS,
    PaymentApprovalResult,
    RomanticReportPurchase,
)


def test_persists_payment_order_and_enforces_result_ownership() -> None:
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            user = UserRecord(kakao_user_id="kakao-123")
            other = UserRecord(kakao_user_id="kakao-456")
            session.add_all((user, other))
            await session.flush()
            session.add_all(
                (
                    _result("MINE0001", user.id),
                    _result("FRIEND01", other.id),
                )
            )
            await session.commit()

            repository = SqlAlchemyPaymentRepository(session)
            access = await repository.get_result_access(user.id, "MINE0001", "FRIEND01")
            denied = await repository.get_result_access(other.id, "MINE0001", "FRIEND01")
            order = await repository.create_order(
                user.id,
                RomanticReportPurchase("MINE0001", "FRIEND01", "여자", "남자"),
            )
            ready = await repository.set_ready(order.order_id, "T1234567890123456789")
            approved = await repository.set_approved(
                order.order_id,
                user.id,
                PaymentApprovalResult(
                    aid="A1234567890123456789",
                    tid="T1234567890123456789",
                    partner_order_id=order.order_id,
                    partner_user_id=f"pakit-{user.id}",
                    amount=990,
                    payment_method_type="MONEY",
                    approved_at=datetime(2026, 10, 7, tzinfo=UTC),
                ),
            )
            pending_order = await repository.create_order(
                user.id,
                RomanticReportPurchase("MINE0001", "FRIEND01", "여자", "남자"),
            )
            exact_order = await repository.find_approved_romantic_report_order(
                user.id, "MINE0001", "FRIEND01"
            )
            reverse_order = await repository.find_approved_romantic_report_order(
                user.id, "FRIEND01", "MINE0001"
            )
            approved_orders = await repository.list_approved_for_user(user.id)
            other_user_orders = await repository.list_approved_for_user(other.id)

        await engine.dispose()
        assert access.mine_owned_by_user is True
        assert denied.mine_owned_by_user is False
        assert ready.status == "READY"
        assert approved is not None
        assert approved.status == "APPROVED"
        assert approved.amount == 990
        assert pending_order.status == "CREATED"
        assert exact_order is not None
        assert exact_order.order_id == order.order_id
        assert reverse_order is None
        assert [item.order_id for item in approved_orders] == [order.order_id]
        assert other_user_orders == []

    asyncio.run(run())


def test_reclaims_report_slot_only_after_an_interrupted_generation_goes_stale() -> None:
    """배포나 재시작으로 끊긴 생성이 주문을 영구히 막지 않아야 한다."""

    async def run() -> tuple[datetime | None, datetime | None, datetime | None, datetime | None]:
        engine = create_async_engine("sqlite+aiosqlite://")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            user = UserRecord(kakao_user_id="kakao-123")
            session.add(user)
            await session.flush()
            session.add(_result("MINE0001", user.id))
            other = UserRecord(kakao_user_id="kakao-456")
            session.add(other)
            await session.flush()
            session.add(_result("FRIEND01", other.id))
            await session.commit()

            repository = SqlAlchemyPaymentRepository(session)
            order = await repository.create_order(
                user.id,
                RomanticReportPurchase("MINE0001", "FRIEND01", "여자", "남자"),
            )
            await repository.set_ready(order.order_id, "T1234567890123456789")
            await repository.set_approved(
                order.order_id,
                user.id,
                PaymentApprovalResult(
                    aid="A1234567890123456789",
                    tid="T1234567890123456789",
                    partner_order_id=order.order_id,
                    partner_user_id=f"pakit-{user.id}",
                    amount=990,
                    payment_method_type="MONEY",
                    approved_at=datetime(2026, 10, 7, tzinfo=UTC),
                ),
            )

            first = await repository.claim_report_slot(order.order_id, user.id)
            while_running = await repository.claim_report_slot(order.order_id, user.id)

            # 생성 중이던 프로세스가 사라진 상황: 선점 시각만 과거로 돌린다.
            record = await session.get(PaymentOrderRecord, 1)
            assert record is not None
            record.report_claimed_at = datetime.now(UTC) - timedelta(
                seconds=REPORT_CLAIM_TIMEOUT_SECONDS + 60
            )
            await session.commit()
            after_stale = await repository.claim_report_slot(order.order_id, user.id)

            # 설명서가 연결되면 다시는 선점할 수 없다.
            await repository.attach_report(order.order_id, user.id, "REPORT000001")
            after_done = await repository.claim_report_slot(order.order_id, user.id)

        await engine.dispose()
        return first, while_running, after_stale, after_done

    first, while_running, after_stale, after_done = asyncio.run(run())

    assert first is not None
    assert while_running is None
    assert after_stale is not None
    assert after_done is None


def _result(result_code: str, user_id: int) -> AssessmentResultRecord:
    return AssessmentResultRecord(
        result_code=result_code,
        assessment_version="v1",
        content_version="v1",
        result_snapshot={},
        response_snapshot={},
        user_id=user_id,
    )


def test_keeps_the_relationship_and_concern_chosen_before_paying() -> None:
    """관계와 고민은 결제 직전에 받는다. 옛 주문에는 아예 없으므로 둘 다 비어 있을 수 있다."""

    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            user = UserRecord(kakao_user_id="kakao-123")
            other = UserRecord(kakao_user_id="kakao-456")
            session.add_all((user, other))
            await session.flush()
            session.add_all((_result("MINE0001", user.id), _result("FRIEND01", other.id)))
            await session.commit()

            repository = SqlAlchemyPaymentRepository(session)
            told = await repository.create_order(
                user.id,
                RomanticReportPurchase(
                    "MINE0001",
                    "FRIEND01",
                    "여자",
                    "남자",
                    relationship_kind="friend",
                    concern="서운한 걸 말 못 하고 넘어가요",
                ),
            )
            silent = await repository.create_order(
                user.id,
                RomanticReportPurchase("MINE0001", "FRIEND01", "여자", "남자"),
            )

            assert told.purchase.relationship_kind == "friend"
            assert told.purchase.concern == "서운한 걸 말 못 하고 넘어가요"
            assert silent.purchase.relationship_kind is None
            assert silent.purchase.concern is None
            # 어드민과 결제 내역이 읽는 이름. 결제창 이름만 바꾸면 여기가 연인으로 남는다.
            assert told.product_name == "Pakit 친구 관계 설명서"
            assert silent.product_name == "Pakit 연인 관계 설명서"
        await engine.dispose()

    asyncio.run(run())
