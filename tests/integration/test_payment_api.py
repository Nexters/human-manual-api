from datetime import UTC, datetime
from typing import cast
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pakit.api.auth_dependencies import require_current_user
from pakit.api.dependencies import (
    get_payment_gateway,
    get_payment_repository,
    get_romantic_report_generator,
    get_romantic_report_repository,
)
from pakit.core.config import Settings, get_settings
from pakit.main import create_app
from pakit.services.payment_service import (
    PaymentApprovalResult,
    PaymentOrder,
    PaymentReadyRequest,
    PaymentReadyResult,
    PaymentStatus,
    ResultAccess,
    RomanticReportPurchase,
    item_name_for,
)
from pakit.services.romantic_report_generator import GeneratedRelationshipReport
from pakit.services.romantic_report_repository import (
    RelationshipProfileSource,
    RelationshipProfileSourceUnavailableError,
    RomanticReportRepository,
    RomanticReportToSave,
    StoredRomanticReport,
)
from pakit.services.user_repository import StoredUser

NOW = datetime(2026, 10, 7, tzinfo=UTC)
USER = StoredUser(id=42, created_at=NOW, last_logged_in_at=NOW)
PURCHASE = {
    "mine_result_code": "MINE0001",
    "partner_result_code": "FRIEND01",
    "mine_gender": "여자",
    "partner_gender": "남자",
}
ORDER_ID = "order_123456789012345"


class MemoryPaymentRepository:
    def __init__(
        self,
        *,
        mine_exists: bool = True,
        owns_result: bool = True,
        partner_exists: bool = True,
    ) -> None:
        self.claim_count = 0
        self.claimed_at: datetime | None = None
        self.mine_exists = mine_exists
        self.owns_result = owns_result
        self.partner_exists = partner_exists
        self.order: PaymentOrder | None = None

    async def list_approved_for_user(self, user_id: int) -> list[PaymentOrder]:
        if self.order is None or self.order.user_id != user_id or self.order.status != "APPROVED":
            return []
        return [self.order]

    async def get_result_access(
        self, user_id: int, mine_result_code: str, partner_result_code: str
    ) -> ResultAccess:
        return ResultAccess(
            self.mine_exists,
            self.mine_exists and self.owns_result and user_id == 42,
            self.partner_exists,
        )

    async def find_approved_romantic_report_order(
        self, user_id: int, mine_result_code: str, partner_result_code: str
    ) -> PaymentOrder | None:
        if (
            self.order is None
            or self.order.user_id != user_id
            or self.order.status != "APPROVED"
            or self.order.purchase.mine_result_code != mine_result_code
            or self.order.purchase.partner_result_code != partner_result_code
        ):
            return None
        return self.order

    async def create_order(self, user_id: int, purchase: RomanticReportPurchase) -> PaymentOrder:
        self.order = PaymentOrder(
            order_id=ORDER_ID,
            user_id=user_id,
            product_code="romantic-report-v1",
            # 진짜 저장소와 같은 규칙으로 이름을 짓는다.
            product_name=item_name_for(purchase.relationship_kind),
            purchase=purchase,
            amount=990,
            status="CREATED",
            tid=None,
            aid=None,
            fulfillment_reference=None,
            created_at=NOW,
            approved_at=None,
        )
        return self.order

    async def set_ready(self, order_id: str, tid: str) -> PaymentOrder:
        assert self.order is not None
        self.order = PaymentOrder(**{**self.order.__dict__, "status": "READY", "tid": tid})
        return self.order

    async def set_failed(self, order_id: str, user_id: int) -> PaymentOrder | None:
        return await self._set_status(order_id, user_id, "FAILED")

    async def set_canceled(self, order_id: str, user_id: int) -> PaymentOrder | None:
        return await self._set_status(order_id, user_id, "CANCELED")

    async def get_for_user(self, order_id: str, user_id: int) -> PaymentOrder | None:
        if self.order is None or self.order.order_id != order_id or self.order.user_id != user_id:
            return None
        return self.order

    async def set_approved(
        self, order_id: str, user_id: int, approval: PaymentApprovalResult
    ) -> PaymentOrder | None:
        if await self.get_for_user(order_id, user_id) is None:
            return None
        assert self.order is not None
        self.order = PaymentOrder(
            **{
                **self.order.__dict__,
                "status": "APPROVED",
                "aid": approval.aid,
                "approved_at": approval.approved_at,
            }
        )
        return self.order

    async def attach_report(
        self, order_id: str, user_id: int, report_code: str
    ) -> PaymentOrder | None:
        if await self.get_for_user(order_id, user_id) is None:
            return None
        assert self.order is not None
        self.order = PaymentOrder(**{**self.order.__dict__, "fulfillment_reference": report_code})
        return self.order

    async def claim_report_slot(self, order_id: str, user_id: int) -> datetime | None:
        order = await self.get_for_user(order_id, user_id)
        if order is None or order.status != "APPROVED" or order.fulfillment_reference is not None:
            return None
        if self.claimed_at is not None:
            return None
        self.claimed_at = datetime.now(UTC)
        self.claim_count += 1
        return self.claimed_at

    async def release_report_slot(self, order_id: str, user_id: int, claimed_at: datetime) -> None:
        if self.claimed_at == claimed_at:
            self.claimed_at = None

    async def _set_status(self, order_id: str, user_id: int, status: str) -> PaymentOrder | None:
        if await self.get_for_user(order_id, user_id) is None:
            return None
        assert self.order is not None
        self.order = PaymentOrder(**{**self.order.__dict__, "status": cast(PaymentStatus, status)})
        return self.order


