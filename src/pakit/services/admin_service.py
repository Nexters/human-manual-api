from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import fields
from datetime import UTC, date, datetime, time, timedelta
from statistics import median
from typing import Any
from zoneinfo import ZoneInfo

from pakit.domain.assessment_submission import AxisScoresData, CompatibilityProfileData
from pakit.services.admin_repository import (
    StoredAdminPaidReport,
    StoredAdminPayment,
    StoredAdminUser,
    StoredResult,
    StoredUsageEvent,
)
from pakit.services.compatibility_service import (
    DIMENSION_KEYS,
    score_profiles,
    strongest_dimensions,
)
from pakit.services.payment_service import (
    PERSONAL_REPORT_PRODUCT_CODE,
    ROMANTIC_REPORT_PRODUCT_CODE,
)

SEOUL = ZoneInfo("Asia/Seoul")
AXIS_KEYS = ("attachment", "expression", "routine", "egen")
BANDS = ((0, 24, "0~24"), (25, 49, "25~49"), (50, 74, "50~74"), (75, 100, "75~100"))
# 운영자가 직접 테스트한 계정이라 관리자 목록에 섞이면 실제 사용자 수를 가린다.
ADMIN_EXCLUDED_USER_IDS: frozenset[int] = frozenset({1})


# 관리자 통계에서 영역을 부르는 이름. 상세 화면의 질문형 제목을 줄였다.
AREA_LABELS = {"distance": "거리감", "conflict": "서운함", "care": "마음", "pace": "노는 방식"}
TIED_AREA_LABEL = "동점"


def _compatibility_inputs(
    result: StoredResult,
) -> tuple[CompatibilityProfileData, AxisScoresData] | None:
    """궁합 계산에 필요한 프로필과 성향 축. 궁합 기능 이전 스냅샷에는 없다."""
    profile = result.snapshot.get("compatibility_profile")
    unboxing = result.snapshot.get("unboxing_kit")
    if not isinstance(profile, dict) or not isinstance(unboxing, dict):
        return None
    axes = unboxing.get("axis_scores")
    if not isinstance(axes, dict):
        return None
    try:
        return (
            CompatibilityProfileData(
                **{field.name: profile[field.name] for field in fields(CompatibilityProfileData)}
            ),
            AxisScoresData(**{key: axes[key] for key in AXIS_KEYS}),
        )
    except KeyError:
        return None


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _nickname(result: StoredResult) -> str | None:
    participant = result.snapshot.get("participant")
    if not isinstance(participant, dict):
        return None
    nickname = participant.get("nickname")
    return nickname if isinstance(nickname, str) else None


def _overview(result: StoredResult) -> dict[str, Any]:
    value = result.snapshot.get("overview")
    return value if isinstance(value, dict) else {}


def _scores(result: StoredResult) -> dict[str, int]:
    kit = result.snapshot.get("unboxing_kit")
    if not isinstance(kit, dict):
        return {}
    value = kit.get("axis_scores")
    if not isinstance(value, dict):
        return {}
    return {key: score for key, score in value.items() if isinstance(score, int)}


def _mbti(result: StoredResult) -> str | None:
    profile = result.snapshot.get("compatibility_profile")
    if not isinstance(profile, dict):
        return None
    mbti = profile.get("mbti")
    return mbti if isinstance(mbti, str) else None


def _in_range(value: datetime, start: datetime | None, end: datetime | None) -> bool:
    aware = _aware(value)
    return (start is None or aware >= start) and (end is None or aware < end)


def seoul_date_range(
    date_from: date | None,
    date_to: date | None,
) -> tuple[datetime | None, datetime | None]:
    start = datetime.combine(date_from, time.min, SEOUL).astimezone(UTC) if date_from else None
    end = (
        datetime.combine(date_to + timedelta(days=1), time.min, SEOUL).astimezone(UTC)
        if date_to
        else None
    )
    return start, end


def filter_results(
    results: list[StoredResult],
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    result_code: str | None = None,
    nickname: str | None = None,
    mbti: str | None = None,
    character_id: str | None = None,
    tag: str | None = None,
    assessment_version: str | None = None,
    content_version: str | None = None,
) -> list[StoredResult]:
    start, end = seoul_date_range(date_from, date_to)
    filtered = []
    for result in results:
        overview = _overview(result)
        tags = overview.get("tags", [])
        if not _in_range(result.created_at, start, end):
            continue
        if result_code and result.result_code != result_code:
            continue
        if nickname and nickname.casefold() not in (_nickname(result) or "").casefold():
            continue
        if mbti and _mbti(result) != mbti:
            continue
        if character_id and overview.get("character_id") != character_id:
            continue
        if tag and (
            (not isinstance(tags, list) and not isinstance(tags, tuple)) or tag not in tags
        ):
            continue
        if assessment_version and result.assessment_version != assessment_version:
            continue
        if content_version and result.content_version != content_version:
            continue
        filtered.append(result)
    return filtered


