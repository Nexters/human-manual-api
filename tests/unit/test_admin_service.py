from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from pakit.services.admin_repository import (
    StoredAdminPaidReport,
    StoredAdminPayment,
    StoredAdminUser,
    StoredResult,
    StoredUsageEvent,
)
from pakit.services.admin_service import (
    DashboardRangeError,
    build_compatibility_analytics,
    build_dashboard,
    build_result_analytics,
    dashboard_date_range,
    filter_admin_paid_reports,
    filter_admin_payments,
    filter_admin_users,
    filter_results,
    usage_counts,
)


def _result(code: str, mbti: str, created_at: datetime, nickname: str = "해서니") -> StoredResult:
    return StoredResult(
        result_code=code,
        assessment_version="questions-v1",
        content_version="content-v1",
        created_at=created_at,
        snapshot={
            "participant": {"nickname": nickname},
            "overview": {
                "result_name": "팽이 지은",
                "character_id": "spinning_top",
                "tags": ["장난꾸러기", "도파민 MAX", "혼자서도 잘 놀아요"],
            },
            "unboxing_kit": {
                "axis_scores": {
                    "attachment": 25,
                    "expression": 75,
                    "routine": 10,
                    "egen": 50,
                }
            },
            "compatibility_profile": {"mbti": mbti},
        },
    )


def _event(
    name: str,
    code: str,
    occurred_at: datetime,
    *,
    friend: str | None = None,
    score: int | None = None,
) -> StoredUsageEvent:
    return StoredUsageEvent(
        event_name=name,  # type: ignore[arg-type]
        result_code=code,
        related_result_code=friend,
        compatibility_score=score,
        compatibility_version="rules-v1" if score is not None else None,
        occurred_at=occurred_at,
    )


def test_calculates_result_code_based_compatibility_analytics() -> None:
    started_at = datetime(2026, 8, 20, tzinfo=UTC)
    results = [
        _result("RESULT01", "ENTP", started_at),
        _result("RESULT02", "INTJ", started_at + timedelta(minutes=1)),
    ]
    events = [
        _event("result_viewed", "RESULT01", started_at + timedelta(hours=1)),
        _event(
            "compatibility_completed",
            "RESULT01",
            started_at + timedelta(hours=2),
            friend="RESULT02",
            score=80,
        ),
        _event(
            "compatibility_completed",
            "RESULT01",
            started_at + timedelta(hours=3),
            friend="RESULT02",
            score=90,
        ),
        _event(
            "compatibility_completed",
            "RESULT02",
            started_at + timedelta(hours=1),
            friend="RESULT01",
            score=40,
        ),
        _event("result_viewed", "RESULT02", started_at + timedelta(hours=2)),
    ]

    analytics = build_compatibility_analytics(results, events, tracking_started_at=started_at)

    assert analytics["completed_count"] == 1
    assert analytics["total_result_count"] == 2
    assert analytics["experienced_result_count"] == 2
    assert analytics["experience_ratio"] == 100.0
    assert analytics["viewed_result_count"] == 2
    assert analytics["result_view_count"] == 2
    assert analytics["viewed_result_ratio"] == 100.0
    assert analytics["average_per_experienced_result"] == 1.5
    assert analytics["average_score"] == 90.0
    assert analytics["score_bands"] == {
        "0~24": 0,
        "25~49": 0,
        "50~74": 0,
        "75~100": 1,
    }
    assert analytics["mbti_combinations"][0] == {
        "key": "ENTP x INTJ",
        "count": 1,
        "ratio": 100.0,
    }
    assert analytics["versions"] == [{"key": "rules-v1", "count": 1, "ratio": 100.0}]


def _profiled_result(
    code: str,
    *,
    attachment: int,
    expression: int,
    routine: int,
    conflict: str,
) -> StoredResult:
    result = _result(code, "ENTP", datetime(2026, 12, 18, tzinfo=UTC))
    snapshot = {
        **result.snapshot,
        "unboxing_kit": {
            "axis_scores": {
                "attachment": attachment,
                "expression": expression,
                "routine": routine,
                "egen": 50,
            }
        },
        "compatibility_profile": {
            "version": "2026-08-19.1",
            "mbti": "ENTP",
            "relationship_role": "guide",
            "motivation": "fun",
            "support_preference": "listen_to_me",
            "conflict_style": conflict,
            "affection_style": "express_with_words",
        },
    }
    return StoredResult(
        result_code=result.result_code,
        assessment_version=result.assessment_version,
        content_version=result.content_version,
        snapshot=snapshot,
        created_at=result.created_at,
    )


