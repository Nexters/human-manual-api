from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field

from pakit.api.dependencies import DatabaseSession, get_result_repository
from pakit.api.schemas.auth import ResultCode
from pakit.core.config import Settings, get_settings
from pakit.core.kakao_shares import credit_share, credited_shares
from pakit.services.friend_chat import CHAT_LIMIT, eligible_room
from pakit.services.result_repository import ResultRepository

router = APIRouter(tags=["Test"])
Config = Annotated[Settings, Depends(get_settings)]


class FriendChat(BaseModel):
    javascript_key: str
    messages: list[str]
    confirmed: list[UUID] | None = None


class Delivery(BaseModel):
    chat_type: str = Field(alias="CHAT_TYPE", min_length=1, max_length=64)
    room: str = Field(alias="HASH_CHAT_ID", min_length=1, max_length=512)
    single: bool = Field(False, alias="IS_SINGLE_CHATROOM")
    pakit_result: ResultCode | None = None
    pakit_share: UUID | None = None


def enabled(settings: Settings) -> bool:
    return bool(
        settings.kakao_javascript_key
        and settings.kakao_admin_key
        and settings.kakao_admin_key.get_secret_value()
    )


_ID = r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}"


@router.get("/results/{code}/friend-chat", response_model_exclude_none=True)
async def friend_chat(
    code: ResultCode,
    db: DatabaseSession,
    response: Response,
    repository: Annotated[ResultRepository, Depends(get_result_repository)],
    settings: Config,
    x_pakit_share_ids: Annotated[str | None, Header(pattern=rf"^{_ID}(,{_ID}){{0,9}}$")] = None,
) -> FriendChat | None:
    response.headers["Cache-Control"] = "no-store"
    if not enabled(settings) or not settings.kakao_javascript_key:
        return None
    result = await repository.get(code)
    if not result or not result.friend_chat:
        return None
    credits = await credited_shares(db, code)
    return FriendChat(
        javascript_key=settings.kakao_javascript_key,
        messages=list(result.friend_chat[: len(credits)]),
        confirmed=(
            [UUID(i) for i in x_pakit_share_ids.split(",") if i in credits]
            if x_pakit_share_ids
            else None
        ),
    )


@router.post("/webhooks/kakao/share", status_code=204)
async def receive(
    delivery: Delivery,
    db: DatabaseSession,
    settings: Config,
    x_kakao_resource_id: Annotated[str, Header(min_length=1, max_length=256)],
    authorization: Annotated[str, Header()] = "",
) -> None:
    if not enabled(settings):
        raise HTTPException(503)
    key = settings.kakao_admin_key
    if not key or not compare_digest(
        authorization.encode(), f"KakaoAK {key.get_secret_value()}".encode()
    ):
        raise HTTPException(401)
    if (
        delivery.pakit_result
        and delivery.pakit_share
        and eligible_room(delivery.chat_type, delivery.single)
    ):
        await credit_share(
            db,
            delivery.pakit_result,
            delivery.room,
            str(delivery.pakit_share),
            x_kakao_resource_id,
            CHAT_LIMIT,
        )
