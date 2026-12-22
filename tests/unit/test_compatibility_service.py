from dataclasses import replace

import pytest

from pakit.domain.assessment import MbtiType
from pakit.domain.assessment_submission import (
    AxisScoresData,
    CharacterStoryData,
    ChargingData,
    CompatibilityProfileData,
    OverviewData,
    ResultParticipantData,
    SubmissionResultData,
    UnboxingItemData,
    UnboxingKitData,
)
from pakit.domain.characters import CHARACTERS
from pakit.services.compatibility_service import (
    CARE_MATCH,
    CHEMISTRY_GAUGE_COPY,
    CHEMISTRY_GAUGE_RANGES,
    COMPATIBILITY_PROFILE_VERSION,
    COMPATIBLE_FRIEND_DESCRIPTION,
    DIMENSION_LABEL,
    EXTREME_AXIS_TIP_COPY,
    MISMATCHED_FRIEND_DESCRIPTION,
    RELATIONSHIP_HABIT_COPY,
    RELATIONSHIP_ROLE_BY_ANSWERS,
    RELATIONSHIP_STRENGTH_COPY,
    STRENGTH_BAND_RANGES,
    TIP_AXIS_PRIORITY,
    AxisKey,
    AxisPole,
    CompatibilityScores,
    CompatibilityUnavailableError,
    StrengthBand,
    _chemistry_gauge_band,
    _most_extreme_axis,
    _personal_tip,
    _strength_band,
    build_compatibility,
    build_compatibility_profile,
    build_compatible_friends,
    calculate_scores,
    compatibility_headline,
    compatibility_preview,
    strongest_dimensions,
)


def test_preview_uses_area_strength_only_when_supported() -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    mine = _result(code="mine0001", nickname="지은", mbti="ENTP", scores=axes)
    friend = _result(code="frnd0001", nickname="선우", mbti="ISFJ", scores=axes)
    for area in ("distance", "conflict", "pace"):
        assert (
            compatibility_preview(mine, friend, area, 74)
            == RELATIONSHIP_STRENGTH_COPY[(area, "strong")]
        )
        assert compatibility_preview(mine, friend, area, 73) == RELATIONSHIP_HABIT_COPY[area]


def test_weights_relationship_answers_at_ninety_percent_and_mbti_at_ten_percent() -> None:
    scores = CompatibilityScores(distance=100, conflict=80, care=60, pace=40, mbti=20)

    assert scores.total == 67


@pytest.mark.parametrize(
    ("score", "expected"),
    [(59, "learning"), (60, "adjusting"), (73, "adjusting"), (74, "strong")],
)
def test_strength_band_boundaries(score: int, expected: str) -> None:
    assert _strength_band(score) == expected


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (63, "manual"),
        (64, "growing"),
        (75, "growing"),
        (76, "complementary"),
        (87, "complementary"),
        (88, "excellent"),
    ],
)
def test_chemistry_gauge_band_boundaries(score: int, expected: str) -> None:
    assert _chemistry_gauge_band(score) == expected


def test_chemistry_gauge_and_relationship_copy_cover_all_score_bands() -> None:
    expected_keys = {
        (dimension, band) for dimension in DIMENSION_LABEL for band in STRENGTH_BAND_RANGES
    }

    assert set(CHEMISTRY_GAUGE_COPY) == set(CHEMISTRY_GAUGE_RANGES)
    assert set(RELATIONSHIP_STRENGTH_COPY) == expected_keys


def _result(
    *,
    code: str,
    nickname: str,
    mbti: str,
    scores: AxisScoresData,
    support: str = "listen_to_me",
    conflict: str = "resolve_immediately",
    affection: str = "express_with_words",
    role: str = "guide",
    motivation: str = "achievement",
) -> SubmissionResultData:
    profile = CompatibilityProfileData(
        version=COMPATIBILITY_PROFILE_VERSION,
        mbti=mbti,
        relationship_role=role,
        motivation=motivation,
        support_preference=support,
        conflict_style=conflict,
        affection_style=affection,
    )
    return SubmissionResultData(
        result_code=code,
        participant=ResultParticipantData(nickname),
        overview=OverviewData("희귀도 4%", "형용사", "팽이", "형용사 팽이", "top", "", ()),
        unboxing_kit=UnboxingKitData(
            axis_scores=scores,
            title="제목",
            description="설명",
            packaging=UnboxingItemData("box", "상자", "/assets/box.png", (), "설명"),
            opening_tool=UnboxingItemData("tool", "도구", "/assets/tool.png", (), "설명"),
        ),
        features=(),
        character_story=CharacterStoryData("제목", "설명"),
        can_do=(),
        warnings=(),
        charging=ChargingData(90, "설명", ()),
        compatible_friends=(),
        compatibility_profile=profile,
    )


@pytest.mark.parametrize(
    ("moment", "strength"),
    [
        (moment, strength)
        for moment in ("decision", "worries", "hangout", "information")
        for strength in (
            "organize_and_coordinate",
            "lift_mood",
            "make_it_happen",
            "care_for_others",
        )
    ],
)
def test_builds_a_relationship_role_for_every_q1_q2_combination(
    moment: str,
    strength: str,
) -> None:
    profile = build_compatibility_profile(
        mbti=MbtiType.ENTP,
        relationship_moment=moment,
        relationship_strength=strength,
        motivation="fun",
        support_preference="make_me_laugh",
        conflict_style="resolve_immediately",
        affection_style="express_with_actions",
    )

    assert profile.relationship_role in {
        "guide",
        "connector",
        "organizer",
        "supporter",
        "energizer",
    }
    assert profile.version == COMPATIBILITY_PROFILE_VERSION