def filter_usage_events(
    events: list[StoredUsageEvent],
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[StoredUsageEvent]:
    start, end = seoul_date_range(date_from, date_to)
    return [event for event in events if _in_range(event.occurred_at, start, end)]


def filter_admin_payments(
    payments: list[StoredAdminPayment],
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    order_id: str | None = None,
    user_id: int | None = None,
    status: str | None = None,
    product_code: str | None = None,
    include_test_accounts: bool = False,
) -> list[StoredAdminPayment]:
    start, end = seoul_date_range(date_from, date_to)
    return [
        payment
        for payment in payments
        if _in_range(payment.created_at, start, end)
        and (order_id is None or order_id.casefold() in payment.order_id.casefold())
        and (include_test_accounts or payment.user_id not in ADMIN_EXCLUDED_USER_IDS)
        and (user_id is None or payment.user_id == user_id)
        and (status is None or payment.status == status)
        and (product_code is None or payment.product_code == product_code)
    ]


def filter_admin_users(
    users: list[StoredAdminUser],
    *,
    user_id: int | None = None,
    include_test_accounts: bool = False,
) -> list[StoredAdminUser]:
    return [
        user
        for user in users
        if (include_test_accounts or user.user_id not in ADMIN_EXCLUDED_USER_IDS)
        and (user_id is None or user.user_id == user_id)
    ]


def filter_admin_paid_reports(
    reports: list[StoredAdminPaidReport],
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    report_code: str | None = None,
    product_code: str | None = None,
    user_id: int | None = None,
    include_test_accounts: bool = False,
) -> list[StoredAdminPaidReport]:
    start, end = seoul_date_range(date_from, date_to)
    return [
        report
        for report in reports
        if _in_range(report.created_at, start, end)
        and (product_code is None or report.product_code == product_code)
        and (
            not report_code
            or any(
                report_code.casefold() in value.casefold()
                for value in (
                    report.report_code,
                    report.mine_result_code,
                    report.partner_result_code or "",
                    *report.order_ids,
                )
            )
        )
        and (
            include_test_accounts
            or not report.user_ids
            or any(owner not in ADMIN_EXCLUDED_USER_IDS for owner in report.user_ids)
        )
        and (user_id is None or user_id in report.user_ids)
    ]


def result_summary(
    result: StoredResult,
    *,
    view_count: int,
    compatibility_count: int,
) -> dict[str, Any]:
    overview = _overview(result)
    tags = overview.get("tags")
    return {
        "created_at": _aware(result.created_at),
        "result_code": result.result_code,
        "nickname": _nickname(result) or "-",
        "mbti": _mbti(result),
        "result_name": overview.get("result_name"),
        "character_id": overview.get("character_id"),
        "tags": list(tags) if isinstance(tags, (list, tuple)) else [],
        "axis_scores": _scores(result),
        "assessment_version": result.assessment_version,
        "content_version": result.content_version,
        "view_count": view_count,
        "compatibility_count": compatibility_count,
    }


def usage_counts(events: list[StoredUsageEvent]) -> tuple[Counter[str], Counter[str]]:
    views: Counter[str] = Counter()
    compatibility: Counter[str] = Counter()
    for event in events:
        if event.event_name == "result_viewed":
            views[event.result_code] += 1
    for first, second in _unique_compatibility_pairs(events):
        compatibility[first] += 1
        if second != first:
            compatibility[second] += 1
    return views, compatibility


def _compatibility_pair(event: StoredUsageEvent) -> tuple[str, str] | None:
    if event.event_name != "compatibility_completed" or event.related_result_code is None:
        return None
    first, second = sorted((event.result_code, event.related_result_code))
    return first, second


def _unique_compatibility_pairs(
    events: Iterable[StoredUsageEvent],
) -> set[tuple[str, str]]:
    return {pair for event in events if (pair := _compatibility_pair(event)) is not None}


def _latest_compatibility_events_by_pair(
    events: Iterable[StoredUsageEvent],
) -> dict[tuple[str, str], StoredUsageEvent]:
    latest: dict[tuple[str, str], StoredUsageEvent] = {}
    for event in events:
        pair = _compatibility_pair(event)
        if pair is None:
            continue
        current = latest.get(pair)
        if current is None or _aware(event.occurred_at) > _aware(current.occurred_at):
            latest[pair] = event
    return latest


def distribution(
    values: Sequence[str | None],
    limit: int | None = None,
    *,
    denominator: int | None = None,
) -> list[dict[str, Any]]:
    counter = Counter(value or "알 수 없음" for value in values)
    total = denominator if denominator is not None else sum(counter.values())
    items = counter.most_common(limit)
    return [
        {"key": key, "count": count, "ratio": round(count / total * 100, 1) if total else 0.0}
        for key, count in items
    ]


def build_result_analytics(results: list[StoredResult]) -> dict[str, Any]:
    overviews = [_overview(result) for result in results]
    tag_values = [
        str(tag)
        for overview in overviews
        for tag in overview.get("tags", [])
        if isinstance(tag, str)
    ]
    axes: dict[str, Any] = {}
    for key in AXIS_KEYS:
        values = [scores[key] for result in results if key in (scores := _scores(result))]
        band_counts = {
            label: sum(low <= value <= high for value in values) for low, high, label in BANDS
        }
        axes[key] = {
            "average": round(sum(values) / len(values), 1) if values else None,
            "median": median(values) if values else None,
            "bands": band_counts,
        }
    return {
        "total_results": len(results),
        "mbti": distribution([_mbti(result) for result in results]),
        "characters": distribution(
            [
                str(overview.get("character_id")) if overview.get("character_id") else None
                for overview in overviews
            ]
        ),
        "result_names": distribution(
            [
                str(overview.get("result_name")) if overview.get("result_name") else None
                for overview in overviews
            ]
        ),
        "tags": distribution(tag_values, denominator=len(results)),
        "assessment_versions": distribution([result.assessment_version for result in results]),
        "content_versions": distribution([result.content_version for result in results]),
        "axes": axes,
    }


def build_compatibility_analytics(
    results: list[StoredResult],
    events: list[StoredUsageEvent],
    *,
    tracking_started_at: datetime | None,
) -> dict[str, Any]:
    result_by_code = {result.result_code: result for result in results}
    compatibility_events = [
        event
        for event in events
        if event.event_name == "compatibility_completed" and event.result_code in result_by_code
    ]
    latest_pair_events = list(_latest_compatibility_events_by_pair(compatibility_events).values())
    view_events = [
        event
        for event in events
        if event.event_name == "result_viewed" and event.result_code in result_by_code
    ]
    tracking_start = _aware(tracking_started_at) if tracking_started_at else None
    all_codes = set(result_by_code)
    eligible_codes = {
        result.result_code
        for result in results
        if tracking_start is not None and _aware(result.created_at) >= tracking_start
    }
    experienced_codes = {
        event.result_code for event in compatibility_events if event.result_code in all_codes
    }
    viewed_codes = {event.result_code for event in view_events}
    scores = [
        event.compatibility_score
        for event in latest_pair_events
        if event.compatibility_score is not None
    ]
    score_bands = {
        "0~24": sum(0 <= score <= 24 for score in scores),
        "25~49": sum(25 <= score <= 49 for score in scores),
        "50~74": sum(50 <= score <= 74 for score in scores),
        "75~100": sum(75 <= score <= 100 for score in scores),
    }
    combinations: list[str] = []
    # 영역 분포는 저장된 점수가 아니라 현재 규칙으로 다시 계산한다. 규칙을 바꾼 뒤
    # 실제 쌍에서 어느 영역이 가장 높게 나오는지 바로 확인하기 위해서다.
    strongest_areas: list[str] = []
    area_scores: dict[str, list[int]] = {key: [] for key in DIMENSION_KEYS}
    for event in latest_pair_events:
        mine = result_by_code.get(event.result_code)
        friend = result_by_code.get(event.related_result_code or "")
        mine_mbti = _mbti(mine) if mine else None
        friend_mbti = _mbti(friend) if friend else None
        if mine_mbti and friend_mbti:
            combinations.append(" x ".join(sorted((mine_mbti, friend_mbti))))
        mine_inputs = _compatibility_inputs(mine) if mine else None
        friend_inputs = _compatibility_inputs(friend) if friend else None
        if mine_inputs is None or friend_inputs is None:
            continue
        pair_scores = score_profiles(*mine_inputs, *friend_inputs)
        strongest = strongest_dimensions(pair_scores)
        strongest_areas.append(
            AREA_LABELS[strongest[0]] if len(strongest) == 1 else TIED_AREA_LABEL
        )
        for key in DIMENSION_KEYS:
            area_scores[key].append(getattr(pair_scores, key))
    return {
        "tracking_started_at": tracking_start,
        "completed_count": len(latest_pair_events),
        "total_result_count": len(all_codes),
        "experienced_result_count": len(experienced_codes),
        "experience_ratio": (
            round(len(experienced_codes) / len(all_codes) * 100, 1) if all_codes else None
        ),
        "viewed_result_count": len(viewed_codes),
        "result_view_count": len(view_events),
        "viewed_result_ratio": (
            round(len(viewed_codes & eligible_codes) / len(eligible_codes) * 100, 1)
            if eligible_codes
            else None
        ),
        "average_per_experienced_result": (
            round(len(compatibility_events) / len({e.result_code for e in compatibility_events}), 1)
            if compatibility_events
            else None
        ),
        "average_score": round(sum(scores) / len(scores), 1) if scores else None,
        "score_bands": score_bands,
        "mbti_combinations": distribution(combinations),
        "versions": distribution([event.compatibility_version for event in latest_pair_events]),
        "strongest_areas": distribution(strongest_areas),
        "area_averages": {
            AREA_LABELS[key]: round(sum(values) / len(values), 1) if values else None
            for key, values in area_scores.items()
        },
    }


DASHBOARD_DEFAULT_DAYS = 7
DASHBOARD_MAX_DAYS = 366


class DashboardRangeError(ValueError):
    pass


def dashboard_date_range(
    date_from: date | None,
    date_to: date | None,
    *,
    now: datetime | None = None,
) -> tuple[date, date]:
    today = _aware(now or datetime.now(UTC)).astimezone(SEOUL).date()
    end = date_to or today
    start = date_from or end - timedelta(days=DASHBOARD_DEFAULT_DAYS - 1)
    if start > end:
        raise DashboardRangeError("시작일이 종료일보다 늦습니다.")
    if (end - start).days + 1 > DASHBOARD_MAX_DAYS:
        raise DashboardRangeError(f"기간은 최대 {DASHBOARD_MAX_DAYS}일까지 조회할 수 있습니다.")
    return start, end


def _seoul_day(value: datetime) -> date:
    return _aware(value).astimezone(SEOUL).date()


def _ratio(part: int, total: int) -> float | None:
    return round(part / total * 100, 1) if total else None


class _ProductFunnel:
    """클릭일 기준 전환과 승인일 기준 주문·매출을 분리한다."""

    def __init__(
        self,
        product: str,
        events: list[StoredUsageEvent],
        payments: list[StoredAdminPayment],
        excluded: set[str],
    ) -> None:
        personal = product == PERSONAL_REPORT_PRODUCT_CODE
        event_name = "personal_purchase_clicked" if personal else "report_purchase_clicked"
        self.clicks: dict[date, set[str]] = defaultdict(set)
        self.converted: dict[date, set[str]] = defaultdict(set)
        self.orders: Counter[date] = Counter()
        self.revenue: Counter[date] = Counter()
        self.first_day = date(2026, 12, 28) if personal else date(2026, 12, 11)
        approvals: dict[tuple[str, str | None], datetime] = {}
        for payment in payments:
            if (
                payment.product_code != product
                or payment.user_id in ADMIN_EXCLUDED_USER_IDS
                or payment.status != "APPROVED"
                or payment.approved_at is None
            ):
                continue
            day = _seoul_day(payment.approved_at)
            self.orders[day] += 1
            self.revenue[day] += payment.amount
            mine = payment.product_payload.get("mine_result_code")
            friend = payment.product_payload.get("partner_result_code")
            if not isinstance(mine, str) or (not personal and not isinstance(friend, str)):
                continue
            key = (mine, None if personal else friend)
            approved = _aware(payment.approved_at)
            approvals[key] = max(approved, approvals.get(key, approved))
        for event in events:
            if event.event_name != event_name:
                continue
            day = _seoul_day(event.occurred_at)
            if day < self.first_day:
                if personal:
                    continue
                # 케미는 기준일보다 이른 실제 클릭 기록도 기존처럼 집계한다.
                self.first_day = day
            if event.result_code in excluded:
                continue
            self.clicks[day].add(event.result_code)
            approval = approvals.get((event.result_code, event.related_result_code))
            if approval and approval >= _aware(event.occurred_at):
                self.converted[day].add(event.result_code)

    def metrics(self, days: list[date]) -> dict[str, Any]:
        covered = days[-1] >= self.first_day
        clicks = len({code for day in days for code in self.clicks[day]})
        converted = len({code for day in days for code in self.converted[day]})
        return {
            "clicks_from": max(days[0], self.first_day) if covered else None,
            "purchase_clicks": clicks if covered else None,
            "converted_results": converted if covered else None,
            "payment_rate": _ratio(converted, clicks) if covered else None,
            "paid_orders": sum(self.orders[day] for day in days),
            "revenue_krw": sum(self.revenue[day] for day in days),
        }


def _period_metrics(
    start: date,
    new_codes: set[str],
    compatibility_events: list[StoredUsageEvent],
    view_count: int,
    converted_codes: set[str],
    personal: dict[str, Any],
    compatibility: dict[str, Any],
) -> dict[str, Any]:
    pairs = _unique_compatibility_pairs(compatibility_events)
    converted = len(new_codes & converted_codes)
    products = (personal, compatibility)
    clicks = sum(p["purchase_clicks"] or 0 for p in products)
    complete = all(p["clicks_from"] == start for p in products)
    paid = sum(p["converted_results"] or 0 for p in products)
    return {
        "new_results": len(new_codes),
        "converted_results": converted,
        "conversion_rate": _ratio(converted, len(new_codes)),
        "compatibility_people": len({code for pair in pairs for code in pair}),
        "compatibility_pairs": len(pairs),
        "result_views": view_count,
        "personal": personal,
        "compatibility": compatibility,
        "purchase_clicks": clicks,
        "paid_orders": sum(p["paid_orders"] for p in products),
        "payment_rate": _ratio(paid, clicks) if complete else None,
    }


def build_dashboard(
    results: list[StoredResult],
    events: list[StoredUsageEvent],
    payments: list[StoredAdminPayment],
    *,
    date_from: date,
    date_to: date,
) -> dict[str, Any]:
    """Period dashboard.

    `converted_results` counts results created in the period that have appeared on either side
    of any compatibility up to now, regardless of when that compatibility happened.
    """
    compatibility_events = [
        event
        for event in events
        if event.event_name == "compatibility_completed" and event.related_result_code is not None
    ]
    converted_codes = {
        code for pair in _unique_compatibility_pairs(compatibility_events) for code in pair
    }
    days = [date_from + timedelta(days=offset) for offset in range((date_to - date_from).days + 1)]
    new_codes_by_day: dict[date, set[str]] = {day: set() for day in days}
    period_results: list[StoredResult] = []
    for result in results:
        day = _seoul_day(result.created_at)
        if day in new_codes_by_day:
            new_codes_by_day[day].add(result.result_code)
            period_results.append(result)
    compatibility_by_day: dict[date, list[StoredUsageEvent]] = {day: [] for day in days}
    for event in compatibility_events:
        day = _seoul_day(event.occurred_at)
        if day in compatibility_by_day:
            compatibility_by_day[day].append(event)
    views_by_day: Counter[date] = Counter(
        _seoul_day(event.occurred_at) for event in events if event.event_name == "result_viewed"
    )
    excluded = {r.result_code for r in results if r.user_id in ADMIN_EXCLUDED_USER_IDS}
    personal = _ProductFunnel(PERSONAL_REPORT_PRODUCT_CODE, events, payments, excluded)
    compatibility = _ProductFunnel(ROMANTIC_REPORT_PRODUCT_CODE, events, payments, excluded)
    daily = [
        {
            "date": day,
            **_period_metrics(
                day,
                new_codes_by_day[day],
                compatibility_by_day[day],
                views_by_day[day],
                converted_codes,
                personal.metrics([day]),
                compatibility.metrics([day]),
            ),
        }
        for day in days
    ]
    period_compatibility = [event for day in days for event in compatibility_by_day[day]]
    summary = _period_metrics(
        date_from,
        {result.result_code for result in period_results},
        period_compatibility,
        sum(views_by_day[day] for day in days),
        converted_codes,
        personal.metrics(days),
        compatibility.metrics(days),
    )
    result_by_code = {result.result_code: result for result in results}
    combinations: list[str] = []
    for first, second in _unique_compatibility_pairs(period_compatibility):
        mbtis = [
            _mbti(found) if (found := result_by_code.get(code)) else None
            for code in (first, second)
        ]
        if mbtis[0] and mbtis[1]:
            combinations.append(" x ".join(sorted((mbtis[0], mbtis[1]))))
    result_analytics = build_result_analytics(period_results)
    return {
        "date_from": date_from,
        "date_to": date_to,
        "total_results": len(results),
        "summary": summary,
        "daily": daily,
        "top_mbti": result_analytics["mbti"][:5],
        "top_characters": result_analytics["characters"][:5],
        "top_tags": result_analytics["tags"][:5],
        "top_compatibility_pairs": distribution(combinations, 5),
    }