class FakePaymentGateway:
    def __init__(self) -> None:
        self.ready_request: PaymentReadyRequest | None = None
        self.approval_calls = 0

    async def ready(self, request: PaymentReadyRequest) -> PaymentReadyResult:
        self.ready_request = request
        return PaymentReadyResult(
            tid="T1234567890123456789",
            next_redirect_app_url="https://pay.test/app",
            next_redirect_mobile_url="https://pay.test/mobile",
            next_redirect_pc_url="https://pay.test/pc",
        )

    async def approve(
        self,
        *,
        tid: str,
        order_id: str,
        partner_user_id: str,
        pg_token: str,
        amount: int,
    ) -> PaymentApprovalResult:
        self.approval_calls += 1
        assert pg_token == "pg-token"
        return PaymentApprovalResult(
            aid="A1234567890123456789",
            tid=tid,
            partner_order_id=order_id,
            partner_user_id=partner_user_id,
            amount=amount,
            payment_method_type="MONEY",
            approved_at=NOW,
        )


def _client(
    repository: MemoryPaymentRepository,
    gateway: FakePaymentGateway,
    *,
    settings: Settings | None = None,
    report_repository: RomanticReportRepository | None = None,
) -> tuple[TestClient, FastAPI]:
    application = create_app()
    application.dependency_overrides[require_current_user] = lambda: USER
    application.dependency_overrides[get_payment_repository] = lambda: repository
    application.dependency_overrides[get_payment_gateway] = lambda: gateway
    selected_report_repository = report_repository or MemoryReportRepository()
    application.dependency_overrides[get_romantic_report_repository] = lambda: (
        selected_report_repository
    )
    configured_settings = settings or Settings(_env_file=None)
    application.dependency_overrides[get_settings] = lambda: configured_settings
    return TestClient(application), application


def test_prepares_and_approves_fixed_price_payment_idempotently() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    client, _ = _client(repository, gateway)

    ready = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert ready.status_code == 200
    assert ready.json()["amount"] == 990
    assert ready.json()["redirect_url"]["pc"] == "https://pay.test/pc"
    assert gateway.ready_request is not None
    assert gateway.ready_request.amount == 990
    assert gateway.ready_request.partner_user_id == "pakit-42"
    assert gateway.ready_request.approval_url.endswith(f"/api/payments/kakaopay/{ORDER_ID}/approve")

    first = client.get(
        f"/api/payments/kakaopay/{ORDER_ID}/approve",
        params={"pg_token": "pg-token"},
        follow_redirects=False,
    )
    second = client.get(
        f"/api/payments/kakaopay/{ORDER_ID}/approve",
        params={"pg_token": "pg-token"},
        follow_redirects=False,
    )

    assert first.status_code == 307
    assert first.headers["location"].endswith(
        f"/payments/kakaopay/complete?order_id={ORDER_ID}&status=approved"
    )
    assert second.status_code == 307
    assert gateway.approval_calls == 1