def test_maps_every_q1_q2_combination_to_the_confirmed_compatibility_role() -> None:
    assert RELATIONSHIP_ROLE_BY_ANSWERS == {
        ("decision", "organize_and_coordinate"): "guide",
        ("decision", "lift_mood"): "connector",
        ("decision", "make_it_happen"): "organizer",
        ("decision", "care_for_others"): "supporter",
        ("worries", "organize_and_coordinate"): "guide",
        ("worries", "lift_mood"): "energizer",
        ("worries", "make_it_happen"): "guide",
        ("worries", "care_for_others"): "supporter",
        ("hangout", "organize_and_coordinate"): "organizer",
        ("hangout", "lift_mood"): "energizer",
        ("hangout", "make_it_happen"): "organizer",
        ("hangout", "care_for_others"): "supporter",
        ("information", "organize_and_coordinate"): "guide",
        ("information", "lift_mood"): "connector",
        ("information", "make_it_happen"): "guide",
        ("information", "care_for_others"): "supporter",
    }


@pytest.mark.parametrize(
    ("friend_mbti", "expected_mbti_score"),
    [("ENTP", 100), ("INTP", 94), ("ISTP", 88), ("ISFP", 82), ("ISFJ", 76)],
)
def test_mbti_score_uses_each_matching_axis(
    friend_mbti: str,
    expected_mbti_score: int,
) -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    mine = _result(code="mine0001", nickname="나", mbti="ENTP", scores=axes)
    friend = _result(code="frnd0001", nickname="친구", mbti=friend_mbti, scores=axes)

    assert calculate_scores(mine, friend).mbti == expected_mbti_score


def test_compatibility_score_is_symmetric_and_keeps_each_person_target() -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(20, 100, 0, 33),
        support="make_me_laugh",
        affection="express_with_actions",
        role="energizer",
        motivation="fun",
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ISFJ",
        scores=AxisScoresData(80, 20, 100, 100),
        support="give_me_space",
        conflict="hint_and_wait",
        role="supporter",
        motivation="people_duty",
    )

    forward = build_compatibility(mine, friend)
    reverse = build_compatibility(friend, mine)

    assert forward.synergy.score == reverse.synergy.score
    assert forward.synergy.title == reverse.synergy.title == "케미 게이지"
    assert 0 <= forward.synergy.score <= 100
    assert forward.tips[0].target == "mine"
    assert forward.tips[0].title == "지은님에게"
    assert forward.tips[0].image_url == mine.overview.image_url
    assert forward.tips[1].target == "friend"
    assert forward.tips[1].title == "선우님에게"
    assert forward.tips[1].image_url == friend.overview.image_url


def test_synergy_uses_total_score_while_relationship_tip_uses_strongest_dimension(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 둘 다 들어주길 바라지만 행동으로만 표현해, 마음은 어느 방향으로도 닿지 않는다.
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, 50, 50),
        affection="express_with_actions",
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="INFP",
        scores=AxisScoresData(50, 50, 50, 50),
        affection="express_with_actions",
    )
    scores = CompatibilityScores(distance=20, conflict=30, care=37, pace=25, mbti=76)
    monkeypatch.setattr(
        "pakit.services.compatibility_service.calculate_scores",
        lambda _mine, _friend: scores,
    )

    result = build_compatibility(mine, friend)

    assert result.synergy.score == scores.total
    assert result.synergy.title == "케미 게이지"
    assert (
        result.synergy.description
        == "서로 편한 방식이 달라, 각자의 사용법을 알아갈 시간이 필요해요."
    )
    assert result.synergy.tags == ("공감과 해결의 조합",)
    assert result.relationship_tip.description.startswith(
        "지은님과 선우님은 원하는 위로는 꽤 다르지만, 서툰 위로도 마음만은 진심이라는 것만 "
        "알면 충분해요."
    )


@pytest.mark.parametrize(
    ("score", "description"),
    [
        (
            88,
            "설명하지 않아도 서로 편한 방식을 자연스럽게 알아봐요.",
        ),
        (
            76,
            "닮은 부분은 편안하고, 다른 부분은 서로의 빈틈을 채워줘요.",
        ),
        (
            64,
            "서로의 사용법을 알아갈수록 점점 편해지는 사이예요.",
        ),
        (
            63,
            "서로 편한 방식이 달라, 각자의 사용법을 알아갈 시간이 필요해요.",
        ),
    ],
)
def test_synergy_copy_follows_total_score_band(
    monkeypatch: pytest.MonkeyPatch,
    score: int,
    description: str,
) -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, 50, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="INFP",
        scores=AxisScoresData(50, 50, 50, 50),
    )
    scores = CompatibilityScores(
        distance=score,
        conflict=score,
        care=score,
        pace=score,
        mbti=score,
    )
    monkeypatch.setattr(
        "pakit.services.compatibility_service.calculate_scores",
        lambda _mine, _friend: scores,
    )

    result = build_compatibility(mine, friend)

    assert result.synergy.score == score
    assert result.synergy.description == description
    assert result.synergy.tags == ("공감과 해결의 조합",)