def test_recalculates_the_strongest_area_of_each_pair_with_current_rules() -> None:
    at = datetime(2026, 12, 18, tzinfo=UTC)
    results = [
        # 연락·표현·루틴은 정반대지만, 둘 다 들어주길 바라고 말로 표현해 마음만 100점이다.
        _profiled_result(
            "RESULT01", attachment=0, expression=100, routine=0, conflict="resolve_immediately"
        ),
        _profiled_result(
            "RESULT02", attachment=100, expression=0, routine=100, conflict="hint_and_wait"
        ),
        # 같은 사람끼리는 네 영역이 모두 100점이라 동점이다.
        _profiled_result(
            "RESULT03", attachment=0, expression=100, routine=0, conflict="resolve_immediately"
        ),
        # 궁합 기능 이전 결과는 다시 계산할 수 없어 영역 통계에서 뺀다.
        _result("LEGACY01", "INTJ", at),
    ]
    events = [
        _event("compatibility_completed", "RESULT01", at, friend="RESULT02", score=40),
        _event("compatibility_completed", "RESULT01", at, friend="RESULT03", score=100),
        _event("compatibility_completed", "RESULT02", at, friend="LEGACY01", score=70),
    ]

    analytics = build_compatibility_analytics(results, events, tracking_started_at=None)

    assert analytics["completed_count"] == 3
    assert analytics["strongest_areas"] == [
        {"key": "마음", "count": 1, "ratio": 50.0},
        {"key": "동점", "count": 1, "ratio": 50.0},
    ]
    assert analytics["area_averages"] == {
        "거리감": 50.0,
        "서운함": 61.0,
        "마음": 100.0,
        "노는 방식": 60.0,
    }


def test_uses_all_results_for_experience_ratio_without_tracking_start() -> None:
    now = datetime(2026, 8, 20, tzinfo=UTC)
    analytics = build_compatibility_analytics(
        [_result("RESULT01", "ENTP", now)],
        [_event("compatibility_completed", "RESULT01", now, score=70)],
        tracking_started_at=None,
    )

    assert analytics["experience_ratio"] == 100.0
    assert analytics["total_result_count"] == 1
    assert analytics["experienced_result_count"] == 1
    assert analytics["tracking_started_at"] is None


UNTRACKED = {
    "clicks_from": None,
    "purchase_clicks": None,
    "converted_results": None,
    "payment_rate": None,
    "paid_orders": 0,
    "revenue_krw": 0,
}


def test_dashboard_uses_seoul_calendar_day_boundary() -> None:
    results = [
        _result("RESULT01", "ENTP", datetime(2026, 8, 20, 14, 59, tzinfo=UTC)),  # 08-20 23:59 KST
        _result("RESULT02", "INTJ", datetime(2026, 8, 20, 15, 0, tzinfo=UTC)),  # 08-21 00:00 KST
    ]

    dashboard = build_dashboard(
        results, [], [], date_from=date(2026, 8, 21), date_to=date(2026, 8, 21)
    )

    assert dashboard["summary"]["new_results"] == 1
    assert dashboard["daily"] == [
        {
            "date": date(2026, 8, 21),
            "new_results": 1,
            "converted_results": 0,
            "conversion_rate": 0.0,
            "compatibility_people": 0,
            "compatibility_pairs": 0,
            "result_views": 0,
            "personal": UNTRACKED,
            "compatibility": UNTRACKED,
            "purchase_clicks": 0,
            "paid_orders": 0,
            "payment_rate": None,
        }
    ]
    assert dashboard["total_results"] == 2


