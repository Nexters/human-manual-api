from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from pakit.api.auth_dependencies import require_current_user
from pakit.api.dependencies import (
    DatabaseSession,
    get_payment_gateway,
    get_result_repository,
    get_usage_event_repository,
)
from pakit.api.routes.payments import OrderId, _error, _gateway_callback_url, _safe_frontend_origin
from pakit.api.schemas.payments import (
    KakaoPayReadyOutput,
    KakaoPayRedirectOutput,
    PaymentOrderOutput,
    PersonalReadyInput,
    PersonalReportOutput,
)
from pakit.core.config import Settings, get_settings
from pakit.core.models import PaymentOrderRecord, PersonalReportRecord
from pakit.core.payment_repository import SqlAlchemyPaymentRepository
from pakit.services.payment_service import (
    PERSONAL_REPORT_PRODUCT_CODE,
    PaymentGateway,
    PaymentGatewayError,
    PaymentMineResultNotFoundError,
    PaymentMineResultRetestRequiredError,
    PaymentResultNotOwnedError,
    PersonalReportPurchase,
    ready_order_payment,
)
from pakit.services.personal_reports import fulfill_personal_order, personal_source
from pakit.services.result_repository import ResultRepository
from pakit.services.usage_event_repository import UsageEventRepository
from pakit.services.usage_tracking_service import record_report_purchase_clicked
from pakit.services.user_repository import StoredUser

router = APIRouter(tags=["Personal Report"])
User = Annotated[StoredUser, Depends(require_current_user)]
Config = Annotated[Settings, Depends(get_settings)]


@router.post(
    "/personal-reports/purchase-click", status_code=204, summary="개인 설명서 구매 버튼 클릭 기록"
)
async def record_personal_purchase_click(
    body: PersonalReadyInput,
    results: Annotated[ResultRepository, Depends(get_result_repository)],
    events: Annotated[UsageEventRepository, Depends(get_usage_event_repository)],
) -> Response:
    code = body.mine_result_code
    if await results.get(code) is None:
        return _error(404, "PAYMENT_MINE_RESULT_NOT_FOUND", "내 결과를 찾을 수 없어요.")
    await record_report_purchase_clicked(events, mine_result_code=code)
    return Response(status_code=204)


@router.post("/payments/kakaopay/personal/ready", response_model=KakaoPayReadyOutput)
async def prepare_personal(
    body: PersonalReadyInput,
    request: Request,
    user: User,
    session: DatabaseSession,
    settings: Config,
    gateway: Annotated[PaymentGateway | None, Depends(get_payment_gateway)],
) -> KakaoPayReadyOutput | JSONResponse:
    repo = SqlAlchemyPaymentRepository(session)
    code = body.mine_result_code
    existing = await repo.approved_personal(user.id, code)
    if existing:
        return JSONResponse(
            status_code=409,
            content={
                "error": {"code": "PERSONAL_ALREADY_PAID", "message": "이미 구매한 설명서예요."},
                "order_id": existing.order_id,
            },
        )
    if not gateway or not settings.openai_api_key:
        return _error(503, "PERSONAL_UNAVAILABLE", "현재 결제를 이용할 수 없어요.")
    origin = _safe_frontend_origin(request.headers.get("origin"))
    try:
        source = await personal_source(session, user.id, code)
        order = await repo.create_order(user.id, PersonalReportPurchase(code, source.gender))
        ready = await ready_order_payment(
            order,
            repo,
            gateway,
            _gateway_callback_url(request, settings, "approve_kakaopay_payment", origin),
            _gateway_callback_url(request, settings, "cancel_kakaopay_payment", origin),
            _gateway_callback_url(request, settings, "fail_kakaopay_payment", origin),
        )
    except PaymentMineResultNotFoundError:
        return _error(404, "PAYMENT_MINE_RESULT_NOT_FOUND", "내 결과를 찾을 수 없어요.")
    except PaymentResultNotOwnedError:
        return _error(403, "PAYMENT_RESULT_NOT_OWNED", "본인 결과만 구매할 수 있어요.")
    except PaymentMineResultRetestRequiredError:
        return _error(
            409, "PAYMENT_MINE_RESULT_RETEST_REQUIRED", "이전 결과예요. 새로 테스트해 주세요."
        )
    except PaymentGatewayError:
        return _error(502, "KAKAOPAY_READY_FAILED", "카카오페이 결제 준비에 실패했어요.")
    return KakaoPayReadyOutput(
        **PaymentOrderOutput.from_order(ready.order).model_dump(),
        redirect_url=KakaoPayRedirectOutput.from_result(ready.redirect),
    )


@router.post(
    "/personal-reports/orders/{order_id}",
    response_model=PersonalReportOutput,
    responses={202: {"description": "생성 중"}},
)
async def personal_report(
    order_id: OrderId,
    user: User,
    session: DatabaseSession,
    settings: Config,
    tasks: BackgroundTasks,
    poll: bool = False,
) -> PersonalReportOutput | JSONResponse:
    order = await session.scalar(
        select(PaymentOrderRecord).where(
            PaymentOrderRecord.order_id == order_id,
            PaymentOrderRecord.user_id == user.id,
            PaymentOrderRecord.product_code == PERSONAL_REPORT_PRODUCT_CODE,
        )
    )
    if order is None:
        return _error(404, "PAYMENT_ORDER_NOT_FOUND", "구매한 설명서를 찾을 수 없어요.")
    if order.status != "APPROVED":
        return _error(402, "PAYMENT_REQUIRED", "승인된 결제가 필요합니다.")
    if order.fulfillment_reference:
        report = await session.get(PersonalReportRecord, order_id)
        if report is None:
            return _error(500, "REPORT_MISSING", "저장한 설명서를 찾을 수 없어요.")
        return PersonalReportOutput.model_validate(report, from_attributes=True)
    pending = JSONResponse(status_code=202, content={"status": "GENERATING"})
    if poll:
        if order.report_claimed_at is None:
            return _error(502, "GENERATION_FAILED", "다시 시도해 주세요. 추가 결제는 없어요.")
        return pending
    if not settings.openai_api_key:
        return _error(503, "PERSONAL_UNAVAILABLE", "설명서 생성 설정이 필요합니다.")
    try:
        submission = await personal_source(
            session, user.id, order.product_payload["mine_result_code"], paid=True
        )
    except (
        PaymentMineResultNotFoundError,
        PaymentResultNotOwnedError,
        PaymentMineResultRetestRequiredError,
    ):
        return _error(409, "SOURCE_UNAVAILABLE", "구매한 테스트 정보를 확인할 수 없어요.")
    claimed = await SqlAlchemyPaymentRepository(session).claim_report_slot(order_id, user.id)
    if claimed:
        tasks.add_task(
            fulfill_personal_order,
            async_sessionmaker(session.bind),
            order_id,
            user.id,
            claimed,
            submission,
            settings.openai_api_key.get_secret_value(),
        )
    return pending
