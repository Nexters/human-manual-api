"""친구들이 나누는 가상 대화. 각 줄은 서로 겹치지 않는 문항으로 고른다."""

from typing import Any

from pakit.domain.assessment_contract import ASSESSMENT_VERSION

Chat = tuple[str, str, str]

# 쉬는 날의 첫 일정 + 집 밖으로 나가게 만드는 이유
_WEEKEND = {
    "sleep_until_noon": "bed",
    "stay_in_bed": "bed",
    "watch_streaming": "screen",
    "morning_run": "goal",
    "self_development": "goal",
    "brunch_cafe": "brunch",
}
_OUTING = {
    ("bed", "curiosity"): (
        "얘 일어났냐고 물으면 답 없는데 새로 생긴 데 사진 보내면 바로 위치 물어봄ㅋㅋ"
    ),
    ("bed", "needed_by_someone"): (
        "얘 자다 깬 목소리로 '왜 전화했어' 하더니 밤길 혼자 걷기 무섭다니까 집 앞까지 마중 나옴ㅠㅠ"
    ),
    ("bed", "clear_goal"): (
        "얘 이불 덮고 누웠다가도 오늘 할 일에 '분리수거' 하나 남아 있으면 다시 옷 입고 나감ㅋㅋ"
    ),
    ("bed", "responsibility"): (
        "얘 주말엔 낮 12시까지 자면서 나 공항 데려다주기로 "
        "한 날은 새벽 5시에 우리 집 앞에 와 있었음ㅠㅠ"
    ),
    ("bed", "last_chance"): (
        "얘 깨울 땐 알람 열 개보다 '네가 보고 싶다던 영화 오늘이 마지막 상영이래'가 더 잘 먹힘ㅋㅋ"
    ),
    ("bed", "fun"): ("얘 잔다더니 단톡에 우리 노는 영상 올라온 지 3초 만에 어디냐고 물어봄ㅋㅋ"),
    ("screen", "curiosity"): (
        "얘랑 드라마 보다가 '저거 맛있겠다' 했더니 다음 장면 넘어가기 전에 식당 주소 보내줌ㅋㅋ"
    ),
    ("screen", "needed_by_someone"): (
        "얘 드라마 보면서 쉰다더니 내가 '나 헤어졌어'라고 톡 보내자마자 택시 타고 우리 집 옴ㅠㅠ"
    ),
    ("screen", "clear_goal"): (
        "얘 설거지 다 하고 드라마 틀었는데 방에 컵 하나 남은 거 보더니 또 멈추고 씻으러 감ㅋㅋ"
    ),
    ("screen", "responsibility"): (
        "얘 나랑 한 약속 늦을까 봐 추리 드라마에서 '범인은…' 하는 순간에 끄고 나왔대ㅋㅋ"
    ),
    ("screen", "last_chance"): (
        "얘 오늘은 집에서 드라마만 본다더니 오늘까지만 파는 "
        "빵 사겠다고 나와서 줄 서면서 드라마 봄ㅋㅋ"
    ),
    ("screen", "fun"): (
        "얘 드라마 보면서 쉴 거라더니 우리 한강에서 치킨 먹는다고 하니까 바로 옴ㅋㅋ"
    ),
    ("goal", "curiosity"): (
        "얘한테 새로 생긴 카페 가자고 했더니 아침 운동 끝나고 벌써 거기서 커피 마시고 있대ㅋㅋ"
    ),
    ("goal", "needed_by_someone"): (
        "얘 오늘 바빠서 못 만난다더니 나 이삿짐 혼자 싼다니까 박스 들고 우리 집 옴ㅠㅠ"
    ),
    ("goal", "clear_goal"): (
        "얘 오늘 할 일 다 끝났다고 신나서 내일 할 일 하나 더 하는 거 진짜 이해 안 됨ㅋㅋ"
    ),
    ("goal", "responsibility"): (
        "얘 오후에 우리랑 놀기로 했다고 평소엔 저녁에 하던 운동을 아침 6시에 끝내고 옴ㅋㅋ"
    ),
    ("goal", "last_chance"): (
        "오늘이 전시 마지막 날이라 같이 가자고 전화했더니 얘 벌써 운동 끝내고 미술관 앞이래ㅋㅋ"
    ),
    ("goal", "fun"): (
        "얘 내일 아침에 일찍 일어나야 된다고 1차만 한다더니 지금 3차 갈 데 찾는 중ㅋㅋ"
    ),
    ("brunch", "curiosity"): (
        "얘 커피 다 마시고 나오자마자 옆에 새로 생긴 카페 보고 '한 잔 더 마실 수 있지?' 이럼ㅋㅋ"
    ),
    ("brunch", "needed_by_someone"): (
        "나 혼자 밥 먹기 싫다니까 얘 방금 브런치 먹고도 "
        "'그건 아침이고 점심은 아직이지' 이러고 나옴ㅠㅠ"
    ),
    ("brunch", "clear_goal"): (
        "얘 카페 쿠폰 한 칸만 더 채우면 커피 공짜라고 배부르다는 나한테 굳이 한 잔 사 줌ㅋㅋ"
    ),
    ("brunch", "responsibility"): (
        "아침부터 비 쏟아져서 얘한테 브런치 약속 미룰까 "
        "했더니 벌써 카페에서 내 자리까지 잡아 놨대ㅋㅋ"
    ),
    ("brunch", "last_chance"): (
        "얘 주말엔 점심 전에 절대 안 만나 주더니 딸기 "
        "케이크 오늘까지만 판다니까 카페 문 열기도 전에 와 있음ㅋㅋ"
    ),
    ("brunch", "fun"): (
        "얘랑 아침에 커피 한 잔 마시자고 만났다가 수다 떠느라 저녁까지 같이 먹음ㅋㅋ"
    ),
}