def test_lists_only_current_users_approved_payments() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    client, _ = _client(repository, gateway)

    assert client.get("/api/payments/kakaopay").json() == {"total": 0, "items": []}

    client.post("/api/payments/kakaopay/ready", json=PURCHASE)
    client.get(
        f"/api/payments/kakaopay/{ORDER_ID}/approve",
        params={"pg_token": "pg-token"},
        follow_redirects=False,
    )
    response = client.get("/api/payments/kakaopay")

    assert response.status_code == 200
    assert response.json() == {
        "total": 1,
        "items": [
            {
                "order_id": ORDER_ID,
                "product_code": "romantic-report-v1",
                "product_name": "Pakit 연인 관계 설명서",
                "status": "APPROVED",
                "amount": 990,
                "currency": "KRW",
                "fulfillment_reference": None,
                "created_at": "2026-10-07T00:00:00Z",
                "approved_at": "2026-10-07T00:00:00Z",
                "mine_result_code": "MINE0001",
                "partner_result_code": "FRIEND01",
                "mine_gender": PURCHASE["mine_gender"],
                "partner_gender": PURCHASE["partner_gender"],
                # 관계를 묻기 전에 만들어진 주문이라 비어 있다.
                "relationship_kind": None,
            }
        ],
    }


def test_returns_to_local_frontend_that_started_payment() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    client, _ = _client(repository, gateway)

    ready = client.post(
        "/api/payments/kakaopay/ready",
        json=PURCHASE,
        headers={"Origin": "http://localhost:5173"},
    )

    assert ready.status_code == 200
    assert gateway.ready_request is not None
    callback_query = parse_qs(urlparse(gateway.ready_request.approval_url).query)
    assert callback_query["frontend_origin"] == ["http://localhost:5173"]

    approved = client.get(
        f"/api/payments/kakaopay/{ORDER_ID}/approve",
        params={"pg_token": "pg-token", "frontend_origin": "http://localhost:5173"},
        follow_redirects=False,
    )

    assert approved.status_code == 307
    assert approved.headers["location"].startswith(
        "http://localhost:5173/payments/kakaopay/complete?"
    )


def test_uses_configured_public_api_origin_for_gateway_callbacks() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    settings = Settings(
        _env_file=None,
        kakao_redirect_uri="https://api.pakit.kr/api/auth/kakao/callback",
    )
    client, _ = _client(repository, gateway, settings=settings)

    ready = client.post(
        "/api/payments/kakaopay/ready",
        json=PURCHASE,
        headers={"Origin": "https://pakit.kr"},
    )

    assert ready.status_code == 200
    assert gateway.ready_request is not None
    assert gateway.ready_request.approval_url.startswith(
        f"https://api.pakit.kr/api/payments/kakaopay/{ORDER_ID}/approve?"
    )
    assert gateway.ready_request.cancel_url.startswith(
        f"https://api.pakit.kr/api/payments/kakaopay/{ORDER_ID}/cancel?"
    )
    assert gateway.ready_request.fail_url.startswith(
        f"https://api.pakit.kr/api/payments/kakaopay/{ORDER_ID}/fail?"
    )


def test_ignores_untrusted_payment_frontend_origin() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    client, _ = _client(repository, gateway)

    client.post(
        "/api/payments/kakaopay/ready",
        json=PURCHASE,
        headers={"Origin": "https://evil.example"},
    )

    assert gateway.ready_request is not None
    assert "frontend_origin" not in gateway.ready_request.approval_url