def test_dashboard_counts_conversion_people_and_unique_pairs() -> None:
    day1 = datetime(2026, 12, 8, 3, 0, tzinfo=UTC)  # 12-08 KST
    day2 = day1 + timedelta(days=1)
    day3 = day1 + timedelta(days=2)
    results = [
        _result("OLD00001", "ISTJ", day1 - timedelta(days=30)),
        _result("RESULT01", "ENTP", day1),
        _result("RESULT02", "INTJ", day1),
        _result("RESULT03", "ENFP", day1),
        _result("RESULT04", "ISFP", day2),
    ]
    events = [
        # RESULT01 sees three friends: three pairs, four people.
        _event("compatibility_completed", "RESULT01", day1, friend="RESULT02"),
        _event("compatibility_completed", "RESULT02", day1, friend="RESULT01"),
        _event("compatibility_completed", "RESULT01", day1, friend="RESULT02"),
        _event("compatibility_completed", "RESULT01", day1, friend="OLD00001"),
        # RESULT03 only appears as the friend, on a later day.
        _event("compatibility_completed", "OLD00001", day3, friend="RESULT03"),
        # The same pair reopened on another day.
        _event("compatibility_completed", "RESULT02", day3, friend="RESULT01"),
        _event("result_viewed", "RESULT01", day1),
        _event("result_viewed", "RESULT04", day2),
        # Outside the period.
        _event("compatibility_completed", "RESULT04", day3 + timedelta(days=1), friend="RESULT01"),
    ]

    dashboard = build_dashboard(
        results, events, [], date_from=date(2026, 12, 8), date_to=date(2026, 12, 10)
    )

    by_day = {item["date"].day: item for item in dashboard["daily"]}
    assert by_day[8]["new_results"] == 3
    assert by_day[8]["converted_results"] == 3
    assert by_day[8]["conversion_rate"] == 100.0
    assert by_day[8]["compatibility_people"] == 3
    assert by_day[8]["compatibility_pairs"] == 2
    assert by_day[8]["result_views"] == 1
    # RESULT04's compatibility happened after the period but still counts as conversion.
    assert by_day[9]["converted_results"] == 1
    assert by_day[10]["compatibility_people"] == 4
    assert by_day[10]["compatibility_pairs"] == 2
    assert dashboard["summary"] == {
        "new_results": 4,
        "converted_results": 4,
        "conversion_rate": 100.0,
        "compatibility_people": 4,
        "compatibility_pairs": 3,
        "result_views": 2,
        "personal": UNTRACKED,
        "compatibility": UNTRACKED,
        "purchase_clicks": 0,
        "paid_orders": 0,
        "payment_rate": None,
    }
    assert {item["key"] for item in dashboard["top_compatibility_pairs"]} == {
        "ENTP x INTJ",
        "ENTP x ISTJ",
        "ENFP x ISTJ",
    }


def test_dashboard_conversion_rate_is_none_without_new_results() -> None:
    dashboard = build_dashboard([], [], [], date_from=date(2026, 12, 8), date_to=date(2026, 12, 9))

    assert dashboard["summary"]["conversion_rate"] is None
    assert len(dashboard["daily"]) == 2


def test_dashboard_date_range_defaults_and_validation() -> None:
    now = datetime(2026, 12, 10, 15, 30, tzinfo=UTC)  # 12-11 00:30 KST

    assert dashboard_date_range(None, None, now=now) == (date(2026, 12, 5), date(2026, 12, 11))
    assert dashboard_date_range(date(2026, 12, 8), None, now=now) == (
        date(2026, 12, 8),
        date(2026, 12, 11),
    )
    assert dashboard_date_range(date(2025, 12, 11), date(2026, 12, 11)) == (
        date(2025, 12, 11),
        date(2026, 12, 11),
    )
    with pytest.raises(DashboardRangeError):
        dashboard_date_range(date(2026, 12, 10), date(2026, 12, 9))
    with pytest.raises(DashboardRangeError):
        dashboard_date_range(date(2025, 12, 10), date(2026, 12, 11))