def test_personal_tips_use_the_other_persons_extreme_attachment_direction() -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(0, 50, 50, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ENTP",
        scores=AxisScoresData(100, 50, 50, 50),
    )

    result = build_compatibility(mine, friend)

    assert result.tips[0].description == (
        "혼자 있고 싶은 날에도 짧게 안부를 남겨 선우님이 안심할 틈을 주세요!"
    )
    assert result.tips[1].description == (
        "연락이 뜸한 순간을 마음이 멀어진 신호로 단정하지 말고, 혼자 쉴 시간을 주세요!"
    )
    assert result.relationship_tip.description == (
        "지은님과 선우님은 서운함을 푸는 방식이 비슷해서, 다투고 나서도 금방 원래대로 돌아와요. "
        '바쁠 땐 "나 오늘 정신없어" 한마디만 남겨두면, 답장이 늦어도 서로 불안해하지 않아요.'
    )


def test_distance_detail_keeps_two_independent_people_in_the_same_type() -> None:
    mine = _result(
        code="mine0001",
        nickname="박종하",
        mbti="ENTP",
        scores=AxisScoresData(45, 50, 50, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="이해선",
        mbti="ENTP",
        scores=AxisScoresData(0, 50, 50, 50),
    )

    distance = build_compatibility(mine, friend).details[0]

    assert distance.description == (
        "박종하님과 이해선님은 모두 각자의 시간을 중요하게 생각해요. 다만 "
        "박종하님은 이해선님보다 조금 더 자주 안부를 나눌 때 관계가 편해져요."
    )


def test_distance_detail_keeps_two_close_people_in_the_same_type() -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(100, 50, 50, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ENTP",
        scores=AxisScoresData(55, 50, 50, 50),
    )

    distance = build_compatibility(mine, friend).details[0]

    assert "모두 자주 연결될 때 관계가 편해져요" in distance.description
    assert "선우님은 가까운 사이에서도 잠깐의 여유가 필요해요" in distance.description


@pytest.mark.parametrize(("independent_score", "close_score"), [(48, 50), (35, 50)])
def test_distance_detail_treats_a_cross_boundary_gap_up_to_fifteen_as_naturally_close(
    independent_score: int,
    close_score: int,
) -> None:
    mine = _result(
        code="mine0001",
        nickname="거리조절",
        mbti="ENTP",
        scores=AxisScoresData(independent_score, 50, 50, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="밀착",
        mbti="ENTP",
        scores=AxisScoresData(close_score, 50, 50, 50),
    )

    distance = build_compatibility(mine, friend).details[0]

    assert distance.description == (
        "원하는 간격의 차이가 크지 않아 자연스럽게 맞는 사이예요. 다만 상대적으로 "
        "밀착님은 안부를 조금 더 자주 나누는 게 편하고, 거리조절님은 혼자 쉬는 틈이 "
        "조금 더 필요해요."
    )


def test_distance_detail_explains_a_cross_boundary_gap_over_fifteen_as_needing_adjustment() -> None:
    mine = _result(
        code="mine0001",
        nickname="거리조절",
        mbti="ENTP",
        scores=AxisScoresData(32, 50, 50, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="밀착",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, 50, 50),
    )

    distance = build_compatibility(mine, friend).details[0]

    assert distance.description == (
        "서로 원하는 관계의 간격이 달라 조금씩 맞춰갈 필요가 있는 사이예요. 밀착님은 "
        "자주 연락하고 함께 있을 때 안정감을 느끼고, 거리조절님은 가까운 사이에서도 혼자 "
        "보내는 시간이 필요해요."
    )


@pytest.mark.parametrize(
    ("conflict_style", "mine_expression", "friend_expression", "shared_copy"),
    [
        ("resolve_immediately", 100, 33, "모두 서운한 일을 바로 풀고 싶어 해요"),
        ("hint_and_wait", 67, 0, "모두 마음을 먼저 정리할 시간이 필요해요"),
    ],
)
def test_conflict_detail_explains_degree_within_the_shared_conflict_type(
    conflict_style: str,
    mine_expression: int,
    friend_expression: int,
    shared_copy: str,
) -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(50, mine_expression, 50, 50),
        conflict=conflict_style,
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ENTP",
        scores=AxisScoresData(50, friend_expression, 50, 50),
        conflict=conflict_style,
    )

    conflict = build_compatibility(mine, friend).details[1]

    assert shared_copy in conflict.description


@pytest.mark.parametrize(
    ("mine_mbti", "mine_routine", "friend_mbti", "friend_routine", "expected_copy"),
    [
        ("ENTP", 0, "ENFP", 0, "처음 해보는 약속도 쉽게 맞는 사이예요"),
        ("ENTP", 100, "ENFP", 100, "단골 코스가 생길수록 더 잘 놀아요"),
        ("INTP", 0, "INFP", 0, "둘만의 속도로 즐길 때 편해요"),
        ("INTP", 100, "INFP", 100, "자주 가던 곳에서도 충분히 즐거운 사이예요"),
        ("ENTP", 0, "ENFP", 100, "장소만 번갈아 고르면 잘 맞아요"),
        ("INTP", 0, "INFP", 100, "둘 다 차분하게 노는 걸 좋아하지만"),
        ("ENTP", 0, "INFP", 0, "여럿이 신나게"),
        ("ENTP", 100, "INFP", 100, "조용히 머물 때 더 충전돼요"),
        ("ENTP", 0, "INFP", 100, "장소와 분위기를 하나씩 번갈아 맞춰주세요"),
        ("ENTP", 100, "INFP", 0, "새로운 곳을 한적한 시간에 가면 둘 다 편해요"),
    ],
)
def test_pace_detail_covers_every_ei_and_routine_pair(
    mine_mbti: str,
    mine_routine: int,
    friend_mbti: str,
    friend_routine: int,
    expected_copy: str,
) -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti=mine_mbti,
        scores=AxisScoresData(50, 50, mine_routine, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti=friend_mbti,
        scores=AxisScoresData(50, 50, friend_routine, 50),
    )

    pace = build_compatibility(mine, friend).details[3]

    assert expected_copy in pace.description


@pytest.mark.parametrize(
    ("mine_routine", "friend_routine", "expected_copy"),
    [
        (35, 50, "새로움에 대한 취향 차이가 크지 않아요"),
        (34, 50, "장소만 번갈아 고르면 잘 맞아요"),
    ],
)
def test_pace_detail_uses_the_fifteen_point_boundary_across_routine_types(
    mine_routine: int,
    friend_routine: int,
    expected_copy: str,
) -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, mine_routine, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, friend_routine, 50),
    )

    pace = build_compatibility(mine, friend).details[3]

    assert expected_copy in pace.description


