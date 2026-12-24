"""개인 유료판. 상황별 행동과 선호를 담은 고정 문구를 조합한다."""

from html import escape
from importlib.resources import files

from pakit.domain.assessment_submission import AssessmentSubmission, AxisScoresData
from pakit.services.assessment_classifier import classify_submission
from pakit.services.submission_service import validate_submission

PROFILE_VERSION = "personal-profile-v3"
PROMPT_VERSION = "personal-prompt-v15"

# 행동과 선호를 전달하고 동기와 관계에 대한 해석은 모델에 맡긴다.
CHOICES = {
    "step1.q01": {
        "decision": "친구들이 결정을 앞두고 자신에게 의견을 묻는다고 느낀다.",
        "worries": "친구들이 고민을 털어놓고 싶을 때 자신을 찾는다고 느낀다.",
        "hangout": "친구들이 함께 놀 사람을 찾을 때 자신을 떠올린다고 느낀다.",
        "information": "친구들이 필요한 정보가 있을 때 자신에게 물어본다고 느낀다.",
    },
    "step1.q02": {
        "organize_and_coordinate": "여럿이 모이면 각자의 의견을 정리하고 방향을 잡는다.",
        "lift_mood": "모임 분위기가 어색하면 먼저 농담을 건넨다.",
        "make_it_happen": "여럿이 모이면 재미있어 보이는 일을 먼저 시작한다.",
        "care_for_others": "모임에서 친구들이 뭘 좋아하는지 먼저 묻고 챙긴다.",
    },
    "step1.q05": {
        "after_waking": "잠에서 막 깬 직후에는 방해받고 싶지 않다.",
        "during_meal": "식사할 때만큼은 방해받고 싶지 않다.",
        "after_work": "퇴근 직후에는 방해받고 싶지 않다.",
        "late_night": "늦은 밤 혼자 감상에 잠길 때는 방해받고 싶지 않다.",
    },
    "step1.q06": {
        "rush": "누군가 재촉할 때 특히 화가 난다.",
        "interrupt": "상대가 말을 끝까지 듣지 않고 끊을 때 특히 화가 난다.",
        "take_food": "누군가 자기 음식을 마음대로 가져가 먹으면 특히 화가 난다.",
        "arrive_late": "상대가 약속 시간에 늦을 때 특히 화가 난다.",
        "nag": "잔소리를 들을 때 특히 화가 난다.",
        "change_plan": "다른 사람이 자신의 계획을 바꿀 때 특히 화가 난다.",
    },
    "step1.q07": {
        "sleep_until_noon": "기다리던 휴일에는 한낮까지 푹 자고 싶어 한다.",
        "morning_run": "휴일에는 아침부터 달리며 하루를 시작하고 싶어 한다.",
        "brunch_cafe": "휴일에는 느긋하게 외식을 하며 하루를 시작하고 싶어 한다.",
        "stay_in_bed": "기다리던 휴일에는 눈을 뜬 뒤에도 한동안 누워 있고 싶어 한다.",
        "watch_streaming": "휴일에는 미뤄 둔 영화나 드라마부터 보고 싶어 한다.",
        "self_development": "휴일에는 자기계발에 먼저 시간을 쓰고 싶어 한다.",
    },
    "step1.q08": {
        "go_to_bed": "저녁 약속이 갑자기 취소되면 바로 집에서 쉬고 싶어 한다.",
        "contact_others": "저녁 약속이 갑자기 취소되면 함께 시간을 보낼 다른 친구를 찾는다.",
        "eat_alone": "저녁 약속이 갑자기 취소돼도 혼자라도 외식을 한다.",
        "go_for_drive": (
            "저녁 약속이 갑자기 취소되면 가 보지 않은 곳으로 즉흥적으로 떠나고 싶어 한다."
        ),
    },
    "step1.q11": {
        "curiosity": "쉬려던 주말에도 새로 알게 된 장소가 궁금하면 찾아간다.",
        "needed_by_someone": "쉬려던 주말에도 친구가 꼭 자신을 찾으면 나간다.",
        "clear_goal": (
            "쉬려던 주말에도 목표를 이루기까지 한 가지 일만 남았다면 마무리하러 나간다."
        ),
        "responsibility": "쉬려던 주말에도 미리 한 약속을 지키기 위해 나간다.",
        "last_chance": "쉬려던 주말에도 그날만 가능한 기회라면 나간다.",
        "fun": "쉬려던 주말에도 재미있어 보이는 모임에는 나간다.",
    },
    "step1.q12": {
        "listen_to_me": "속상할 때는 친구가 차분히 이야기를 들어 주겠다고 하면 반갑다.",
        "take_me_out": "속상할 때는 친구가 맛있는 걸 먹으러 가자고 하면 반갑다.",
        "give_me_space": "속상할 때는 친구가 혼자 마음을 정리할 때까지 기다려 주면 반갑다.",
        "solve_together": "속상할 때는 친구가 함께 해결책을 찾자고 하면 반갑다.",
        "make_me_laugh": "속상할 때는 친구가 웃을 만한 걸 보내 주면 반갑다.",
    },
    "step2.q01": {
        "inspect_profile": "호감이 생기면 다가가기 전에 상대가 어떤 사람인지 먼저 살핀다.",
        "approach_directly": "호감이 생기면 먼저 만나자고 제안한다.",
    },
    "step2.q02": {
        "hint_and_wait": "서운한 말을 들으면 말없이 티를 내며 상대가 알아채길 기다린다.",
        "resolve_immediately": "서운한 말을 들으면 그 자리에서 무슨 뜻이었는지 묻는다.",
    },
    "step2.q03": {
        "rehearse_with_ai": "친구와 다툰 뒤에는 여러 번 조언을 구하며 보낼 말을 다듬는다.",
        "send_immediately": "친구와 다툰 뒤에는 보낼 말을 오래 고민하지 않고 바로 전한다.",
    },
    "step2.q05": {
        "share_everything": "가까운 사람과 사소한 일상까지 빠짐없이 나누고 싶어 한다.",
        "share_selectively": "가까운 사이에도 소소한 일상을 일일이 알릴 필요는 없다고 느낀다.",
    },
    "step2.q07": {
        "decorate_for_mood": (
            "혼자 살 공간을 꾸밀 때 작은 소품까지 골라 원하는 분위기를 내고 싶어 한다."
        ),
        "essentials_only": "혼자 살 공간에는 생활에 꼭 필요한 물건만 갖추면 충분하다고 느낀다.",
    },
    "step2.q08": {
        "express_with_words": "다정한 말과 표정, 적극적인 반응으로 애정을 표현한다.",
        "express_with_actions": (
            "말보다 상대에게 필요한 것을 슬쩍 챙기는 행동으로 애정을 표현한다."
        ),
    },
    "step2.q09": {
        "ruminate": "여럿이 나누는 대화에서 농담에 호응이 없으면 괜한 말을 했는지 곱씹는다.",
        "forget_quickly": "여럿이 나누는 대화에서 농담에 호응이 없어도 금방 잊는다.",
    },
    "step2.q10": {
        "order_familiar_menu": (
            "익숙한 곳에서는 새로 시도했다가 실망할까 봐 평소에 만족했던 것을 고른다."
        ),
        "try_new_menu": "익숙한 곳에 새로운 선택지가 생기면 한번 시도해 본다.",
    },
    "step2.q11": {
        "order_familiar_stores": "주문할 때는 직접 이용해 보고 만족한 몇 곳을 번갈아 찾는다.",
        "try_new_store": "다른 사람의 평가가 아직 없는 곳에서도 선뜻 주문한다.",
    },
    "step2.q12": {
        "press": (
            "판도라의 상자에 비유하면, '절대 열지 마'라는 말에 오히려 호기심이 커져 "
            "결국 뚜껑을 열어 보는 쪽을 택했다."
        ),
        "skip": (
            "판도라의 상자에 비유하면, '절대 열지 마'라는 말을 듣고 "
            "안에 뭐가 들었는지 궁금하더라도 뚜껑을 열지 않는 쪽을 택했다."
        ),
    },
}