def test_rejects_payment_when_mine_result_is_not_owned() -> None:
    repository = MemoryPaymentRepository(owns_result=False)
    gateway = FakePaymentGateway()
    client, _ = _client(repository, gateway)

    response = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PAYMENT_RESULT_NOT_OWNED"
    assert gateway.ready_request is None


def test_rejects_payment_when_mine_result_is_missing() -> None:
    repository = MemoryPaymentRepository(mine_exists=False)
    gateway = FakePaymentGateway()
    client, _ = _client(repository, gateway)

    response = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PAYMENT_MINE_RESULT_NOT_FOUND"
    assert repository.order is None
    assert gateway.ready_request is None


def test_rejects_payment_when_partner_result_is_missing() -> None:
    repository = MemoryPaymentRepository(partner_exists=False)
    gateway = FakePaymentGateway()
    client, _ = _client(repository, gateway)

    response = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PAYMENT_PARTNER_RESULT_NOT_FOUND"
    assert repository.order is None
    assert gateway.ready_request is None


def test_requires_kakaopay_configuration() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    client, application = _client(repository, gateway)
    application.dependency_overrides[get_payment_gateway] = lambda: None

    response = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "KAKAOPAY_NOT_CONFIGURED"


class MemoryReportRepository:
    def __init__(
        self,
        *,
        unavailable_codes: set[str] | None = None,
        unsupported_codes: set[str] | None = None,
    ) -> None:
        self.stored: StoredRomanticReport | None = None
        self.reuse_current_version = True
        self.unavailable_codes = unavailable_codes or set()
        self.unsupported_codes = unsupported_codes or set()

    async def get_by_report_code(self, report_code: str) -> StoredRomanticReport | None:
        if self.stored is None or self.stored.report_code != report_code:
            return None
        return self.stored

    async def get_profile_source(self, result_code: str) -> RelationshipProfileSource | None:
        if result_code in self.unavailable_codes:
            raise RelationshipProfileSourceUnavailableError
        if result_code not in {"MINE0001", "FRIEND01"}:
            return None
        return RelationshipProfileSource(
            result_code=result_code,
            nickname="본인" if result_code == "MINE0001" else "상대",
            mbti="ENTP" if result_code == "MINE0001" else "INFP",
            assessment_version=(
                "unsupported" if result_code in self.unsupported_codes else "2026-08-20.1"
            ),
            axis_scores={"attachment": 50, "expression": 50, "routine": 50, "egen": 50},
            answers={
                "step1.q06": "interrupt",
                "step1.q07": "brunch_cafe",
                "step1.q12": "listen_to_me",
                "step2.q01": "inspect_profile",
                "step2.q02": "hint_and_wait",
                "step2.q03": "rehearse_with_ai",
                "step2.q04": 50,
                "step2.q05": "share_everything",
                "step2.q08": "express_with_words",
                "step2.q09": "ruminate",
                "step2.q10": "try_new_menu",
                "step2.q11": "try_new_store",
                "step2.q12": "skip",
            },
        )

    async def find_existing(self, **keys: str) -> StoredRomanticReport | None:
        return self.stored if self.reuse_current_version else None

    async def save(self, report: RomanticReportToSave) -> StoredRomanticReport:
        self.stored = StoredRomanticReport(report.report_code, report.content, NOW)
        return self.stored


class FakeReportGenerator:
    model = "test-model"

    def __init__(self) -> None:
        self.calls = 0

    async def generate(self, *, instructions: str, user_prompt: str) -> GeneratedRelationshipReport:
        self.calls += 1
        headings = (
            "이 관계의 핵심 구조",
            "연락 속도의 차이",
            "마음을 확인하는 방식",
            "갈등이 이어지는 과정",
            "회복의 리듬",
            "표현이 번역되는 순간",
            "이 관계가 가진 힘",
            "서로에게 해주면 좋은 것",
            "둘만의 관계 규칙",
            "이 관계의 성장 방향",
        )
        content = "\n\n".join(
            f"## {index}. {heading}\n\n본문" for index, heading in enumerate(headings, start=1)
        )
        return GeneratedRelationshipReport(content=content)