def test_pace_score_uses_routine_and_ei_only() -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, 20, 50),
        role="guide",
        motivation="fun",
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, 80, 50),
        role="supporter",
        motivation="achievement",
    )
    friend_with_other_profile = _result(
        code="frnd0002",
        nickname="선우",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, 80, 50),
        role="energizer",
        motivation="novelty",
    )
    introverted_friend = _result(
        code="frnd0003",
        nickname="선우",
        mbti="INTP",
        scores=AxisScoresData(50, 50, 80, 50),
        role="supporter",
        motivation="achievement",
    )

    result = build_compatibility(mine, friend)
    result_with_other_profile = build_compatibility(mine, friend_with_other_profile)

    assert result.details[3].score == 52
    assert result_with_other_profile.details[3].score == 52
    assert build_compatibility(mine, introverted_friend).details[3].score == 48
    assert result.details[3].description == result_with_other_profile.details[3].description
    assert "역할" not in result.details[3].description


def test_personal_tips_cover_all_sixteen_axis_direction_pairs() -> None:
    expected: dict[tuple[AxisKey, AxisPole, AxisPole], str] = {
        ("attachment", "low", "low"): (
            "서로 혼자 쉬는 시간이 필요한 사이니, 연락이 뜸한 순간도 편하게 기다려주세요!"
        ),
        ("attachment", "low", "high"): (
            "혼자 있고 싶은 날에도 짧게 안부를 남겨 상대가 안심할 틈을 주세요!"
        ),
        ("attachment", "high", "low"): (
            "연락이 뜸한 순간을 마음이 멀어진 신호로 단정하지 말고, 혼자 쉴 시간을 주세요!"
        ),
        ("attachment", "high", "high"): (
            "서로 자주 연결될수록 편한 사이니, 먼저 안부를 건네는 걸 아끼지 마세요!"
        ),
        ("expression", "low", "low"): (
            "둘 다 생각을 정리한 뒤 말하는 편이니, 대답을 서두르지 말고 기다려주세요!"
        ),
        ("expression", "low", "high"): (
            "상대가 바로 꺼낸 말을 재촉으로 받아들이기보다, 답할 시간을 먼저 알려주세요!"
        ),
        ("expression", "high", "low"): (
            "바로 답을 듣고 싶어도 상대가 생각을 정리해 말할 시간을 조금 주세요!"
        ),
        ("expression", "high", "high"): (
            "둘 다 바로 말하는 편이니, 결론보다 말의 온도를 한 번 더 챙겨주세요!"
        ),
        ("routine", "low", "low"): (
            "둘 다 새로운 경험을 좋아하니, 다음에 가볼 곳을 번갈아 하나씩 골라보세요!"
        ),
        ("routine", "low", "high"): ("가끔은 상대가 좋아하는 단골 코스를 함께 따라가보세요!"),
        ("routine", "high", "low"): (
            "가끔은 상대가 가보고 싶어 한 새로운 곳으로 먼저 연락해 불러내보세요!"
        ),
        ("routine", "high", "high"): (
            "둘 다 익숙한 곳을 좋아하니, 함께 자주 갈 단골 코스를 하나 더 만들어보세요!"
        ),
        ("egen", "low", "low"): (
            "둘 다 편하게 툭 말하는 사이여도, 중요한 순간에는 말의 온도를 한 번 더 챙겨주세요!"
        ),
        ("egen", "low", "high"): ("솔직하게 말할 때도 표현을 한 번 부드럽게 다듬어 건네보세요!"),
        ("egen", "high", "low"): ("상대의 무뚝뚝한 표현보다 직접 챙겨주는 행동을 먼저 봐주세요!"),
        ("egen", "high", "high"): (
            "서로 마음을 살피느라 원하는 걸 숨기지 말고, 필요한 건 편하게 말해주세요!"
        ),
    }

    assert expected == EXTREME_AXIS_TIP_COPY
    for (axis, mine_pole, friend_pole), copy in expected.items():
        mine_scores = {name: 50 for name in TIP_AXIS_PRIORITY}
        friend_scores = {name: 50 for name in TIP_AXIS_PRIORITY}
        mine_scores[axis] = 0 if mine_pole == "low" else 100
        friend_scores[axis] = 0 if friend_pole == "low" else 100
        mine = _result(
            code="mine0001",
            nickname="지은",
            mbti="ENTP",
            scores=AxisScoresData(**mine_scores),
        )
        friend = _result(
            code="frnd0001",
            nickname="선우",
            mbti="INFP",
            scores=AxisScoresData(**friend_scores),
        )

        assert _personal_tip(mine, friend) == copy.replace("상대가", "선우님이")


