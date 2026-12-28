from itertools import product

from pakit.domain.assessment_contract import ASSESSMENT_VERSION, QUESTION_CONTRACTS
from pakit.services.friend_chat import build_friend_chat, chat_from_responses

GROUPS = (
    ("step1.q07", "step1.q11"),
    ("step2.q09", "step2.q02", "step2.q03"),
    ("step1.q02", "step2.q05", "step2.q08"),
)
BASE = {
    "step1.q07": "stay_in_bed",
    "step1.q11": "last_chance",
    "step2.q09": "forget_quickly",
    "step2.q02": "resolve_immediately",
    "step2.q03": "send_immediately",
    "step1.q02": "make_it_happen",
    "step2.q05": "share_selectively",
    "step2.q08": "express_with_actions",
}


def test_each_bubble_only_changes_for_its_own_answers() -> None:
    original = build_friend_chat(BASE)
    assert original
    assert "알람 열 개" in original[0]
    assert "1분 차이" in original[1]
    assert "다음에 만날 때 꼭 사 들고 옴ㅋㅋ" in original[2]
    for i, questions in enumerate(GROUPS):
        choices = [QUESTION_CONTRACTS[q].allowed_values for q in questions]
        lines = set()
        for values in product(*choices):
            chat = build_friend_chat(BASE | dict(zip(questions, values, strict=True)))
            assert chat and all(chat)
            assert chat[:i] + chat[i + 1 :] == original[:i] + original[i + 1 :]
            lines.add(chat[i])
        assert len(lines) == (24, 8, 16)[i]


def test_historical_chat_requires_supported_responses_and_ignores_order() -> None:
    rows = [{"question_id": k, "value": v} for k, v in reversed(BASE.items())]
    snapshot = {"assessment_version": ASSESSMENT_VERSION, "answers": rows}
    assert chat_from_responses(snapshot) == build_friend_chat(BASE)
    assert chat_from_responses(None) is None
    assert chat_from_responses({**snapshot, "assessment_version": "unknown"}) is None
    assert chat_from_responses({**snapshot, "answers": None}) is None
    assert chat_from_responses({**snapshot, "answers": rows[1:]}) is None
