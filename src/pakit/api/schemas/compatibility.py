from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .image_urls import absolute_image_url

COMPATIBILITY_RANKING_RESPONSE_EXAMPLE: dict[str, Any] = {
    "result_code": "aB3dE7_x",
    "total": 2,
    "rankings": [
        {
            "rank": 1,
            "result_code": "Fr13nd01",
            "nickname": "선우",
            "result_name": "품질보증 거부당한 곰인형",
            "noun": "곰인형",
            "character_id": "teddy_bear",
            "image_url": "https://api.pakit.kr/assets/characters/teddy_bear.png",
            "score": 91,
            "tested_at": "2026-08-27T12:30:00+09:00",
            "best_area": "conflict",
            "headline": "한정판 환상의 장난감",
            "preview": "설명 안 해도 알아들어요. 이런 조합 흔치 않습니다.",
        },
        {
            "rank": 2,
            "result_code": "Fr13nd02",
            "nickname": "지은",
            "result_name": "한번 돌면 멈추지 않는 팽이",
            "noun": "팽이",
            "character_id": "spinning_top",
            "image_url": "https://api.pakit.kr/assets/characters/spinning_top.png",
            "score": 84,
            "tested_at": "2026-08-27T11:20:00+09:00",
            "best_area": "pace",
            "headline": "호환성 좋은 장난감",
            "preview": "달라도 잘 맞물려요. 서로 애쓸 일이 적은 사이.",
        },
    ],
}

COMPATIBILITY_RESPONSE_EXAMPLE: dict[str, Any] = {
    "mine": {
        "nickname": "지은",
        "noun": "팽이",
        "character_id": "spinning_top",
        "image_url": "https://api.pakit.kr/assets/characters/spinning_top.png",
        "is_legacy": False,
    },
    "friend": {
        "nickname": "선우",
        "noun": "곰인형",
        "character_id": "teddy_bear",
        "image_url": "https://api.pakit.kr/assets/characters/teddy_bear.png",
        "is_legacy": False,
    },
    "headline": "호환성 좋은 장난감",
    "description": "달라도 잘 맞물려요. 서로 애쓸 일이 적은 사이.",
    "synergy": {
        "score": 80,
        "title": "케미 게이지",
        "description": "닮은 부분은 편안하고, 다른 부분은 서로의 빈틈을 채워줘요.",
        "tags": ["아이디어가 통해요"],
    },
    "details": [
        {
            "key": "distance",
            "score": 72,
            "title": "우리 사이의 거리감",
            "label": "조금 맞춰가면 돼요",
            "description": (
                "지은님은 각자의 시간을 보장받을수록 편하고, 선우님은 자주 연결될수록 "
                "안심해요. 애정의 크기보다 편한 간격이 다른 사이예요."
            ),
        },
        {
            "key": "conflict",
            "score": 68,
            "title": "서운함을 푸는 속도",
            "label": "조금 맞춰가면 돼요",
            "description": (
                "지은님은 바로 확인해야 마음이 놓이고, 선우님은 생각을 정리할 시간이 "
                "필요해요. 질문은 공격이 아니고 침묵은 회피가 아니에요."
            ),
        },
        {
            "key": "care",
            "score": 84,
            "title": "마음을 주고받는 방식",
            "label": "서로의 위로법을 알아가요",
            "description": (
                "지은님은 같이 웃으며 분위기를 바꿀 때 마음이 풀리고, 선우님은 혼자 정리할 "
                "시간을 받을 때 마음이 풀려요. 서로 원하는 위로를 미리 말해두면 애정이 "
                "엇갈리지 않아요."
            ),
        },
        {
            "key": "pace",
            "score": 91,
            "title": "함께 노는 방식",
            "label": "자연스럽게 맞아요",
            "description": (
                "지은님은 새로운 곳에서 사람들과 어울릴 때 신나고, 선우님은 익숙한 곳에서 "
                "조용히 보내야 편해요. 장소와 분위기를 하나씩 번갈아 맞춰주세요."
            ),
        },
    ],
    "tips": [
        {
            "target": "mine",
            "character_id": "spinning_top",
            "image_url": "https://api.pakit.kr/assets/characters/spinning_top.png",
            "title": "지은님에게",
            "description": "가끔은 선우님이 좋아하는 단골 코스에서 둘만 조용히 보내보세요!",
        },
        {
            "target": "friend",
            "character_id": "teddy_bear",
            "image_url": "https://api.pakit.kr/assets/characters/teddy_bear.png",
            "title": "선우님에게",
            "description": (
                "가끔은 지은님이 가보고 싶어 한 새로운 곳으로 먼저 연락해 불러내보세요!"
            ),
        },
    ],
    "relationship_tip": {
        "title": "더 오래 잘 지내려면",
        "description": (
            '지은님과 선우님은 노는 방식이 비슷해서, "어디 갈래?" 한마디면 바로 약속이 '
            '잡혀요. 바쁠 땐 "나 오늘 정신없어" 한마디만 남겨두면, 답장이 늦어도 서로 '
            "불안해하지 않아요."
        ),
    },
    "relationship_report": {
        "status": "NOT_PURCHASED",
    },
}


