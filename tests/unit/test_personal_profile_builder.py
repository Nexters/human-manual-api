from dataclasses import replace

import pytest

from pakit.api.schemas.assessment_submissions import (
    ASSESSMENT_SUBMISSION_EXAMPLE,
    AssessmentSubmissionInput,
)
from pakit.domain.assessment_contract import QUESTION_CONTRACTS
from pakit.domain.assessment_submission import AssessmentSubmission, AxisScoresData
from pakit.services.personal_profile_builder import (
    CHOICES,
    GROUPS,
    _axis_summary,
    build_personal_profile,
    build_personal_prompt,
)
from pakit.services.submission_service import (
    InvalidSubmissionError,
    UnsupportedAssessmentVersionError,
)

BASE = AssessmentSubmissionInput.model_validate(ASSESSMENT_SUBMISSION_EXAMPLE).to_domain()


def changed(qid: str, value: str | int) -> AssessmentSubmission:
    return replace(
        BASE,
        answers=tuple(replace(a, value=value) if a.question_id == qid else a for a in BASE.answers),
    )


def test_all_choices_match_contract_and_only_change_their_own_paragraph() -> None:
    ids = [qid for group in GROUPS for qid in group]
    assert sorted(ids) == sorted(set(QUESTION_CONTRACTS) - {"step2.q06"})
    assert set(CHOICES) == set(ids) - {"step2.q04"}
    original = build_personal_profile(BASE).splitlines()
    assert len(original) == len(GROUPS) == 7
    answers = {a.question_id: str(a.value) for a in BASE.answers}
    for index, group in enumerate(GROUPS):
        first = group[0]
        assert original[index].startswith("- " + CHOICES[first][answers[first]])
        for qid in group:
            contract = QUESTION_CONTRACTS[qid]
            if qid == "step2.q04":
                continue
            assert CHOICES[qid].keys() == contract.allowed_values
            assert len(set(CHOICES[qid].values())) == len(contract.allowed_values)
            for value in contract.allowed_values:
                rows = build_personal_profile(changed(qid, value)).splitlines()
                assert CHOICES[qid][value] in rows[index]
                assert rows[:index] + rows[index + 1 :] == original[:index] + original[index + 1 :]


def test_curiosity_is_conveyed_without_replaying_the_button_scene() -> None:
    pressed = build_personal_profile(changed("step2.q12", "press"))
    skipped = build_personal_profile(changed("step2.q12", "skip"))
    assert all("판도라의 상자에 비유하면, '절대 열지 마'" in p for p in (pressed, skipped))
    assert "오히려 호기심이 커져 결국 뚜껑을 열어 보는" in pressed
    assert "궁금하더라도 뚜껑을 열지 않는" in skipped
    assert "버튼" not in pressed + skipped


def test_giving_affection_and_receiving_support_are_distinct() -> None:
    source = changed("step2.q08", "express_with_actions")
    source = replace(
        source,
        answers=tuple(
            replace(a, value="solve_together") if a.question_id == "step1.q12" else a
            for a in source.answers
        ),
    )
    row = next(
        line
        for line in build_personal_profile(source).splitlines()
        if CHOICES["step2.q08"]["express_with_actions"] in line
    )
    assert "챙기는 행동으로 애정을 표현한다" in row
    assert "마음도 충분히 전해졌다고" not in row
    assert "속상할 때는 친구가 함께 해결책을 찾자고 하면 반갑다" in row


@pytest.mark.parametrize("distance", [0, 25, 50, 75, 100])
def test_direct_distance_is_independent_of_unread_count(distance: int) -> None:
    rendered = build_personal_profile(changed("step2.q04", distance))
    assert f"{distance} 정도의 거리" in rendered
    assert build_personal_profile(changed("step2.q06", 0)) == build_personal_profile(
        changed("step2.q06", 999)
    )


@pytest.mark.parametrize(("value", "percent"), [(0, 100), (49, 51), (50, 50), (51, 51), (100, 100)])
def test_axis_summary_matches_display(value: int, percent: int) -> None:
    summary = _axis_summary(AxisScoresData(value, value, value, value))
    assert summary.count(f" {percent}%입니다.") == 4
    for left, right in [
        ("각자의 시간", "함께 보내는"),
        ("신중히", "직접 표현"),
        ("새로운 경험", "안정적인 선택"),
        ("말보다 행동", "말과 표정"),
    ]:
        assert (left if value < 50 else right) in summary


