from dataclasses import asdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from pakit.core.models import AssessmentResultRecord
from pakit.domain.assessment_submission import (
    AssessmentSubmission,
    AxisScoresData,
    CharacterStoryData,
    ChargingActivityData,
    ChargingData,
    CompatibilityProfileData,
    CompatibleFriendData,
    FeatureData,
    OverviewData,
    ResultParticipantData,
    SubmissionResultData,
    UnboxingItemData,
    UnboxingKitData,
)
from pakit.services.friend_chat import chat_from_responses
from pakit.services.result_content import FEATURE_TAGS
from pakit.services.result_repository import ResultCodeConflictError


def _unboxing_item(snapshot: dict[str, Any], asset_directory: str) -> UnboxingItemData:
    return UnboxingItemData(
        type=snapshot["type"],
        name=snapshot["name"],
        image_url=snapshot.get(
            "image_url",
            f"/assets/{asset_directory}/{snapshot['type']}.png",
        ),
        tags=tuple(snapshot["tags"]),
        reason=snapshot["reason"],
    )


def _result_from_snapshot(
    snapshot: dict[str, Any], *, is_legacy: bool = False
) -> SubmissionResultData:
    overview = snapshot["overview"]
    unboxing = snapshot["unboxing_kit"]
    scores = unboxing["axis_scores"]
    story = snapshot["character_story"]
    charging = snapshot["charging"]
    participant = snapshot.get("participant")
    compatibility_profile = snapshot.get("compatibility_profile")

    return SubmissionResultData(
        result_code=snapshot["result_code"],
        participant=(
            ResultParticipantData(
                nickname=participant["nickname"], gender=participant.get("gender")
            )
            if participant is not None
            else None
        ),
        overview=OverviewData(
            rarity=overview["rarity"],
            adjective=overview["adjective"],
            noun=overview["noun"],
            result_name=overview["result_name"],
            character_id=overview["character_id"],
            image_url=overview["image_url"],
            tags=tuple(overview["tags"]),
        ),
        unboxing_kit=UnboxingKitData(
            axis_scores=AxisScoresData(
                attachment=scores["attachment"],
                expression=scores["expression"],
                routine=scores["routine"],
                egen=scores["egen"],
            ),
            title=unboxing["title"],
            description=unboxing["description"],
            packaging=_unboxing_item(unboxing["packaging"], "packaging_boxes"),
            opening_tool=_unboxing_item(unboxing["opening_tool"], "opening_tools"),
        ),
        features=tuple(
            FeatureData(
                tag=feature.get("tag", FEATURE_TAGS[index]),
                title=feature["title"],
                description=feature["description"],
            )
            for index, feature in enumerate(snapshot["features"])
        ),
        character_story=CharacterStoryData(
            title=story["title"],
            description=story["description"],
        ),
        can_do=tuple(snapshot["can_do"]),
        warnings=tuple(snapshot["warnings"]),
        charging=ChargingData(
            score=charging["score"],
            description=charging["description"],
            activities=tuple(
                ChargingActivityData(type=activity["type"], label=activity["label"])
                for activity in charging["activities"]
            ),
        ),
        compatible_friends=tuple(
            CompatibleFriendData(
                badge=friend["badge"],
                noun=friend["noun"],
                character_id=friend["character_id"],
                image_url=friend["image_url"],
                description=friend["description"],
            )
            for friend in snapshot.get("compatible_friends", ())
        ),
        compatibility_profile=(
            CompatibilityProfileData(
                version=compatibility_profile["version"],
                mbti=compatibility_profile["mbti"],
                relationship_role=compatibility_profile["relationship_role"],
                motivation=compatibility_profile["motivation"],
                support_preference=compatibility_profile["support_preference"],
                conflict_style=compatibility_profile["conflict_style"],
                affection_style=compatibility_profile["affection_style"],
            )
            if compatibility_profile is not None
            else None
        ),
        friend_chat=tuple(snapshot["friend_chat"]) if snapshot.get("friend_chat") else None,
        is_legacy=is_legacy,
    )


class SqlAlchemyResultRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(
        self,
        result: SubmissionResultData,
        *,
        submission: AssessmentSubmission,
        content_version: str,
        user_id: int | None = None,
    ) -> None:
        result_snapshot = asdict(result)
        result_snapshot.pop("is_legacy", None)
        self._session.add(
            AssessmentResultRecord(
                result_code=result.result_code,
                assessment_version=submission.assessment_version,
                content_version=content_version,
                result_snapshot=result_snapshot,
                response_snapshot={
                    "assessment_version": submission.assessment_version,
                    "mbti": submission.mbti.value,
                    "answers": [asdict(answer) for answer in submission.answers],
                },
                user_id=user_id,
            )
        )
        try:
            await self._session.commit()
        except IntegrityError as error:
            await self._session.rollback()
            raise ResultCodeConflictError from error

    async def get(self, result_code: str) -> SubmissionResultData | None:
        record = await self._session.scalar(
            select(AssessmentResultRecord).where(AssessmentResultRecord.result_code == result_code)
        )
        if record is None:
            return None
        snapshot = record.result_snapshot
        if "friend_chat" not in snapshot:
            snapshot = {**snapshot, "friend_chat": chat_from_responses(record.response_snapshot)}
        return _result_from_snapshot(
            snapshot,
            is_legacy=record.response_snapshot is None,
        )

    async def count(self) -> int:
        count = await self._session.scalar(select(func.count()).select_from(AssessmentResultRecord))
        return count or 0