class CompatibilityPersonOutput(BaseModel):
    """궁합 화면 상단에 표시할 한 사람의 결과 요약입니다."""

    nickname: str = Field(description="화면에 표시할 닉네임")
    noun: str = Field(description="테스트 결과 장난감 명사")
    character_id: str = Field(description="캐릭터 이미지 매핑용 고정 ID")
    image_url: str = Field(description="서버가 제공하는 캐릭터 이미지 절대 URL")
    is_legacy: bool = Field(description="원본 응답 기록이 없어 일부 기능이 제한되는 옛날 결과")
    gender: str | None = Field(
        default=None,
        description="테스트에서 본인이 고른 성별. 묻기 전에 만들어진 결과에는 없다.",
    )


class SynergyOutput(BaseModel):
    """두 사람이 함께 있을 때의 시너지입니다."""

    score: int = Field(ge=0, le=100, description="최종 궁합 점수")
    title: str = Field(description="고정 시너지 제목 '케미 게이지'")
    description: str = Field(description="최종 궁합 점수 구간별 설명")
    tags: list[str] = Field(
        min_length=1,
        max_length=1,
        description="MBTI 조합 태그. 총점 구간 태그는 헤드라인과 겹쳐 내리지 않는다",
    )


class CompatibilityTipOutput(BaseModel):
    """두 사람 중 한 명에게 전달할 관계 팁입니다."""

    target: Literal["mine", "friend"] = Field(description="팁을 전달할 대상")
    character_id: str = Field(description="팁 이미지 매핑용 캐릭터 ID")
    image_url: str = Field(description="팁에 표시할 캐릭터 이미지 절대 URL")
    title: str = Field(description="팁 제목")
    description: str = Field(description="팁 설명")


class CompatibilityDetailOutput(BaseModel):
    """두 사람의 관계를 한 가지 관점에서 비교한 상세 분석입니다."""

    key: Literal["distance", "conflict", "care", "pace"] = Field(
        description="상세 분석 영역의 고정 ID"
    )
    score: int = Field(ge=0, le=100, description="해당 영역의 궁합 점수")
    title: str = Field(description="상세 분석 제목")
    label: str = Field(description="점수 구간을 직관적으로 설명하는 라벨")
    description: str = Field(description="두 사람의 실제 차이와 관계 장면을 설명하는 문장")


class RelationshipTipOutput(BaseModel):
    """관계를 오래 유지하기 위한 공통 팁입니다."""

    title: str = Field(description="공통 팁 제목")
    description: str = Field(description="공통 팁 설명")


class RelationshipReportAccessOutput(BaseModel):
    """현재 사용자와 이 궁합 조합의 유료 관계 설명서 접근 상태입니다."""

    status: Literal[
        "LOGIN_REQUIRED",
        "NOT_PURCHASED",
        "PAID_PENDING_REPORT",
        "READY",
    ] = Field(description="현재 사용자에게 적용되는 유료 관계 설명서 상태")
    order_id: str | None = Field(default=None, description="승인된 결제 주문 ID")
    report_code: str | None = Field(default=None, description="생성 완료된 관계 설명서 코드")