def test_rejects_payment_when_mine_result_requires_retest() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    report_repository = MemoryReportRepository(unavailable_codes={"MINE0001"})
    client, _ = _client(repository, gateway, report_repository=report_repository)

    response = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PAYMENT_MINE_RESULT_RETEST_REQUIRED"
    assert repository.order is None
    assert gateway.ready_request is None


def test_rejects_payment_when_partner_result_requires_retest() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    report_repository = MemoryReportRepository(unavailable_codes={"FRIEND01"})
    client, _ = _client(repository, gateway, report_repository=report_repository)

    response = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PAYMENT_PARTNER_RESULT_RETEST_REQUIRED"
    assert repository.order is None
    assert gateway.ready_request is None


def test_rejects_payment_when_result_cannot_build_current_profile() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    report_repository = MemoryReportRepository(unsupported_codes={"MINE0001"})
    client, _ = _client(repository, gateway, report_repository=report_repository)

    response = client.post("/api/payments/kakaopay/ready", json=PURCHASE)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PAYMENT_MINE_RESULT_RETEST_REQUIRED"
    assert repository.order is None
    assert gateway.ready_request is None


def test_generates_report_only_after_payment_is_approved() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    client, application = _client(repository, gateway)
    application.dependency_overrides[get_romantic_report_repository] = lambda: (
        MemoryReportRepository()
    )
    application.dependency_overrides[get_romantic_report_generator] = FakeReportGenerator

    ready = client.post("/api/payments/kakaopay/ready", json=PURCHASE)
    assert ready.status_code == 200
    before_payment = client.post(f"/api/relationship-reports/romantic/orders/{ORDER_ID}")
    assert before_payment.status_code == 402

    approved = client.get(
        f"/api/payments/kakaopay/{ORDER_ID}/approve",
        params={"pg_token": "pg-token"},
        follow_redirects=False,
    )
    generated = client.post(f"/api/relationship-reports/romantic/orders/{ORDER_ID}")

    assert approved.status_code == 307
    assert generated.status_code == 200
    assert generated.json()["content"].startswith("## 1. 이 관계의 핵심 구조")
    assert repository.order is not None
    assert repository.order.fulfillment_reference == generated.json()["report_code"]


def test_paid_report_stays_fixed_when_generation_version_changes() -> None:
    repository = MemoryPaymentRepository()
    gateway = FakePaymentGateway()
    report_repository = MemoryReportRepository()
    generator = FakeReportGenerator()
    client, application = _client(repository, gateway)
    application.dependency_overrides[get_romantic_report_repository] = lambda: report_repository
    application.dependency_overrides[get_romantic_report_generator] = lambda: generator

    client.post("/api/payments/kakaopay/ready", json=PURCHASE)
    client.get(
        f"/api/payments/kakaopay/{ORDER_ID}/approve",
        params={"pg_token": "pg-token"},
        follow_redirects=False,
    )
    first = client.post(f"/api/relationship-reports/romantic/orders/{ORDER_ID}")
    report_repository.reuse_current_version = False
    reopened = client.post(f"/api/relationship-reports/romantic/orders/{ORDER_ID}")

    assert first.status_code == 200
    assert reopened.status_code == 200
    assert reopened.json() == first.json()
    assert generator.calls == 1


class LosesClaimPaymentRepository(MemoryPaymentRepository):
    """읽은 뒤 선점하기 전에 다른 요청이 먼저 가져간 상황을 흉내낸다."""

    async def claim_report_slot(self, order_id: str, user_id: int) -> datetime | None:
        await super().claim_report_slot(order_id, user_id)
        return None


def test_does_not_call_ai_when_another_request_claimed_the_order_first() -> None:
    repository = LosesClaimPaymentRepository()
    gateway = FakePaymentGateway()
    report_repository = MemoryReportRepository()
    generator = FakeReportGenerator()
    client, application = _client(repository, gateway)
    application.dependency_overrides[get_romantic_report_repository] = lambda: report_repository
    application.dependency_overrides[get_romantic_report_generator] = lambda: generator

    client.post("/api/payments/kakaopay/ready", json=PURCHASE)
    client.get(
        f"/api/payments/kakaopay/{ORDER_ID}/approve",
        params={"pg_token": "pg-token"},
        follow_redirects=False,
    )
    overlapped = client.post(f"/api/relationship-reports/romantic/orders/{ORDER_ID}")

    assert overlapped.status_code == 409
    assert overlapped.json()["error"]["code"] == "RELATIONSHIP_REPORT_IN_PROGRESS"
    assert generator.calls == 0
    assert repository.claim_count == 1