def test_personal_tip_axis_prefers_other_extremeness_then_pair_gap_then_fixed_order() -> None:
    target = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(100, 50, 25, 50),
    )
    other = _result(
        code="frnd0001",
        nickname="선우",
        mbti="INFP",
        scores=AxisScoresData(25, 100, 0, 50),
    )

    assert _most_extreme_axis(target, other) == "expression"

    tied_target = replace(
        target,
        unboxing_kit=replace(
            target.unboxing_kit,
            axis_scores=AxisScoresData(50, 50, 50, 50),
        ),
    )
    tied_other = replace(
        other,
        unboxing_kit=replace(
            other.unboxing_kit,
            axis_scores=AxisScoresData(0, 0, 0, 0),
        ),
    )

    assert _most_extreme_axis(tied_target, tied_other) == "attachment"


def test_each_personal_tip_independently_uses_the_other_persons_extreme_axis() -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(50, 100, 50, 50),
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="INFP",
        scores=AxisScoresData(50, 50, 0, 50),
    )

    result = build_compatibility(mine, friend)

    assert result.tips[0].description == (
        "가끔은 선우님이 가보고 싶어 한 새로운 곳으로 먼저 연락해 불러내보세요!"
    )
    assert result.tips[1].description == (
        "둘 다 바로 말하는 편이니, 결론보다 말의 온도를 한 번 더 챙겨주세요!"
    )


def test_returns_four_detailed_conversation_topics() -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(20, 100, 0, 33),
        support="make_me_laugh",
        affection="express_with_words",
        role="energizer",
        motivation="fun",
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ISFJ",
        scores=AxisScoresData(80, 20, 100, 100),
        support="give_me_space",
        conflict="hint_and_wait",
        affection="express_with_actions",
        role="supporter",
        motivation="people_duty",
    )

    details = build_compatibility(mine, friend).details

    assert [detail.key for detail in details] == ["distance", "conflict", "care", "pace"]
    assert all(0 <= detail.score <= 100 for detail in details)
    assert all("지은" in detail.description for detail in details)
    assert all("선우" in detail.description for detail in details)
    assert "서로 원하는 관계의 간격이 달라" in details[0].description
    assert "질문은 공격이 아니고" in details[1].description
    assert details[2].title == "마음을 주고받는 방식"
    assert "같이 웃으며 분위기를 바꿀 때" in details[2].description
    assert details[3].title == "함께 노는 방식"
    assert "지은님은 새로운 곳에서 사람들과 어울릴 때 신나고" in details[3].description
    assert "역할" not in details[3].description
    assert "재밌는 일이 생겨야" not in details[3].description
    assert "계획" not in details[3].description


def test_summarizes_a_shared_support_need_without_repeating_each_person() -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    mine = _result(
        code="mine0001",
        nickname="잉뿌삐",
        mbti="INFP",
        scores=axes,
        support="listen_to_me",
        affection="express_with_words",
    )
    friend = _result(
        code="frnd0001",
        nickname="이해선",
        mbti="ENTP",
        scores=axes,
        support="listen_to_me",
        affection="express_with_actions",
    )

    care = build_compatibility(mine, friend).details[2]

    assert care.label == "한쪽에는 바로 닿아요"
    assert care.description == (
        "잉뿌삐님과 이해선님은 모두 이야기를 충분히 들어줄 때 마음이 풀려요. "
        "잉뿌삐님은 말과 반응으로 마음을 보여주는 편이에요. 이해선님은 말보다 행동으로 "
        "마음을 보여주는 편이에요. 이해선님에게는 상대의 챙김이 잘 닿지만, 잉뿌삐님에게는 "
        "원하는 위로가 바로 전달되지 않을 수 있어요."
    )


def test_recognizes_when_support_and_affection_are_both_shared() -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    mine = _result(code="mine0001", nickname="지은", mbti="ENTP", scores=axes)
    friend = _result(code="frnd0001", nickname="선우", mbti="ENTP", scores=axes)

    care = build_compatibility(mine, friend).details[2]

    assert care.label == "서로의 챙김이 잘 닿아요"
    assert "각자가 원하는 위로로 자연스럽게 닿아요" in care.description


