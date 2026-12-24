from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from pakit.services.romantic_profile_builder import (
    RomanticProfileUnavailableError,
    build_romantic_profile,
)
from pakit.services.romantic_report_repository import (
    RelationshipProfileSourceUnavailableError,
    RomanticReportRepository,
)

PERSONAL_REPORT_PRICE_KRW = 990
PERSONAL_REPORT_PRODUCT_CODE = "personal-report-v1"
PERSONAL_REPORT_NAME = "Pakit 비밀 사용 설명서"
ROMANTIC_REPORT_PRICE_KRW = 990
ROMANTIC_REPORT_PRODUCT_CODE = "romantic-report-v1"
# 결제창과 결제 내역에 연인이라고 뜨면
# 친구로 산 사람이 잘못 샀다고 느낀다.
_ITEM_NAME_BY_KIND = {
    "romantic": "Pakit 연인 관계 설명서",
    "friend": "Pakit 친구 관계 설명서",
}


def item_name_for(relationship_kind: str | None) -> str:
    """관계 유형을 묻기 전에 만들어진 주문에는 값이 없다. 그때는 연인본으로 본다."""
    return _ITEM_NAME_BY_KIND.get(relationship_kind or "romantic", _ITEM_NAME_BY_KIND["romantic"])


# 설명서 생성 선점이 이 시간을 넘기면 끊긴 것으로 보고 다시 잡을 수 있게 한다.
# OpenAI 타임아웃(최대 240초)보다 넉넉히 길어야 생성 중인 요청을 가로채지 않는다.
REPORT_CLAIM_TIMEOUT_SECONDS = 300

PaymentStatus = Literal["CREATED", "READY", "APPROVED", "CANCELED", "FAILED"]
RelationshipReportAccessStatus = Literal[
    "LOGIN_REQUIRED",
    "NOT_PURCHASED",
    "PAID_PENDING_REPORT",
    "READY",
]


@dataclass(frozen=True)
class RomanticReportPurchase:
    mine_result_code: str
    partner_result_code: str
    mine_gender: str
    partner_gender: str
    # 결제 직전에 받기 시작한 값이라, 그 전 주문에는 없다.
    relationship_kind: str | None = None
    concern: str | None = None


@dataclass(frozen=True)
class PersonalReportPurchase:
    mine_result_code: str
    mine_gender: str | None
    partner_result_code: None = None
    partner_gender: None = None
    relationship_kind: None = None
    concern: None = None


@dataclass(frozen=True)
class PaymentOrder:
    order_id: str
    user_id: int
    product_code: str
    product_name: str
    purchase: RomanticReportPurchase | PersonalReportPurchase
    amount: int
    status: PaymentStatus
    tid: str | None
    aid: str | None
    fulfillment_reference: str | None
    created_at: datetime
    approved_at: datetime | None


@dataclass(frozen=True)
class ResultAccess:
    mine_exists: bool
    mine_owned_by_user: bool
    partner_exists: bool


@dataclass(frozen=True)
class RelationshipReportAccess:
    status: RelationshipReportAccessStatus
    order_id: str | None = None
    report_code: str | None = None


@dataclass(frozen=True)
class PaymentReadyRequest:
    order_id: str
    partner_user_id: str
    item_name: str
    item_code: str
    amount: int
    approval_url: str
    cancel_url: str
    fail_url: str


@dataclass(frozen=True)
class PaymentReadyResult:
    tid: str
    next_redirect_app_url: str
    next_redirect_mobile_url: str
    next_redirect_pc_url: str


@dataclass(frozen=True)
class PaymentApprovalResult:
    aid: str
    tid: str
    partner_order_id: str
    partner_user_id: str
    amount: int
    payment_method_type: str
    approved_at: datetime


@dataclass(frozen=True)
class ReadyPayment:
    order: PaymentOrder
    redirect: PaymentReadyResult


class PaymentRepository(Protocol):
    async def list_approved_for_user(self, user_id: int) -> list[PaymentOrder]: ...

    async def get_result_access(
        self, user_id: int, mine_result_code: str, partner_result_code: str
    ) -> ResultAccess: ...

    async def find_approved_romantic_report_order(
        self, user_id: int, mine_result_code: str, partner_result_code: str
    ) -> PaymentOrder | None: ...

    async def create_order(
        self, user_id: int, purchase: RomanticReportPurchase | PersonalReportPurchase
    ) -> PaymentOrder: ...

    async def lock_personal_purchase(self, order: PaymentOrder) -> PaymentOrder: ...

    async def set_ready(self, order_id: str, tid: str) -> PaymentOrder: ...

    async def set_failed(self, order_id: str, user_id: int) -> PaymentOrder | None: ...

    async def set_canceled(self, order_id: str, user_id: int) -> PaymentOrder | None: ...

    async def get_for_user(self, order_id: str, user_id: int) -> PaymentOrder | None: ...

    async def set_approved(
        self,
        order_id: str,
        user_id: int,
        approval: PaymentApprovalResult,
    ) -> PaymentOrder | None: ...

    async def claim_report_slot(self, order_id: str, user_id: int) -> datetime | None: ...

    async def release_report_slot(
        self, order_id: str, user_id: int, claimed_at: datetime
    ) -> None: ...

    async def attach_report(
        self, order_id: str, user_id: int, report_code: str
    ) -> PaymentOrder | None: ...


class PaymentGateway(Protocol):
    async def ready(self, request: PaymentReadyRequest) -> PaymentReadyResult: ...

    async def approve(
        self,
        *,
        tid: str,
        order_id: str,
        partner_user_id: str,
        pg_token: str,
        amount: int,
    ) -> PaymentApprovalResult: ...