# 농담에 반응이 없을 때 + 서운함을 드러내는 방식 + 다툰 뒤 메시지
_REACTION = {
    ("ruminate", "hint_and_wait", "rehearse_with_ai"): (
        "얘한테 '나한테 서운한 거 있어?' 보냈는데 한참 입력 중이더니 겨우 온 답이 '아니야..ㅠ'"
    ),
    ("ruminate", "hint_and_wait", "send_immediately"): (
        "얘 삐졌는지 보려면 ㅋㅋ 개수 보면 됨 평소엔 열 개씩 보내다가 삐지면 '응ㅋㅋ' 옴"
    ),
    ("ruminate", "resolve_immediately", "rehearse_with_ai"): (
        "얘 아까 내 농담에 '그건 좀 심했다' 해놓고 집 가서 '나 때문에 분위기 싸해졌어?' 하고 톡 옴"
    ),
    ("ruminate", "resolve_immediately", "send_immediately"): (
        "얘 서운한 거 그 자리에서 다 얘기하고 집 가는 길에 "
        "꼭 나한테 '근데 나 아까 너무 세게 말했나?' 이럼"
    ),
    ("forget_quickly", "hint_and_wait", "rehearse_with_ai"): (
        "얘 아까 다 같이 놀릴 땐 웃고 넘기더니 밤에 "
        "나한테만 '근데 너 아까 그 말 진심이었어?' 하고 톡 오더라"
    ),
    ("forget_quickly", "hint_and_wait", "send_immediately"): (
        "얘한테 '삐졌어?' 하면 아니래 근데 '진짜 안 "
        "삐졌어?' 하면 서운했던 거 카톡으로 여덟 개 옴ㅋㅋ"
    ),
    ("forget_quickly", "resolve_immediately", "rehearse_with_ai"): (
        "얘 만나면 대놓고 서운하다고 하면서 톡 보낼 땐 "
        "'알겠어.' 뒤에 점 빼야 덜 화나 보이냐고 물어봄ㅋㅋ"
    ),
    ("forget_quickly", "resolve_immediately", "send_immediately"): (
        "얘랑 싸우면 '너 아까 왜 그랬어?'랑 '근데 우리 저녁 뭐 먹어?'가 1분 차이로 옴ㅋㅋ"
    ),
}