class CompatibilityOutput(BaseModel):
    """저장된 두 테스트 결과로 계산한 친구 궁합입니다."""

    model_config = ConfigDict(json_schema_extra={"example": COMPATIBILITY_RESPONSE_EXAMPLE})

    mine: CompatibilityPersonOutput = Field(description="내 테스트 결과 요약")
    friend: CompatibilityPersonOutput = Field(description="친구 테스트 결과 요약")
    headline: str = Field(description="궁합 결과 제목")
    description: str = Field(description="궁합 결과 한 줄 설명")
    synergy: SynergyOutput = Field(description="두 사람이 만드는 시너지")
    details: list[CompatibilityDetailOutput] = Field(
        min_length=4,
        max_length=4,
        description="거리감·갈등·위로·행동 리듬 상세 분석 4개",
    )
    tips: list[CompatibilityTipOutput] = Field(
        min_length=2,
        max_length=2,
        description="상대의 가장 극단적인 성향 축을 기준으로 각 사람에게 전달할 팁 2개",
    )
    relationship_tip: RelationshipTipOutput = Field(description="오래 지내기 위한 공통 팁")
    relationship_report: RelationshipReportAccessOutput = Field(
        description="현재 로그인 사용자와 이 순서의 결과 코드 조합에 대한 유료 설명서 상태"
    )

    @classmethod
    def from_domain_payload(
        cls,
        payload: dict[str, Any],
        *,
        public_base_url: str,
        relationship_report: dict[str, Any],
    ) -> "CompatibilityOutput":
        payload["mine"]["image_url"] = absolute_image_url(
            payload["mine"]["image_url"], public_base_url=public_base_url
        )
        payload["friend"]["image_url"] = absolute_image_url(
            payload["friend"]["image_url"], public_base_url=public_base_url
        )
        for tip in payload["tips"]:
            tip["image_url"] = absolute_image_url(tip["image_url"], public_base_url=public_base_url)
        payload["relationship_report"] = relationship_report
        return cls.model_validate(payload)


class CompatibilityRankingItemOutput(BaseModel):
    """한 사람의 케미 랭킹 표시 정보입니다."""

    rank: int = Field(ge=1, description="동점자는 같은 값을 갖는 케미 순위")
    result_code: str = Field(
        min_length=8,
        max_length=8,
        pattern=r"^[A-Za-z0-9_-]{8}$",
        description="랭킹 상대의 결과 코드",
    )
    nickname: str | None = Field(description="상대의 표시 이름. 이전 결과에는 없을 수 있음")
    result_name: str = Field(description="상대의 형용사와 장난감 명사를 합친 결과명")
    noun: str = Field(description="상대의 장난감 명사")
    character_id: str = Field(description="상대 캐릭터 이미지 매핑용 고정 ID")
    image_url: str = Field(description="상대 캐릭터 이미지 절대 URL")
    score: int = Field(ge=0, le=100, description="해당 상대와의 최신 궁합 점수")
    tested_at: datetime = Field(description="해당 상대와 마지막으로 궁합을 완료한 시각")
    headline: str | None = Field(description="최신 궁합 점수에 해당하는 케미 제목")
    preview: str | None = Field(
        description="최신 궁합 점수에 해당하는 케미 설명. 분석 불가 시 null"
    )
    best_area: Literal["distance", "conflict", "care", "pace"] = Field(
        description=(
            "두 사람이 가장 잘 맞는 영역(장난감 지도의 구역). 현재 규칙으로 계산하며 동점이면 "
            "distance → conflict → care → pace 순서의 앞쪽. "
            "궁합 프로필이 없으면 성향 점수 차이가 가장 작은 구역"
        )
    )


class CompatibilityRankingOutput(BaseModel):
    """한 결과 코드와 케미 테스트를 완료한 상대의 점수 랭킹입니다."""

    model_config = ConfigDict(json_schema_extra={"example": COMPATIBILITY_RANKING_RESPONSE_EXAMPLE})

    result_code: str = Field(
        min_length=8,
        max_length=8,
        pattern=r"^[A-Za-z0-9_-]{8}$",
        description="랭킹 기준이 되는 내 결과 코드",
    )
    total: int = Field(ge=0, description="랭킹에 포함된 고유 상대 수")
    rankings: list[CompatibilityRankingItemOutput] = Field(
        description="점수 내림차순의 고유 상대 목록"
    )


class ReportPurchaseClickInput(BaseModel):
    """관계 설명서 결제 버튼 클릭 기록 요청입니다."""

    mine: str = Field(min_length=1, max_length=8, description="내 테스트 결과 코드")
    friend: str = Field(min_length=1, max_length=8, description="친구 테스트 결과 코드")