@pytest.mark.parametrize(
    ("mine_affection", "friend_affection", "expected_label", "expected_copy"),
    [
        (
            "express_with_words",
            "express_with_words",
            "서로의 챙김이 잘 닿아요",
            "각자가 원하는 위로로 자연스럽게 닿아요",
        ),
        (
            "express_with_actions",
            "express_with_words",
            "한쪽에는 바로 닿아요",
            "지은님에게는 상대의 챙김이 잘 닿지만",
        ),
        (
            "express_with_words",
            "express_with_actions",
            "한쪽에는 바로 닿아요",
            "선우님에게는 상대의 챙김이 잘 닿지만",
        ),
        (
            "express_with_actions",
            "express_with_actions",
            "챙김에 번역이 필요해요",
            "서로 챙기고도 원하는 위로가 바로 전달되지 않을 수 있어요",
        ),
    ],
)
def test_describes_whether_care_reaches_each_person(
    mine_affection: str,
    friend_affection: str,
    expected_label: str,
    expected_copy: str,
) -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=axes,
        support="listen_to_me",
        affection=mine_affection,
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ENTP",
        scores=axes,
        support="listen_to_me",
        affection=friend_affection,
    )

    care = build_compatibility(mine, friend).details[2]

    assert care.label == expected_label
    assert expected_copy in care.description


# 2026-12-18 사용자 결정. 행은 원하는 위로, 열은 상대의 표현(말, 행동)이다.
EXPECTED_CARE_MATCH = {
    "listen_to_me": (100, 25),
    "take_me_out": (50, 100),
    "give_me_space": (40, 80),
    "solve_together": (50, 95),
    "make_me_laugh": (50, 75),
}


@pytest.mark.parametrize(
    ("mine_care", "friend_care", "band"),
    [
        # 서로 들어주길 바라고 둘 다 말로 표현: 두 방향 모두 닿는다.
        (("listen_to_me", "express_with_words"), ("listen_to_me", "express_with_words"), "strong"),
        # 평균은 75점이지만 선우가 원하는 "일단 나와"에 지은의 말 표현은 애매(50)하다.
        (
            ("listen_to_me", "express_with_words"),
            ("take_me_out", "express_with_words"),
            "adjusting",
        ),
        (
            ("listen_to_me", "express_with_actions"),
            ("listen_to_me", "express_with_actions"),
            "learning",
        ),
    ],
)
def test_care_tip_sentence_follows_whether_comfort_reaches_not_the_average(
    monkeypatch: pytest.MonkeyPatch,
    mine_care: tuple[str, str],
    friend_care: tuple[str, str],
    band: StrengthBand,
) -> None:
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=AxisScoresData(50, 50, 50, 50),
        support=mine_care[0],
        affection=mine_care[1],
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="INFP",
        scores=AxisScoresData(50, 50, 50, 50),
        support=friend_care[0],
        affection=friend_care[1],
    )
    monkeypatch.setattr(
        "pakit.services.compatibility_service.calculate_scores",
        lambda _mine, _friend: CompatibilityScores(
            distance=60, conflict=62, care=75, pace=40, mbti=76
        ),
    )

    description = build_compatibility(mine, friend).relationship_tip.description

    assert description.startswith(
        f"지은님과 선우님은 {RELATIONSHIP_STRENGTH_COPY[('care', band)]} "
    )


def test_pace_copy_follows_the_decided_wording() -> None:
    assert {
        band: RELATIONSHIP_STRENGTH_COPY[("pace", band)]
        for band in ("strong", "adjusting", "learning")
    } == {
        "strong": '노는 방식이 비슷해서, "어디 갈래?" 한마디면 바로 약속이 잡혀요.',
        "adjusting": (
            "노는 방식이 조금 달라서, 번갈아 고르다 보면 혼자선 안 가봤을 곳까지 즐길 수 있어요."
        ),
        "learning": (
            "노는 방식은 꽤 다르지만, 서로의 단골에 한 번씩 따라가 보면 "
            "몰랐던 재미를 찾을 수 있어요."
        ),
    }


def test_care_copy_follows_the_decided_wording() -> None:
    assert {
        band: RELATIONSHIP_STRENGTH_COPY[("care", band)]
        for band in ("strong", "adjusting", "learning")
    } == {
        "strong": (
            "원하는 위로와 챙겨주는 방식이 잘 맞아서, 힘든 날 굳이 말하지 않아도 위로가 닿아요."
        ),
        "adjusting": (
            "원하는 위로가 조금 다르지만, 챙겨주는 마음이 엇나갈 만큼 차이 나지는 않아요."
        ),
        "learning": (
            "원하는 위로는 꽤 다르지만, 서툰 위로도 마음만은 진심이라는 것만 알면 충분해요."
        ),
    }
    assert RELATIONSHIP_HABIT_COPY["care"] == (
        '힘든 날엔 "오늘은 그냥 들어줘"처럼 원하는 위로를 먼저 말해주면, '
        "엉뚱한 위로에 서운할 일이 없어요."
    )


def test_conflict_copy_follows_the_decided_wording() -> None:
    assert {
        band: RELATIONSHIP_STRENGTH_COPY[("conflict", band)]
        for band in ("strong", "adjusting", "learning")
    } == {
        "strong": "서운함을 푸는 방식이 비슷해서, 다투고 나서도 금방 원래대로 돌아와요.",
        "adjusting": "서운함을 푸는 속도가 조금 다르지만, 한쪽이 답답해질 만큼 차이 나지는 않아요.",
        "learning": (
            "서운함을 푸는 방식은 꽤 다르지만, 서로 다르다는 것만 알아도 오해가 훨씬 줄어요."
        ),
    }
    assert RELATIONSHIP_HABIT_COPY["conflict"] == (
        '서운함이 생겼을 때 "지금 얘기할래, 좀 있다 할래?" 한마디만 먼저 물어봐도, '
        "싸움이 길어지지 않아요."
    )