def test_names_the_product_on_the_payment_screen_by_relationship() -> None:
    """상품도 가격도 하나지만, 친구로 산 사람에게 연인이라고 보이면 잘못 샀다고 느낀다."""
    gateway = FakePaymentGateway()
    client, _ = _client(MemoryPaymentRepository(), gateway)

    client.post(
        "/api/payments/kakaopay/ready",
        json={**PURCHASE, "relationship_kind": "friend"},
    )
    assert gateway.ready_request is not None
    assert gateway.ready_request.item_name == "Pakit 친구 관계 설명서"
    assert gateway.ready_request.item_code == "romantic-report-v1"
    assert gateway.ready_request.amount == 990

    client.post("/api/payments/kakaopay/ready", json=PURCHASE)
    assert gateway.ready_request.item_name == "Pakit 연인 관계 설명서"


def test_keeps_the_relationship_on_the_order_the_buyer_looks_back_at() -> None:
    """결제 내역과 설명서 머리의 하트는 연인에게만 쓴다. 주문이 관계를 들고 있어야 가른다."""
    repository = MemoryPaymentRepository()
    client, _ = _client(repository, FakePaymentGateway())

    client.post(
        "/api/payments/kakaopay/ready",
        json={**PURCHASE, "relationship_kind": "friend"},
    )
    client.get(f"/api/payments/kakaopay/{ORDER_ID}/approve", params={"pg_token": "pg-token"})

    mine = client.get("/api/payments/kakaopay")
    assert mine.status_code == 200
    order = mine.json()["items"][0]
    assert order["relationship_kind"] == "friend"
    # 어드민과 결제 내역이 함께 읽는 이름이다. 결제창 이름만 바꾸면 여기가 연인으로 남는다.
    assert order["product_name"] == "Pakit 친구 관계 설명서"


def test_single_order_carries_the_pair_and_relationship_for_the_loading_screen() -> None:
    """결제 직후 화면은 이 응답만 보고 두 사람과 제목을 그린다. 빠지면 동그라미가 빈다."""
    client, _ = _client(MemoryPaymentRepository(), FakePaymentGateway())

    client.post(
        "/api/payments/kakaopay/ready",
        json={**PURCHASE, "relationship_kind": "friend"},
    )
    response = client.get(f"/api/payments/kakaopay/{ORDER_ID}")

    assert response.status_code == 200
    body = response.json()
    assert body["mine_result_code"] == PURCHASE["mine_result_code"]
    assert body["partner_result_code"] == PURCHASE["partner_result_code"]
    assert body["relationship_kind"] == "friend"
    assert body["product_name"] == "Pakit 친구 관계 설명서"