def test_usage_counts_unique_partners_for_both_results_in_each_pair() -> None:
    now = datetime(2026, 8, 20, tzinfo=UTC)
    events = [
        _event("result_viewed", "RESULT01", now),
        _event("result_viewed", "RESULT01", now + timedelta(minutes=1)),
        _event("compatibility_completed", "RESULT01", now, friend="RESULT02"),
        _event("compatibility_completed", "RESULT01", now, friend="RESULT02"),
        _event("compatibility_completed", "RESULT02", now, friend="RESULT01"),
        _event("compatibility_completed", "RESULT01", now, friend="RESULT03"),
    ]

    views, compatibility = usage_counts(events)

    assert views == {"RESULT01": 2}
    assert compatibility == {"RESULT01": 2, "RESULT02": 1, "RESULT03": 1}


def test_filters_results_by_nickname_and_mbti() -> None:
    now = datetime(2026, 8, 20, tzinfo=UTC)
    results = [
        _result("RESULT01", "ENTP", now, "해서니"),
        _result("RESULT02", "INTJ", now, "선우"),
    ]

    assert [result.result_code for result in filter_results(results, nickname="해서")] == [
        "RESULT01"
    ]
    assert [result.result_code for result in filter_results(results, mbti="INTJ")] == ["RESULT02"]


def test_keyword_ratio_is_the_share_of_results_with_that_keyword() -> None:
    now = datetime(2026, 8, 20, tzinfo=UTC)

    analytics = build_result_analytics(
        [_result("RESULT01", "ENTP", now), _result("RESULT02", "INTJ", now)]
    )

    assert analytics["tags"][0] == {
        "key": "장난꾸러기",
        "count": 2,
        "ratio": 100.0,
    }


OPERATOR_USER_ID = 1


def _payment(
    user_id: int,
    approved_at: datetime | None = None,
    status: str = "APPROVED",
) -> StoredAdminPayment:
    return StoredAdminPayment(
        order_id=f"order_{user_id:016d}",
        user_id=user_id,
        product_code="romantic-report-v1",
        product_name="Pakit 연인 관계 설명서",
        product_payload={},
        amount=990,
        currency="KRW",
        status=status,
        kakaopay_tid=None,
        kakaopay_aid=None,
        payment_method_type=None,
        report_code=None,
        created_at=datetime(2026, 12, 9, 7, 40, tzinfo=UTC),
        approved_at=approved_at,
    )


def _admin_user(user_id: int) -> StoredAdminUser:
    return StoredAdminUser(
        user_id=user_id,
        created_at=datetime(2026, 12, 9, 7, 40, tzinfo=UTC),
        last_logged_in_at=datetime(2026, 12, 9, 7, 40, tzinfo=UTC),
        result_codes=(),
        order_ids=(),
        report_codes=(),
        approved_payment_count=0,
        total_paid_amount=0,
    )


def _paid_report(*user_ids: int) -> StoredAdminPaidReport:
    return StoredAdminPaidReport(
        report_code=f"report{user_ids[0]:02d}",
        order_ids=(),
        user_ids=user_ids,
        mine_result_code="c4xVtFXr",
        partner_result_code="wvhTx_5r",
        mine_gender="female",
        partner_gender="male",
        prompt_version="romantic-prompt-2026-10-08.4",
        profile_version="romantic-profile-2026-09-11.10",
        model="gpt-5.6-terra",
        input_snapshot={},
        content="",
        provider_response_id=None,
        input_tokens=None,
        output_tokens=None,
        created_at=datetime(2026, 12, 9, 7, 40, tzinfo=UTC),
    )


def test_hides_operator_test_account_from_admin_payments() -> None:
    payments = filter_admin_payments([_payment(OPERATOR_USER_ID), _payment(56)])

    assert [payment.user_id for payment in payments] == [56]


def test_hides_operator_test_account_even_when_filtered_by_that_id() -> None:
    payments = filter_admin_payments([_payment(OPERATOR_USER_ID)], user_id=OPERATOR_USER_ID)

    assert payments == []


def test_hides_operator_test_account_from_admin_users() -> None:
    users = filter_admin_users([_admin_user(OPERATOR_USER_ID), _admin_user(56)])

    assert [user.user_id for user in users] == [56]


def test_hides_paid_report_bought_only_by_the_operator() -> None:
    reports = filter_admin_paid_reports([_paid_report(OPERATOR_USER_ID), _paid_report(56)])

    assert [report.user_ids for report in reports] == [(56,)]


