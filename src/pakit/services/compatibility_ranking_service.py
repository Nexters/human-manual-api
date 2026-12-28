from dataclasses import dataclass
from datetime import datetime

from pakit.domain.assessment_submission import AxisScoresData
from pakit.services.compatibility_service import (
    DIMENSION_KEYS,
    CompatibilityUnavailableError,
    DimensionKey,
    calculate_scores,
    compatibility_headline,
    strongest_dimensions,
)
from pakit.services.result_repository import ResultRepository
from pakit.services.usage_event_repository import CompatibilityEventReader, StoredCompatibilityEvent


class CompatibilityRankingNotFoundError(LookupError):
    """랭킹의 기준이 되는 결과 코드가 존재하지 않습니다."""


@dataclass(frozen=True)
class CompatibilityRankingItemData:
    rank: int
    result_code: str
    nickname: str | None
    result_name: str
    noun: str
    character_id: str
    image_url: str
    score: int
    tested_at: datetime
    best_area: DimensionKey
    headline: str | None
    preview: str | None


@dataclass(frozen=True)
class CompatibilityRankingData:
    result_code: str
    total: int
    rankings: tuple[CompatibilityRankingItemData, ...]


def _legacy_area(left: AxisScoresData, right: AxisScoresData) -> DimensionKey:
    """궁합 프로필이 없을 때만 성향이 가장 비슷한 축을 지도 배치에 쓴다."""
    gaps: dict[DimensionKey, int] = {
        "distance": abs(left.attachment - right.attachment),
        "conflict": abs(left.expression - right.expression),
        "care": abs(left.egen - right.egen),
        "pace": abs(left.routine - right.routine),
    }
    return min(DIMENSION_KEYS, key=gaps.__getitem__)


def _partner_code(event: StoredCompatibilityEvent, result_code: str) -> str:
    if event.mine_result_code == result_code:
        return event.friend_result_code
    return event.mine_result_code


async def get_compatibility_ranking(
    result_code: str,
    result_repository: ResultRepository,
    event_reader: CompatibilityEventReader,
) -> CompatibilityRankingData:
    """한 결과 코드와 궁합을 완료한 고유 상대를 점수순으로 반환합니다."""
    owner = await result_repository.get(result_code)
    if owner is None:
        raise CompatibilityRankingNotFoundError

    events = await event_reader.list_compatibility_events(result_code)
    latest_by_partner: dict[str, StoredCompatibilityEvent] = {}
    for event in events:
        partner_code = _partner_code(event, result_code)
        if partner_code == result_code:
            continue
        current = latest_by_partner.get(partner_code)
        if current is None or event.occurred_at > current.occurred_at:
            latest_by_partner[partner_code] = event

    ranked = sorted(
        latest_by_partner.items(),
        key=lambda item: (-item[1].score, -item[1].occurred_at.timestamp(), item[0]),
    )
    rankings: list[CompatibilityRankingItemData] = []
    for partner_code, event in ranked:
        partner = await result_repository.get(partner_code)
        if partner is None:
            continue
        try:
            scores = calculate_scores(owner, partner)
        except CompatibilityUnavailableError:
            best_area = _legacy_area(
                owner.unboxing_kit.axis_scores, partner.unboxing_kit.axis_scores
            )
            headline, preview = None, None
        else:
            best_area = strongest_dimensions(scores)[0]
            headline, preview = compatibility_headline(event.score)
        rank = (
            rankings[-1].rank
            if rankings and rankings[-1].score == event.score
            else len(rankings) + 1
        )
        rankings.append(
            CompatibilityRankingItemData(
                rank=rank,
                result_code=partner_code,
                nickname=partner.participant.nickname if partner.participant is not None else None,
                result_name=partner.overview.result_name,
                noun=partner.overview.noun,
                character_id=partner.overview.character_id,
                image_url=partner.overview.image_url,
                score=event.score,
                tested_at=event.occurred_at,
                best_area=best_area,
                headline=headline,
                preview=preview,
            )
        )

    return CompatibilityRankingData(
        result_code=result_code,
        total=len(rankings),
        rankings=tuple(rankings),
    )