def test_distance_strength_copy_follows_the_decided_wording() -> None:
    # 2026-12-18 사용자 결정 문구. 60점 미만은 차이를 인정하고 답장 오해만 짚는다.
    assert {
        band: RELATIONSHIP_STRENGTH_COPY[("distance", band)]
        for band in ("strong", "adjusting", "learning")
    } == {
        "strong": "원하는 연락 정도가 비슷해서, 답장을 기다리며 애태울 일이 거의 없어요.",
        "adjusting": "연락 텀이 조금 다르지만, 한쪽이 서운해질 만큼 차이 나지는 않아요.",
        "learning": (
            "원하는 연락 정도는 꽤 다르지만, 답장이 늦는 게 마음이 없어서가 아니라는 것만 알면 "
            "충분해요."
        ),
    }
    assert RELATIONSHIP_HABIT_COPY["distance"] == (
        '바쁠 땐 "나 오늘 정신없어" 한마디만 남겨두면, 답장이 늦어도 서로 불안해하지 않아요.'
    )


def test_strongest_dimensions_returns_every_tied_area_in_order() -> None:
    assert strongest_dimensions(
        CompatibilityScores(distance=60, conflict=80, care=70, pace=50, mbti=76)
    ) == ("conflict",)
    assert strongest_dimensions(
        CompatibilityScores(distance=100, conflict=90, care=100, pace=100, mbti=76)
    ) == ("distance", "care", "pace")


def test_care_match_follows_the_decided_table() -> None:
    assert {
        support: (row["express_with_words"], row["express_with_actions"])
        for support, row in CARE_MATCH.items()
    } == EXPECTED_CARE_MATCH


@pytest.mark.parametrize(
    ("mine_support", "mine_affection", "friend_support", "friend_affection", "score", "label"),
    [
        # 서로 들어주길 바라는데 둘 다 말이 없으면 가장 낮다.
        (
            "listen_to_me",
            "express_with_actions",
            "listen_to_me",
            "express_with_actions",
            25,
            "챙김에 번역이 필요해요",
        ),
        # 들어주길 바라는 쪽은 말로, 데리고 나가주길 바라는 쪽은 행동으로 챙김을 받는다.
        (
            "listen_to_me",
            "express_with_actions",
            "take_me_out",
            "express_with_words",
            100,
            "서로의 챙김이 잘 닿아요",
        ),
        # 혼자 둘 시간은 리액션이 많은 말 표현에는 닿지 않는다.
        (
            "give_me_space",
            "express_with_words",
            "give_me_space",
            "express_with_words",
            40,
            "챙김에 번역이 필요해요",
        ),
        # 웃게 해주기는 행동 표현에 닿고(75), 말 표현은 애매하다(50).
        (
            "make_me_laugh",
            "express_with_words",
            "make_me_laugh",
            "express_with_actions",
            62,
            "한쪽에는 바로 닿아요",
        ),
        # 애매한 칸(50)은 닿지 않는 쪽으로 설명한다.
        (
            "take_me_out",
            "express_with_words",
            "solve_together",
            "express_with_words",
            50,
            "챙김에 번역이 필요해요",
        ),
    ],
)
def test_care_score_and_label_come_from_the_same_table(
    mine_support: str,
    mine_affection: str,
    friend_support: str,
    friend_affection: str,
    score: int,
    label: str,
) -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    mine = _result(
        code="mine0001",
        nickname="지은",
        mbti="ENTP",
        scores=axes,
        support=mine_support,
        affection=mine_affection,
    )
    friend = _result(
        code="frnd0001",
        nickname="선우",
        mbti="ISFJ",
        scores=axes,
        support=friend_support,
        affection=friend_affection,
    )

    care = build_compatibility(mine, friend).details[2]

    assert (care.score, care.label) == (score, label)
    expected = (
        RELATIONSHIP_STRENGTH_COPY[("care", "strong")]
        if label == "서로의 챙김이 잘 닿아요"
        else RELATIONSHIP_HABIT_COPY["care"]
    )
    assert compatibility_preview(mine, friend, "care", score) == expected


def test_covers_every_support_and_affection_pair_in_both_directions() -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    labels_seen: set[str] = set()
    scores_seen: set[int] = set()
    column = {"express_with_words": 0, "express_with_actions": 1}

    for mine_support in EXPECTED_CARE_MATCH:
        for mine_affection in ("express_with_words", "express_with_actions"):
            for friend_support in EXPECTED_CARE_MATCH:
                for friend_affection in ("express_with_words", "express_with_actions"):
                    mine = _result(
                        code="mine0001",
                        nickname="지은",
                        mbti="ENTP",
                        scores=axes,
                        support=mine_support,
                        affection=mine_affection,
                    )
                    friend = _result(
                        code="frnd0001",
                        nickname="선우",
                        mbti="ISFJ",
                        scores=axes,
                        support=friend_support,
                        affection=friend_affection,
                    )

                    care = build_compatibility(mine, friend).details[2]
                    reverse_care = build_compatibility(friend, mine).details[2]
                    mine_gets = EXPECTED_CARE_MATCH[mine_support][column[friend_affection]]
                    friend_gets = EXPECTED_CARE_MATCH[friend_support][column[mine_affection]]
                    mine_receives = mine_gets >= 70
                    friend_receives = friend_gets >= 70
                    expected_label = (
                        "서로의 챙김이 잘 닿아요"
                        if mine_receives and friend_receives
                        else "한쪽에는 바로 닿아요"
                        if mine_receives or friend_receives
                        else "챙김에 번역이 필요해요"
                    )
                    expected_score = round((mine_gets + friend_gets) / 2)

                    assert care.score == expected_score
                    assert care.label == expected_label
                    assert reverse_care.score == expected_score
                    assert reverse_care.label == expected_label
                    assert "지은" in care.description and "선우" in care.description
                    labels_seen.add(care.label)
                    scores_seen.add(care.score)

    assert labels_seen == {
        "서로의 챙김이 잘 닿아요",
        "한쪽에는 바로 닿아요",
        "챙김에 번역이 필요해요",
    }
    # 다른 영역처럼 낮은 점수까지 내려간다.
    assert (min(scores_seen), max(scores_seen)) == (25, 100)