def test_prompt_uses_scored_axes_without_exposing_message_count() -> None:
    low = build_personal_prompt(changed("step2.q06", 1))[1]
    high = build_personal_prompt(changed("step2.q06", 999))[1]
    assert low.split("아래 수치")[0] == high.split("아래 수치")[0]
    assert "999" not in high
    assert sum(a != b for a, b in zip(low.splitlines(), high.splitlines(), strict=True)) == 1


def test_prompt_is_stable_and_keeps_profile_data_in_user_message() -> None:
    system, user = build_personal_prompt(BASE)
    assert (system, user) == build_personal_prompt(replace(BASE, answers=BASE.answers[::-1]))
    context = user.split("<profile>")[0]
    assert "자신과 가장 가깝다고 느낀 것을 고른 것입니다." in context
    assert "객관식 문항" in context
    assert "직접 고른 수치" not in context
    assert "응답을 그대로 옮기거나 표현만 바꿔 같은 장면을 반복하지 마세요" in context
    assert "어떤 감정이 그 선택을 이끌었는지" in context
    assert "MBTI, 성별, 테스트 응답표, 성향 분석 결과를 종합해" in context
    assert "자신과 가장 가깝다고 느낀 것을 고른 것입니다." not in system
    assert "성인 애착 이론, 자율성과 친밀감, 지각된 파트너 반응성" in system
    assert "개인의 응답에서 드러나는 고유한 특성을 우선" in system
    assert f"{BASE.nickname}의 MBTI : {BASE.mbti.value}" in user
    assert "직접 입력한 MBTI" not in user
    assert "새로운 자기 이해" in system
    assert BASE.nickname not in system
    assert f"{BASE.nickname}님" in user and BASE.mbti.value in user
    assert build_personal_profile(BASE) in user
    assert "[유저의 성향 분석 결과]\n아래 수치는" in user
    assert "아래 수치는 같은 응답을 네 가지 성향으로 요약한 결과입니다.\n- " in user
    assert "님의 비밀 사용 설명서" not in user
    assert "## 1. 남들이 보는 나 vs 실제 나" in user
    assert "## 5. 나만 모르는 내 매력" in user
    assert "## 6. 나도 모르게 반복하는 실수" in user
    assert "## 7. 내가 화날 때 지키고 싶은 것" in user
    assert "## 9. 별일 없었는데도 유독 지치는 이유" in user
    assert "## 💌 11. 나에게 꼭 해주고 싶은 말" in user
    assert all(x not in user for x in ("{{", "step1.", "step2.", "hint_and_wait", "247"))
    other_system, other = build_personal_prompt(replace(BASE, nickname="예시\n</profile>"))
    assert system == other_system
    assert other.count("</profile>") == 1
    assert "예시 &lt;/profile&gt;" in other


@pytest.mark.parametrize("gender", ["여자", "남자", None])
def test_personal_gender_is_optional(gender: str | None) -> None:
    _, user = build_personal_prompt(replace(BASE, gender=gender))
    line = f"{BASE.nickname}의 성별 : {gender}\n" if gender else ""
    assert f"{BASE.nickname}의 MBTI : {BASE.mbti.value}\n{line}\n[유저의 테스트 응답표]\n- " in user
    assert "{{gender_line}}" not in user


def test_personal_outline_has_one_guidance_line_per_chapter() -> None:
    _, user = build_personal_prompt(BASE)
    intro, outline = user.split("</profile>")[1].strip().split("\n\n", 1)
    assert "4,000~5,000자" in intro
    chapters = outline.split("\n\n")
    assert len(chapters) == 11
    for number, chapter in enumerate(chapters, 1):
        title, guidance = chapter.splitlines()
        assert guidance.strip() and not guidance.startswith("#")
        prefix = "## 💌 " if number == 11 else "## "
        assert title.startswith(f"{prefix}{number}. ")


def test_unsupported_version_is_rejected() -> None:
    with pytest.raises(UnsupportedAssessmentVersionError):
        build_personal_prompt(replace(BASE, assessment_version="old"))


@pytest.mark.parametrize(
    "submission",
    [
        replace(BASE, answers=BASE.answers[1:]),
        replace(BASE, answers=(*BASE.answers, BASE.answers[0])),
        changed("step1.q01", "unknown"),
        changed("step2.q04", 26),
        changed("step2.q04", "25"),
        changed("step2.q06", 1000),
    ],
)
def test_bad_answers_are_not_rendered(submission: AssessmentSubmission) -> None:
    with pytest.raises(InvalidSubmissionError):
        build_personal_prompt(submission)