# 모임에서의 역할 + 일상 공유 + 애정 표현
_AFFECTION = {
    ("organize_and_coordinate", "share_selectively", "express_with_actions"): (
        "얘가 맨날 우리 동네에서 만나자는 게 내 막차 "
        "걱정돼서였대 정작 자긴 버스 두 번 갈아타면서ㅠㅠ"
    ),
    ("organize_and_coordinate", "share_selectively", "express_with_words"): (
        "얘 단톡엔 '토요일에 보자' 한마디 해놓고 나한테만 "
        "따로 '너 올 수 있는 날로 잡았어' 이러더라ㅠㅠ"
    ),
    ("organize_and_coordinate", "share_everything", "express_with_actions"): (
        "얘 내 면접 끝나자마자 전화해 주려고 알람까지 맞춰 놨대 나 진짜 감동받았잖아ㅠㅠ"
    ),
    ("organize_and_coordinate", "share_everything", "express_with_words"): (
        "나 그날 못 간다니까 얘가 '너 빠지면 뭔 재미야' 하더니 바로 단톡에 날짜 투표 다시 올림ㅠㅠ"
    ),
    ("lift_mood", "share_selectively", "express_with_actions"): (
        "얘 아까 다들 웃기느라 바쁜 줄 알았는데 집 갈 때 '너 오늘 한 번도 안 웃더라' 해서 울컥함"
    ),
    ("lift_mood", "share_selectively", "express_with_words"): (
        "얘 맨날 장난치면서 진짜 고맙다는 말은 꼭 둘만 남았을 때 하더라"
    ),
    ("lift_mood", "share_everything", "express_with_actions"): (
        "나 힘들다니까 얘가 매일 웃긴 영상 보냈는데 나 이제 괜찮다고 한 날부터 딱 끊김ㅋㅋ"
    ),
    ("lift_mood", "share_everything", "express_with_words"): (
        "얘 내 재미없는 얘기에도 웃어줘서 나 한동안 내가 진짜 웃긴 줄 알았잖아"
    ),
    ("make_it_happen", "share_selectively", "express_with_actions"): (
        "얘 관심 없는 척은 다 하면서 좋아하는 사람이 먹고 "
        "싶다고 한 거 다음에 만날 때 꼭 사 들고 옴ㅋㅋ"
    ),
    ("make_it_happen", "share_selectively", "express_with_words"): (
        "얘가 밥 먹자길래 '애들도 부를까?' 했더니 '아니 "
        "오늘은 너랑 둘이 먹고 싶어' 이래서 좀 설렜잖아"
    ),
    ("make_it_happen", "share_everything", "express_with_actions"): (
        "얘가 맨날 뜬금없이 보내는 여행 영상들 있잖아 다 내가 한번 가보고 싶다고 한 데더라ㅠㅠ"
    ),
    ("make_it_happen", "share_everything", "express_with_words"): (
        "얘랑 놀고 집에 가는데 내 농담 생각나서 버스에서 혼자 또 터졌다고 톡 옴ㅋㅋ"
    ),
    ("care_for_others", "share_selectively", "express_with_actions"): (
        "나 반년 전에 비싸서 내려놓은 가방을 얘가 생일 선물로 줬는데 포장 뜯다가 울 뻔했잖아"
    ),
    ("care_for_others", "share_selectively", "express_with_words"): (
        "얘 평소엔 일주일씩 연락 없다가도 나 면접 보는 날엔 "
        "알람 울리기도 전에 '너 오늘 무조건 붙어' 톡 옴ㅠㅠ"
    ),
    ("care_for_others", "share_everything", "express_with_actions"): (
        "나 복숭아 먹고 싶다고 딱 한 번 말했는데 얘가 "
        "양손에 복숭아 들고 우리 집 앞에 서 있어서 좀 설렜잖아ㅋㅋ"
    ),
    ("care_for_others", "share_everything", "express_with_words"): (
        "나 좋은 일 생기면 얘한테 제일 먼저 전화함 나보다 더 신나서 소리 질러주거든ㅋㅋ"
    ),
}


def build_friend_chat(answers: dict[str, str]) -> Chat | None:
    try:
        return (
            _OUTING[_WEEKEND[answers["step1.q07"]], answers["step1.q11"]],
            _REACTION[answers["step2.q09"], answers["step2.q02"], answers["step2.q03"]],
            _AFFECTION[answers["step1.q02"], answers["step2.q05"], answers["step2.q08"]],
        )
    except KeyError:
        return None


def chat_from_responses(snapshot: dict[str, Any] | None) -> Chat | None:
    if not snapshot or snapshot.get("assessment_version") != ASSESSMENT_VERSION:
        return None
    rows = snapshot.get("answers")
    if not isinstance(rows, list):
        return None
    return build_friend_chat(
        {
            row["question_id"]: row["value"]
            for row in rows
            if isinstance(row, dict)
            and isinstance(row.get("question_id"), str)
            and isinstance(row.get("value"), str)
        }
    )


def eligible_room(chat_type: str, single: bool) -> bool:
    return not single and chat_type in {
        "DirectChat",
        "MultiChat",
        "OpenDirectChat",
        "OpenMultiChat",
    }


CHAT_LIMIT = 3