# 각 문단은 상황이 다른 응답끼리 결합한다. 단순 누적 메시지 수(q06)는 제외한다.
GROUPS = (
    ("step1.q01", "step1.q02"),
    ("step2.q09", "step2.q02", "step2.q03"),
    ("step2.q01", "step2.q04", "step2.q05"),
    ("step2.q08", "step1.q12", "step1.q06"),
    ("step1.q07", "step1.q08", "step1.q11"),
    ("step1.q05", "step2.q07"),
    ("step2.q10", "step2.q11", "step2.q12"),
)


def build_personal_profile(submission: AssessmentSubmission) -> str:
    validate_submission(submission)
    fragments = {}
    for answer in submission.answers:
        if answer.question_id == "step2.q04":
            fragments[answer.question_id] = (
                "연애할 때 각자의 시간(0)과 늘 함께하는 시간(100) 사이에서 "
                f"{answer.value} 정도의 거리를 선호한다."
            )
        elif answer.question_id in CHOICES:
            fragments[answer.question_id] = CHOICES[answer.question_id][str(answer.value)]
    return "\n".join("- " + " ".join(fragments[qid] for qid in ids) for ids in GROUPS)


def _axis_summary(scores: AxisScoresData) -> str:
    # 결과 화면과 동일하게 50점은 오른쪽 방향으로 표기한다.
    axes = (
        (
            scores.attachment,
            "가까운 사이에도 각자의 시간을 중시하는",
            "함께 보내는 시간을 중시하는",
        ),
        (scores.expression, "마음을 표현하기 전에 신중히 살피는", "속마음을 직접 표현하는"),
        (scores.routine, "새로운 경험과 도전을 즐기는", "익숙하고 안정적인 선택을 선호하는"),
        (scores.egen, "말보다 행동으로 마음을 전하는", "말과 표정으로 감정을 섬세하게 표현하는"),
    )
    return "\n".join(
        f"- {left if value < 50 else right} 성향이 {max(value, 100 - value)}%입니다."
        for value, left, right in axes
    )


def build_personal_prompt(submission: AssessmentSubmission) -> tuple[str, str]:
    profile = build_personal_profile(submission)
    root = files("pakit.prompts.personal")
    system = root.joinpath("system.md").read_text(encoding="utf-8").strip()
    template = root.joinpath("user-template.md").read_text(encoding="utf-8").strip()
    nickname = escape(" ".join(submission.nickname.split()), quote=False)
    gender_line = "{{nickname}}의 성별 : " + submission.gender + "\n" if submission.gender else ""
    user = (
        template.replace("{{behavior_profile}}", profile)
        .replace("{{axis_summary}}", _axis_summary(classify_submission(submission).axis_scores))
        .replace("{{gender_line}}\n", gender_line)
        .replace("{{mbti}}", submission.mbti.value)
        .replace("{{nickname}}", nickname)
    )
    return system, user