class PaymentConfigurationError(RuntimeError):
    pass


class PaymentGatewayError(RuntimeError):
    pass


class PaymentMineResultNotFoundError(RuntimeError):
    pass


class PaymentPartnerResultNotFoundError(RuntimeError):
    pass


class PaymentResultNotOwnedError(RuntimeError):
    pass


class PaymentMineResultRetestRequiredError(RuntimeError):
    pass


class PaymentPartnerResultRetestRequiredError(RuntimeError):
    pass


class PaymentOrderNotFoundError(RuntimeError):
    pass


class PaymentOrderStateError(RuntimeError):
    pass


def payment_partner_user_id(user_id: int) -> str:
    return f"pakit-{user_id}"


async def get_relationship_report_access(
    *,
    user_id: int | None,
    mine_result_code: str,
    partner_result_code: str,
    repository: PaymentRepository,
) -> RelationshipReportAccess:
    if user_id is None:
        return RelationshipReportAccess(status="LOGIN_REQUIRED")

    order = await repository.find_approved_romantic_report_order(
        user_id,
        mine_result_code,
        partner_result_code,
    )
    if order is None:
        return RelationshipReportAccess(status="NOT_PURCHASED")
    if order.fulfillment_reference is None:
        return RelationshipReportAccess(
            status="PAID_PENDING_REPORT",
            order_id=order.order_id,
        )
    return RelationshipReportAccess(
        status="READY",
        order_id=order.order_id,
        report_code=order.fulfillment_reference,
    )


async def prepare_payment(
    *,
    user_id: int,
    purchase: RomanticReportPurchase,
    approval_url: str,
    cancel_url: str,
    fail_url: str,
    repository: PaymentRepository,
    report_repository: RomanticReportRepository,
    gateway: PaymentGateway,
) -> ReadyPayment:
    access = await repository.get_result_access(
        user_id, purchase.mine_result_code, purchase.partner_result_code
    )
    if not access.mine_exists:
        raise PaymentMineResultNotFoundError
    if not access.mine_owned_by_user:
        raise PaymentResultNotOwnedError
    if not access.partner_exists:
        raise PaymentPartnerResultNotFoundError

    await _validate_profile_source(
        purchase.mine_result_code,
        purchase.mine_gender,
        report_repository,
        not_found_error=PaymentMineResultNotFoundError,
        unavailable_error=PaymentMineResultRetestRequiredError,
    )
    await _validate_profile_source(
        purchase.partner_result_code,
        purchase.partner_gender,
        report_repository,
        not_found_error=PaymentPartnerResultNotFoundError,
        unavailable_error=PaymentPartnerResultRetestRequiredError,
    )

    order = await repository.create_order(user_id, purchase)
    return await ready_order_payment(order, repository, gateway, approval_url, cancel_url, fail_url)


async def ready_order_payment(
    order: PaymentOrder,
    repository: PaymentRepository,
    gateway: PaymentGateway,
    approval_url: str,
    cancel_url: str,
    fail_url: str,
) -> ReadyPayment:
    user_id = order.user_id
    try:
        redirect = await gateway.ready(
            PaymentReadyRequest(
                order_id=order.order_id,
                partner_user_id=payment_partner_user_id(user_id),
                item_name=order.product_name,
                item_code=order.product_code,
                amount=order.amount,
                approval_url=approval_url.replace("ORDER_ID", order.order_id),
                cancel_url=cancel_url.replace("ORDER_ID", order.order_id),
                fail_url=fail_url.replace("ORDER_ID", order.order_id),
            )
        )
    except PaymentGatewayError:
        await repository.set_failed(order.order_id, user_id)
        raise
    ready_order = await repository.set_ready(order.order_id, redirect.tid)
    return ReadyPayment(order=ready_order, redirect=redirect)


async def _validate_profile_source(
    result_code: str,
    gender: str,
    repository: RomanticReportRepository,
    *,
    not_found_error: type[RuntimeError],
    unavailable_error: type[RuntimeError],
) -> None:
    try:
        source = await repository.get_profile_source(result_code)
    except RelationshipProfileSourceUnavailableError as error:
        raise unavailable_error from error
    if source is None:
        raise not_found_error
    try:
        build_romantic_profile(source, gender=gender)
    except RomanticProfileUnavailableError as error:
        raise unavailable_error from error


async def approve_payment(
    *,
    order_id: str,
    user_id: int,
    pg_token: str,
    repository: PaymentRepository,
    gateway: PaymentGateway,
) -> PaymentOrder:
    order = await repository.get_for_user(order_id, user_id)
    if order is None:
        raise PaymentOrderNotFoundError
    if order.product_code == PERSONAL_REPORT_PRODUCT_CODE and order.status == "READY":
        order = await repository.lock_personal_purchase(order)
    if order.status == "APPROVED":
        return order
    if order.status != "READY" or order.tid is None:
        raise PaymentOrderStateError
    partner_user_id = payment_partner_user_id(user_id)
    approval = await gateway.approve(
        tid=order.tid,
        order_id=order.order_id,
        partner_user_id=partner_user_id,
        pg_token=pg_token,
        amount=order.amount,
    )
    if (
        approval.tid != order.tid
        or approval.partner_order_id != order.order_id
        or approval.partner_user_id != partner_user_id
        or approval.amount != order.amount
    ):
        raise PaymentGatewayError("카카오페이 승인 응답이 주문과 일치하지 않습니다.")
    approved = await repository.set_approved(order_id, user_id, approval)
    if approved is None:
        raise PaymentOrderStateError
    return approved