def test_personal_checkout_and_fulfillment() -> None:
    import asyncio
    from collections.abc import AsyncIterator
    from unittest.mock import patch

    from httpx2 import ASGITransport, AsyncClient
    from pydantic import SecretStr
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from pakit.api.schemas.assessment_submissions import ASSESSMENT_SUBMISSION_EXAMPLE
    from pakit.core.database import get_database_session
    from pakit.core.models import AssessmentResultRecord, Base

    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)

        async def dependency() -> AsyncIterator[AsyncSession]:
            async with sessions() as session:
                yield session

        app = create_app()

        class PersonalGateway(FakePaymentGateway):
            async def ready(self, request: PaymentReadyRequest) -> PaymentReadyResult:
                from dataclasses import replace

                return replace(await super().ready(request), tid=request.order_id[:20])

        gateway = PersonalGateway()
        app.dependency_overrides[get_database_session] = dependency
        app.dependency_overrides[get_payment_gateway] = lambda: gateway
        settings = Settings(_env_file=None)
        app.dependency_overrides[get_settings] = lambda: settings
        example = ASSESSMENT_SUBMISSION_EXAMPLE
        async with sessions() as db:
            for code, owner in [("MINE0001", 42), ("LEGACY01", 42), ("OTHER001", 43)]:
                db.add(
                    AssessmentResultRecord(
                        result_code=code,
                        user_id=owner,
                        assessment_version="2026-08-20.1",
                        content_version="sample",
                        result_snapshot={"participant": example["participant"]},
                        response_snapshot=None
                        if code == "LEGACY01"
                        else {k: v for k, v in example.items() if k != "participant"},
                    )
                )
            await db.commit()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            url = "/api/payments/kakaopay/personal/ready"
            body = {"mine_result_code": "MINE0001"}
            assert (await client.post(url, json=body)).status_code == 401
            denied = await client.post(f"/api/personal-reports/orders/{ORDER_ID}")
            assert denied.status_code == 401
            assert denied.headers["cache-control"] == "no-store"
            app.dependency_overrides[require_current_user] = lambda: USER
            assert (await client.post(url, json=body)).status_code == 503
            settings.openai_api_key = SecretStr("fake")
            assert (await client.post(url, json={**body, "amount": 1})).status_code == 422
            for code, status in [("LEGACY01", 409), ("OTHER001", 403), ("MISSING1", 404)]:
                assert (
                    await client.post(url, json={"mine_result_code": code})
                ).status_code == status
            assert gateway.ready_request is None
            ready = (await client.post(url, json=body)).json()
            assert ready["amount"] == 990 and ready["product_code"] == "personal-report-v1"
            assert gateway.ready_request is not None
            assert gateway.ready_request.item_name == "Pakit 비밀 사용 설명서"
            order = ready["order_id"]
            path = f"/api/personal-reports/orders/{order}"
            assert (await client.post(path)).status_code == 402
            second = (await client.post(url, json=body)).json()["order_id"]
            canceled = (await client.post(url, json=body)).json()["order_id"]
            assert (
                await client.get(f"/api/payments/kakaopay/{canceled}/cancel")
            ).status_code == 307
            assert (
                await client.post(f"/api/personal-reports/orders/{canceled}")
            ).status_code == 402
            approve = f"/api/payments/kakaopay/{order}/approve?pg_token=pg-token"
            for _ in range(2):
                assert (await client.get(approve)).status_code == 307
            # 두 결제창을 열어 둬도 앞서 승인된 주문으로 돌아간다.
            returned = await client.get(approve.replace(order, second))
            assert returned.status_code == 307 and order in returned.headers["location"]
            assert gateway.approval_calls == 1
            duplicate = await client.post(url, json=body)
            assert duplicate.status_code == 409 and duplicate.json()["order_id"] == order
            assert (
                await client.post(f"/api/relationship-reports/romantic/orders/{order}")
            ).status_code == 404
            item = (await client.get("/api/payments/kakaopay")).json()["items"][0]
            assert item["partner_result_code"] is None
            with patch(
                "pakit.services.personal_reports.generate_personal_report",
                side_effect=[ValueError(), "saved"],
            ) as generate:
                app.dependency_overrides[require_current_user] = lambda: StoredUser(43, NOW, NOW)
                assert (await client.post(path)).status_code == 404
                app.dependency_overrides[require_current_user] = lambda: USER
                assert (await client.post(path + "?poll=true")).status_code == 502
                generate.assert_not_called()
                assert (await client.post(path)).status_code == 202
                assert (await client.post(path + "?poll=true")).status_code == 502
                assert (await client.post(path)).status_code == 202
                for _ in range(2):
                    response = await client.post(path)
                    assert response.headers["cache-control"] == "no-store"
                    assert response.json()["content"] == "saved"
                assert generate.call_count == 2
            app.dependency_overrides[require_current_user] = lambda: StoredUser(43, NOW, NOW)
            assert (await client.post(path)).status_code == 404
        await engine.dispose()

    asyncio.run(run())