def test_keeps_paid_report_a_real_user_also_paid_for() -> None:
    reports = filter_admin_paid_reports([_paid_report(OPERATOR_USER_ID, 56)])

    assert [report.user_ids for report in reports] == [(OPERATOR_USER_ID, 56)]


def test_dashboard_carries_the_funnel_through_to_payment() -> None:
    made_at = datetime(2026, 12, 10, 3, 0, tzinfo=UTC)  # 12-10 KST
    results = [
        _result("RESULT01", "ENTP", made_at),
        _result("RESULT02", "INTJ", made_at),
    ]
    events = [
        _event("compatibility_completed", "RESULT01", made_at, friend="RESULT02", score=80),
        # 같은 사람이 여러 번 눌러도 한 명으로 센다.
        _event("report_purchase_clicked", "RESULT01", made_at, friend="RESULT02"),
        _event("report_purchase_clicked", "RESULT01", made_at, friend="RESULT02"),
        _event("report_purchase_clicked", "RESULT02", made_at, friend="RESULT01"),
    ]
    payments = [
        replace(
            _payment(56, approved_at=made_at),
            product_payload={"mine_result_code": "RESULT01", "partner_result_code": "RESULT02"},
        ),
        # 운영자 테스트 결제는 결제 완료에서 뺀다.
        _payment(OPERATOR_USER_ID, approved_at=made_at),
    ]

    dashboard = build_dashboard(
        results, events, payments, date_from=date(2026, 12, 10), date_to=date(2026, 12, 10)
    )

    summary = dashboard["summary"]
    assert summary["purchase_clicks"] == 2
    assert summary["paid_orders"] == 1
    assert summary["payment_rate"] is None
    assert summary["compatibility"]["payment_rate"] == 50.0
    assert dashboard["daily"][0]["purchase_clicks"] == 2
    assert dashboard["daily"][0]["paid_orders"] == 1


def test_dashboard_leaves_payment_rate_empty_without_purchase_clicks() -> None:
    dashboard = build_dashboard(
        [], [], [], date_from=date(2026, 12, 10), date_to=date(2026, 12, 10)
    )

    assert dashboard["summary"]["purchase_clicks"] == 0
    assert dashboard["summary"]["payment_rate"] is None


def test_dashboard_ignores_orders_that_stopped_before_approval() -> None:
    # 결제창까지 갔다가 떠난 주문은 READY로 남는다. 결제 완료로 세면 안 된다.
    payments = [_payment(80, status="READY"), _payment(56, status="CANCELED")]

    dashboard = build_dashboard(
        [], [], payments, date_from=date(2026, 12, 9), date_to=date(2026, 12, 9)
    )

    assert dashboard["summary"]["paid_orders"] == 0


def test_shows_the_operator_test_account_when_asked_to_include_it() -> None:
    payments = filter_admin_payments(
        [_payment(OPERATOR_USER_ID), _payment(56)], include_test_accounts=True
    )
    users = filter_admin_users(
        [_admin_user(OPERATOR_USER_ID), _admin_user(56)], include_test_accounts=True
    )
    reports = filter_admin_paid_reports(
        [_paid_report(OPERATOR_USER_ID), _paid_report(56)], include_test_accounts=True
    )

    assert [payment.user_id for payment in payments] == [OPERATOR_USER_ID, 56]
    assert [user.user_id for user in users] == [OPERATOR_USER_ID, 56]
    assert [report.user_ids for report in reports] == [(OPERATOR_USER_ID,), (56,)]


def test_including_test_accounts_still_honours_the_other_filters() -> None:
    payments = filter_admin_payments(
        [_payment(OPERATOR_USER_ID), _payment(56)],
        user_id=OPERATOR_USER_ID,
        include_test_accounts=True,
    )

    assert [payment.user_id for payment in payments] == [OPERATOR_USER_ID]


