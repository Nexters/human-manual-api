from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi.responses import JSONResponse

from pakit.api.auth_dependencies import require_current_user
from pakit.api.dependencies import (
    get_payment_repository,
    get_romantic_report_generator,
    get_romantic_report_repository,
)
from pakit.api.schemas.assessment_submissions import ErrorResponse
from pakit.api.schemas.romantic_reports import (
    RomanticReportOutput,
)
from pakit.services.payment_service import (
    ROMANTIC_REPORT_PRODUCT_CODE,
    PaymentRepository,
    RomanticReportPurchase,
)
from pakit.services.romantic_profile_builder import RomanticProfileUnavailableError
from pakit.services.romantic_report_generator import (
    RomanticReportGenerationError,
    RomanticReportGenerator,
)
from pakit.services.romantic_report_repository import (
    RelationshipProfileSourceUnavailableError,
    RomanticReportRepository,
)
from pakit.services.romantic_report_service import (
    CreateRomanticReportCommand,
    RomanticReportResultNotFoundError,
    as_relationship_kind,
    create_romantic_report,
)
from pakit.services.user_repository import StoredUser

router = APIRouter(prefix="/relationship-reports", tags=["Relationship Report"])
OrderId = Annotated[
    str,
    Path(min_length=16, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
]


@router.post(
    "/romantic/orders/{order_id}",
    response_model=RomanticReportOutput,
    summary="결제한 연인 관계 설명서 생성",
    responses={
        401: {"model": ErrorResponse, "description": "로그인 필요"},
        402: {"model": ErrorResponse, "description": "승인된 결제가 아님"},
        409: {"model": ErrorResponse, "description": "생성 중이거나 원본 응답을 쓸 수 없음"},
        404: {"model": ErrorResponse, "description": "결제 주문 없음"},
        502: {"model": ErrorResponse, "description": "AI 생성 실패"},
        503: {"model": ErrorResponse, "description": "AI 생성 설정 없음"},
    },
)
async def generate_paid_romantic_report(
    order_id: OrderId,
    user: Annotated[StoredUser, Depends(require_current_user)],
    payment_repository: Annotated[PaymentRepository, Depends(get_payment_repository)],
    report_repository: Annotated[RomanticReportRepository, Depends(get_romantic_report_repository)],
    generator: Annotated[RomanticReportGenerator | None, Depends(get_romantic_report_generator)],
) -> RomanticReportOutput | JSONResponse:
    order = await payment_repository.get_for_user(order_id, user.id)
    if (
        order is None
        or order.product_code != ROMANTIC_REPORT_PRODUCT_CODE
        or not isinstance(order.purchase, RomanticReportPurchase)
    ):
        return _error(404, "PAYMENT_ORDER_NOT_FOUND", "결제 주문을 찾을 수 없습니다.")
    if order.status != "APPROVED":
        return _error(402, "PAYMENT_REQUIRED", "승인된 결제가 필요합니다.")
    if order.fulfillment_reference is not None:
        return await _stored_report_response(report_repository, order.fulfillment_reference)
    if generator is None:
        return _error(
            503,
            "RELATIONSHIP_REPORT_AI_NOT_CONFIGURED",
            "관계 설명서 AI 생성 설정이 필요합니다.",
        )

    # AI를 부르기 전에 생성 권리를 선점한다. 동시 요청이 와도 한 번만 생성된다.
    claimed_at = await payment_repository.claim_report_slot(order_id, user.id)
    if claimed_at is None:
        return _error(
            409,
            "RELATIONSHIP_REPORT_IN_PROGRESS",
            "관계 설명서를 만들고 있어요. 잠시 후 다시 열어주세요.",
        )

    purchase = order.purchase
    try:
        report = await create_romantic_report(
            CreateRomanticReportCommand(
                mine_result_code=purchase.mine_result_code,
                partner_result_code=purchase.partner_result_code,
                mine_gender=purchase.mine_gender,
                partner_gender=purchase.partner_gender,
                relationship_kind=as_relationship_kind(purchase.relationship_kind),
                concern=purchase.concern,
            ),
            report_repository,
            generator,
        )
    except RomanticReportResultNotFoundError:
        await payment_repository.release_report_slot(order_id, user.id, claimed_at)
        return _error(
            404, "RELATIONSHIP_REPORT_RESULT_NOT_FOUND", "테스트 결과를 찾을 수 없습니다."
        )
    except (RelationshipProfileSourceUnavailableError, RomanticProfileUnavailableError):
        await payment_repository.release_report_slot(order_id, user.id, claimed_at)
        return _error(
            409,
            "RELATIONSHIP_PROFILE_UNAVAILABLE",
            "이 결과의 원본 응답으로는 아직 관계 설명서를 만들 수 없습니다.",
        )
    except RomanticReportGenerationError:
        await payment_repository.release_report_slot(order_id, user.id, claimed_at)
        return _error(
            502,
            "RELATIONSHIP_REPORT_GENERATION_FAILED",
            "관계 설명서 생성에 실패했습니다. 잠시 후 다시 시도해주세요.",
        )
    # 생성이 끝나야 주문에 설명서를 연결한다. 연결된 코드는 항상 실제로 존재한다.
    await payment_repository.attach_report(order_id, user.id, report.report_code)
    return RomanticReportOutput(
        report_code=report.report_code,
        content=report.content,
        created_at=report.created_at,
    )


async def _stored_report_response(
    report_repository: RomanticReportRepository,
    report_code: str,
) -> RomanticReportOutput | JSONResponse:
    """주문에 연결된 설명서를 돌려준다."""
    stored = await report_repository.get_by_report_code(report_code)
    if stored is None:
        return _error(
            409,
            "RELATIONSHIP_REPORT_UNAVAILABLE",
            "결제에 연결된 관계 설명서를 찾을 수 없습니다.",
        )
    return RomanticReportOutput(
        report_code=stored.report_code,
        content=stored.content,
        created_at=stored.created_at,
    )


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )
