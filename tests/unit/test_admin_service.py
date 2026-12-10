from datetime import UTC, date, datetime, timedelta

import pytest

from pakit.services.admin_repository import StoredResult, StoredUsageEvent
from pakit.services.admin_service import (
    DashboardRangeError,
    build_compatibility_analytics,
    build_dashboard,
    build_result_analytics,
    dashboard_date_range,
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


def test_dashboard_uses_seoul_calendar_day_boundary() -> None:
    results = [
        _result("RESULT01", "ENTP", datetime(2026, 8, 20, 14, 59, tzinfo=UTC)),  # 08-20 23:59 KST
        _result("RESULT02", "INTJ", datetime(2026, 8, 20, 15, 0, tzinfo=UTC)),  # 08-21 00:00 KST
    ]

    dashboard = build_dashboard(results, [], date_from=date(2026, 8, 21), date_to=date(2026, 8, 21))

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
        results, events, date_from=date(2026, 12, 8), date_to=date(2026, 12, 10)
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
    }
    assert {item["key"] for item in dashboard["top_compatibility_pairs"]} == {
        "ENTP x INTJ",
        "ENTP x ISTJ",
        "ENFP x ISTJ",
    }


def test_dashboard_conversion_rate_is_none_without_new_results() -> None:
    dashboard = build_dashboard([], [], date_from=date(2026, 12, 8), date_to=date(2026, 12, 9))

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