def test_personal_sales_do_not_convert_compatibility_clicks_before_tracking() -> None:
    now = datetime(2026, 12, 25, 3, tzinfo=UTC)
    events = [_event("report_purchase_clicked", "RESULT01", now, friend="RESULT02")]
    payment = replace(
        _payment(56, now),
        product_code="personal-report-v1",
        product_payload={"mine_result_code": "RESULT01"},
    )
    summary = build_dashboard([], events, [payment], date_from=now.date(), date_to=now.date())[
        "summary"
    ]
    assert summary["compatibility"]["payment_rate"] == 0
    assert summary["compatibility"]["paid_orders"] == 0
    assert summary["personal"] == {**UNTRACKED, "paid_orders": 1, "revenue_krw": 990}
    assert summary["payment_rate"] is None


def test_personal_tracking_starts_without_a_first_click() -> None:
    start = date(2026, 12, 28)
    dashboard = build_dashboard([], [], [], date_from=date(2026, 12, 27), date_to=start)

    empty = {**UNTRACKED, "clicks_from": start, "purchase_clicks": 0, "converted_results": 0}
    assert dashboard["daily"][0]["personal"] == UNTRACKED
    assert dashboard["daily"][1]["personal"] == empty
    assert dashboard["summary"]["personal"] == empty


def test_personal_tracking_counts_only_clicks_from_seoul_midnight() -> None:
    midnight = datetime(2026, 12, 27, 15, tzinfo=UTC)
    events = [
        _event("personal_purchase_clicked", "RESULT01", midnight - timedelta(seconds=1)),
        _event("personal_purchase_clicked", "RESULT02", midnight),
    ]
    dashboard = build_dashboard(
        [], events, [], date_from=date(2026, 12, 27), date_to=date(2026, 12, 29)
    )

    assert dashboard["daily"][0]["personal"] == UNTRACKED
    assert dashboard["daily"][1]["personal"]["purchase_clicks"] == 1
    assert dashboard["daily"][2]["personal"]["purchase_clicks"] == 0
    assert dashboard["summary"]["personal"]["purchase_clicks"] == 1


def test_dashboard_matches_product_pair_and_time_and_excludes_operator() -> None:
    start = datetime(2026, 12, 28, 14, 59, tzinfo=UTC)
    later = start + timedelta(minutes=1)
    operator = replace(_result("RESULT03", "ENTP", start), user_id=OPERATOR_USER_ID)
    events = [
        _event("personal_purchase_clicked", "RESULT01", start),
        _event("personal_purchase_clicked", "RESULT01", start),
        _event("personal_purchase_clicked", "RESULT02", later),
        _event("personal_purchase_clicked", "RESULT03", start),
        _event("report_purchase_clicked", "RESULT01", start, friend="RESULT02"),
    ]
    personal = replace(
        _payment(56, later),
        product_code="personal-report-v1",
        product_payload={"mine_result_code": "RESULT01"},
    )
    payments = [
        personal,
        replace(personal, user_id=OPERATOR_USER_ID),
        replace(personal, approved_at=start, product_payload={"mine_result_code": "RESULT02"}),
        replace(
            _payment(70, later),
            product_payload={"mine_result_code": "RESULT01", "partner_result_code": "RESULT04"},
        ),
    ]
    d = build_dashboard(
        [operator], events, payments, date_from=start.date(), date_to=date(2026, 12, 29)
    )
    assert d["summary"]["personal"] == {
        "clicks_from": start.date(),
        "purchase_clicks": 2,
        "converted_results": 1,
        "payment_rate": 50.0,
        "paid_orders": 2,
        "revenue_krw": 1980,
    }
    assert d["summary"]["compatibility"]["paid_orders"] == 1
    assert d["summary"]["compatibility"]["converted_results"] == 0
    assert d["daily"][0]["personal"]["converted_results"] == 1
    assert d["daily"][1]["personal"]["converted_results"] == 0
    assert d["daily"][1]["personal"]["paid_orders"] == 1

    partial = build_dashboard(
        [operator], events, payments, date_from=date(2026, 12, 27), date_to=date(2026, 12, 29)
    )
    assert partial["summary"]["payment_rate"] is None
    assert partial["summary"]["personal"]["clicks_from"] == start.date()
    assert partial["daily"][0]["personal"]["purchase_clicks"] is None