def test_rejects_a_legacy_result_without_a_compatibility_profile() -> None:
    axes = AxisScoresData(50, 50, 50, 50)
    mine = _result(code="mine0001", nickname="나", mbti="ENTP", scores=axes)
    legacy = replace(
        _result(code="old00001", nickname="친구", mbti="ISFJ", scores=axes),
        compatibility_profile=None,
    )

    with pytest.raises(CompatibilityUnavailableError):
        build_compatibility(mine, legacy)


@pytest.mark.parametrize(
    ("score", "expected_title"),
    [
        (0, "취급주의 환장의 장난감"),
        (63, "취급주의 환장의 장난감"),
        (64, "설명서 필독 장난감"),
        (75, "설명서 필독 장난감"),
        (76, "호환성 좋은 장난감"),
        (87, "호환성 좋은 장난감"),
        (88, "한정판 환상의 장난감"),
        (100, "한정판 환상의 장난감"),
    ],
)
def test_compatibility_headline_boundaries(score: int, expected_title: str) -> None:
    assert compatibility_headline(score)[0] == expected_title


def test_low_compatibility_headline_explains_the_difference_without_judging_the_pair() -> None:
    assert compatibility_headline(63) == (
        "취급주의 환장의 장난감",
        "편한 방식이 많이 달라요. 막 다루면 바로 티가 납니다.",
    )


@pytest.mark.parametrize(
    ("mbti", "compatible", "mismatched"),
    [
        (MbtiType.INTJ, MbtiType.ENFP, MbtiType.ESFP),
        (MbtiType.INTP, MbtiType.ENTJ, MbtiType.ESFJ),
        (MbtiType.ENTJ, MbtiType.INTP, MbtiType.ISFP),
        (MbtiType.ENTP, MbtiType.INFJ, MbtiType.ISFJ),
        (MbtiType.INFJ, MbtiType.ENTP, MbtiType.ESTP),
        (MbtiType.INFP, MbtiType.ENFJ, MbtiType.ESTJ),
        (MbtiType.ENFJ, MbtiType.INFP, MbtiType.ISTP),
        (MbtiType.ENFP, MbtiType.INTJ, MbtiType.ISTJ),
        (MbtiType.ISTJ, MbtiType.ESFP, MbtiType.ENFP),
        (MbtiType.ISFJ, MbtiType.ESTP, MbtiType.ENTP),
        (MbtiType.ESTJ, MbtiType.ISFP, MbtiType.INFP),
        (MbtiType.ESFJ, MbtiType.ISTP, MbtiType.INTP),
        (MbtiType.ISTP, MbtiType.ESFJ, MbtiType.ENFJ),
        (MbtiType.ISFP, MbtiType.ESTJ, MbtiType.ENTJ),
        (MbtiType.ESTP, MbtiType.ISFJ, MbtiType.INFJ),
        (MbtiType.ESFP, MbtiType.ISTJ, MbtiType.INTJ),
    ],
)
def test_builds_one_matching_and_one_mismatched_card_from_the_fixed_table(
    mbti: MbtiType,
    compatible: MbtiType,
    mismatched: MbtiType,
) -> None:
    friends = build_compatible_friends(mbti)

    assert len(friends) == 2
    assert [friend.character_id for friend in friends] == [
        CHARACTERS[compatible].code,
        CHARACTERS[mismatched].code,
    ]
    assert [friend.badge for friend in friends] == [
        "환상의 장난감",
        "환장의 장난감",
    ]
    assert [friend.description for friend in friends] == [
        COMPATIBLE_FRIEND_DESCRIPTION[mbti],
        MISMATCHED_FRIEND_DESCRIPTION[mbti],
    ]
    assert all(friend.image_url.startswith("/assets/characters/") for friend in friends)


def test_defines_friend_descriptions_for_every_mbti() -> None:
    assert set(COMPATIBLE_FRIEND_DESCRIPTION) == set(MbtiType)
    assert set(MISMATCHED_FRIEND_DESCRIPTION) == set(MbtiType)
    descriptions = (
        *COMPATIBLE_FRIEND_DESCRIPTION.values(),
        *MISMATCHED_FRIEND_DESCRIPTION.values(),
    )
    assert all("당신" in description for description in descriptions)
    assert all(description.endswith("요.") for description in descriptions)
