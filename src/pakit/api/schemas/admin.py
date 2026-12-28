from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class DistributionItem(BaseModel):
    key: str
    count: int
    ratio: float


class ProductMetrics(BaseModel):
    clicks_from: date | None
    purchase_clicks: int | None = Field(
        description="수집 구간 중 구매 버튼을 누른 고유 결과 수. 수집 전에는 null"
    )
    converted_results: int | None = Field(description="클릭 이후 같은 상품을 결제한 고유 결과 수")
    payment_rate: float | None
    paid_orders: int
    revenue_krw: int


class DashboardMetrics(BaseModel):
    personal: ProductMetrics
    compatibility: ProductMetrics
    new_results: int = Field(description="기간에 새로 생성된 결과 수")
    converted_results: int = Field(
        description="신규 결과 중 지금까지 궁합(내 쪽·친구 쪽 무관)에 한 번이라도 나온 결과 수"
    )
    conversion_rate: float | None = Field(description="converted_results / new_results (%)")
    compatibility_people: int = Field(description="기간에 열린 궁합에 등장한 서로 다른 결과 수")
    compatibility_pairs: int = Field(description="기간에 열린 서로 다른 두 결과 조합 수")
    result_views: int = Field(description="기간의 결과 페이지 조회 수")
    purchase_clicks: int = Field(
        description="두 상품에서 관측된 구매 진입 결과 수 합계 (상품별 중복 제거)"
    )
    paid_orders: int = Field(description="기간에 승인된 결제 수 (운영자 테스트 계정 제외)")
    payment_rate: float | None = Field(
        description="상품별 전환 수 합계 / 진입 수 합계 (%). 미수집 기간 포함 시 null"
    )


class DashboardDay(DashboardMetrics):
    date: date


class AdminDashboardOutput(BaseModel):
    date_from: date
    date_to: date
    total_results: int
    summary: DashboardMetrics
    daily: list[DashboardDay]
    top_mbti: list[DistributionItem]
    top_characters: list[DistributionItem]
    top_tags: list[DistributionItem]
    top_compatibility_pairs: list[DistributionItem]


class AdminResultSummary(BaseModel):
    created_at: datetime
    result_code: str
    nickname: str
    mbti: str | None
    result_name: str | None
    character_id: str | None
    tags: list[str]
    axis_scores: dict[str, int]
    assessment_version: str
    content_version: str
    view_count: int
    compatibility_count: int


class AdminResultListOutput(BaseModel):
    items: list[AdminResultSummary]
    page: int
    page_size: int
    total: int
    pages: int


class UsageSummary(BaseModel):
    view_count: int
    last_viewed_at: datetime | None
    compatibility_count: int


class AdminResultDetailOutput(BaseModel):
    result_code: str
    created_at: datetime
    nickname: str | None
    assessment_version: str
    content_version: str
    usage: UsageSummary
    snapshot: dict[str, Any]


class AdminPaymentOutput(BaseModel):
    order_id: str
    user_id: int
    product_code: str
    product_name: str
    product_payload: dict[str, Any]
    amount: int
    currency: str
    status: str
    kakaopay_tid: str | None
    kakaopay_aid: str | None
    payment_method_type: str | None
    report_code: str | None
    created_at: datetime
    approved_at: datetime | None


class AdminPaymentSummaryOutput(BaseModel):
    order_id: str
    user_id: int
    product_code: str
    product_name: str
    amount: int
    currency: str
    status: str
    report_code: str | None
    created_at: datetime
    approved_at: datetime | None


class AdminPaymentListOutput(BaseModel):
    items: list[AdminPaymentSummaryOutput]
    page: int
    page_size: int
    total: int
    pages: int


class AdminUserOutput(BaseModel):
    user_id: int
    created_at: datetime
    last_logged_in_at: datetime
    result_codes: tuple[str, ...]
    order_ids: tuple[str, ...]
    report_codes: tuple[str, ...]
    approved_payment_count: int
    total_paid_amount: int


class AdminUserSummaryOutput(BaseModel):
    user_id: int
    created_at: datetime
    last_logged_in_at: datetime
    result_count: int
    approved_payment_count: int
    total_paid_amount: int
    report_count: int


class AdminUserListOutput(BaseModel):
    items: list[AdminUserSummaryOutput]
    page: int
    page_size: int
    total: int
    pages: int


class AdminPaidReportOutput(BaseModel):
    report_code: str
    order_ids: tuple[str, ...]
    user_ids: tuple[int, ...]
    mine_result_code: str
    partner_result_code: str | None
    mine_gender: str | None
    partner_gender: str | None
    prompt_version: str
    profile_version: str
    model: str
    input_snapshot: dict[str, Any]
    content: str
    provider_response_id: str | None
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime
    product_code: str = "romantic-report-v1"


class AdminPaidReportSummaryOutput(BaseModel):
    report_code: str
    order_count: int
    user_ids: tuple[int, ...]
    mine_result_code: str
    partner_result_code: str | None
    mine_gender: str | None
    partner_gender: str | None
    prompt_version: str
    profile_version: str
    model: str
    created_at: datetime
    product_code: str = "romantic-report-v1"


class AdminPaidReportListOutput(BaseModel):
    items: list[AdminPaidReportSummaryOutput]
    page: int
    page_size: int
    total: int
    pages: int


class AxisAnalytics(BaseModel):
    average: float | None
    median: float | None
    bands: dict[str, int]


class ResultAnalyticsOutput(BaseModel):
    total_results: int
    mbti: list[DistributionItem]
    characters: list[DistributionItem]
    result_names: list[DistributionItem]
    tags: list[DistributionItem]
    assessment_versions: list[DistributionItem]
    content_versions: list[DistributionItem]
    axes: dict[str, AxisAnalytics]


class CompatibilityAnalyticsOutput(BaseModel):
    tracking_started_at: datetime | None
    completed_count: int
    total_result_count: int
    experienced_result_count: int
    experience_ratio: float | None
    viewed_result_count: int
    result_view_count: int
    viewed_result_ratio: float | None
    average_per_experienced_result: float | None
    average_score: float | None
    score_bands: dict[str, int]
    mbti_combinations: list[DistributionItem]
    versions: list[DistributionItem]
    strongest_areas: list[DistributionItem] = Field(
        description="쌍마다 현재 규칙으로 다시 계산한 가장 높은 영역의 분포. 동점은 '동점'"
    )
    area_averages: dict[str, float | None] = Field(
        description="현재 규칙으로 다시 계산한 영역별 평균 점수"
    )


class AdminError(BaseModel):
    detail: str = Field(description="관리자 접근 오류")
