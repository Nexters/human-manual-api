import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from pakit.domain.assessment_submission import (
    AssessmentSubmission,
    AxisScoresData,
    CompatibilityProfileData,
)
from pakit.services.compatibility_ranking_service import (
    CompatibilityRankingNotFoundError,
    get_compatibility_ranking,
)
from pakit.services.usage_event_repository import StoredCompatibilityEvent


class FakeResultRepository:
    def __init__(self, results: dict[str, Any]) -> None:
        self.results = results

    async def get(self, result_code: str) -> Any | None:
        return self.results.get(result_code)

    async def save(
        self,
        result: Any,
        *,
        submission: AssessmentSubmission,
        content_version: str,
        user_id: int | None = None,
    ) -> None:
        self.results[result.result_code] = result

    async def count(self) -> int:
        return len(self.results)


class FakeUsageRepository:
    def __init__(self, events: list[StoredCompatibilityEvent]) -> None:
        self.events = events

    async def list_compatibility_events(
        self,
        result_code: str,
    ) -> list[StoredCompatibilityEvent]:
        return self.events

    async def record(self, **event: Any) -> None:
        return None


def _result(
    nickname: str,
    *,
    attachment: int | None = None,
    expression: int = 50,
    conflict: str = "hint_and_wait",
) -> SimpleNamespace:
    """attachment 를 주면 궁합 프로필이 있는 결과, 없으면 궁합 기능 이전 결과다."""
    profile = (
        None
        if attachment is None
        else CompatibilityProfileData(
            version="2026-08-19.1",
            mbti="ENFP",
            relationship_role="mood_maker",
            motivation="fun",
            support_preference="listen_to_me",
            conflict_style=conflict,
            affection_style="express_with_actions",
        )
    )
    return SimpleNamespace(
        compatibility_profile=profile,
        unboxing_kit=SimpleNamespace(
            axis_scores=AxisScoresData(
                attachment=50 if attachment is None else attachment,
                expression=expression,
                routine=50,
                egen=50,
            )
        ),
        participant=SimpleNamespace(nickname=nickname),
        overview=SimpleNamespace(
            result_name=f"테스트용 {nickname}",
            noun="팽이",
            character_id="spinning_top",
            image_url="/assets/characters/spinning_top.png",
        ),
    )


def _event(
    mine: str,
    friend: str,
    score: int,
    occurred_at: datetime,
) -> StoredCompatibilityEvent:
    return StoredCompatibilityEvent(mine, friend, score, "rules-v1", occurred_at)


def test_deduplicates_by_latest_event_and_uses_competition_ranks() -> None:
    async def run() -> None:
        now = datetime(2026, 8, 27, tzinfo=UTC)
        results = {
            "MINE0001": _result("나"),
            "FRIEND01": _result("첫째"),
            "FRIEND02": _result("둘째"),
            "FRIEND03": _result("셋째"),
        }
        events = [
            _event("MINE0001", "MINE0001", 100, now + timedelta(minutes=4)),
            _event("MINE0001", "FRIEND01", 100, now),
            _event("MINE0001", "FRIEND01", 80, now + timedelta(minutes=3)),
            _event("FRIEND02", "MINE0001", 80, now + timedelta(minutes=2)),
            _event("MINE0001", "FRIEND03", 0, now + timedelta(minutes=1)),
        ]

        ranking = await get_compatibility_ranking(
            "MINE0001",
            FakeResultRepository(results),
            FakeUsageRepository(events),
        )

        assert ranking.total == 3
        assert [item.result_code for item in ranking.rankings] == [
            "FRIEND01",
            "FRIEND02",
            "FRIEND03",
        ]
        assert [item.score for item in ranking.rankings] == [80, 80, 0]
        assert [item.rank for item in ranking.rankings] == [1, 1, 3]

    asyncio.run(run())


def test_rejects_an_unknown_ranking_owner() -> None:
    async def run() -> None:
        with pytest.raises(CompatibilityRankingNotFoundError):
            await get_compatibility_ranking(
                "UNKNOWN1",
                FakeResultRepository({}),
                FakeUsageRepository([]),
            )

    asyncio.run(run())


def test_places_each_friend_in_the_area_they_match_best() -> None:
    async def run() -> None:
        now = datetime(2026, 12, 18, tzinfo=UTC)
        results = {
            # 같은 거리감·표현, 다른 서운함 방식 → 거리감 100, 노는 방식 100 → 동점은 거리감.
            "MINE0001": _result("나", attachment=50),
            "FRIEND01": _result("거리감", attachment=50, conflict="resolve_immediately"),
            # 거리감이 크게 다르면 노는 방식(100)이 가장 높다.
            "FRIEND02": _result("노는", attachment=0, conflict="resolve_immediately"),
            "FRIEND03": _result("이전 결과"),
        }
        events = [
            _event("MINE0001", "FRIEND01", 90, now),
            _event("MINE0001", "FRIEND02", 80, now),
            _event("MINE0001", "FRIEND03", 70, now),
        ]

        ranking = await get_compatibility_ranking(
            "MINE0001",
            FakeResultRepository(results),
            FakeUsageRepository(events),
        )

        assert [item.best_area for item in ranking.rankings] == ["distance", "pace", "distance"]
        assert ranking.rankings[0].headline == "한정판 환상의 장난감"
        assert ranking.rankings[0].preview == "설명 안 해도 알아들어요. 이런 조합 흔치 않습니다."
        assert ranking.rankings[1].headline == "호환성 좋은 장난감"
        assert ranking.rankings[1].preview == "달라도 잘 맞물려요. 서로 애쓸 일이 적은 사이."
        assert ranking.rankings[2].headline is None
        assert ranking.rankings[2].preview is None

    asyncio.run(run())


@pytest.mark.parametrize(
    ("axes", "expected"),
    [
        ((50, 50, 50, 50), "distance"),
        ((0, 49, 0, 49), "conflict"),
        ((0, 100, 51, 49), "care"),
        ((0, 100, 50, 0), "pace"),
    ],
)
def test_legacy_map_uses_closest_axis_in_both_directions(
    axes: tuple[int, int, int, int], expected: str
) -> None:
    async def run() -> None:
        old = _result("이전 결과")
        old.unboxing_kit.axis_scores = AxisScoresData(
            attachment=axes[0], expression=axes[1], routine=axes[2], egen=axes[3]
        )
        results = {"MINE0001": _result("나", attachment=50), "FRIEND01": old}
        events = [_event("MINE0001", "FRIEND01", 68, datetime.now(UTC))]
        for code in results:
            ranking = await get_compatibility_ranking(
                code, FakeResultRepository(results), FakeUsageRepository(events)
            )
            assert ranking.rankings[0].best_area == expected
            assert ranking.rankings[0].score == 68

    asyncio.run(run())
