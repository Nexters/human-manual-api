from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from pakit.api.auth_dependencies import require_current_user
from pakit.api.dependencies import DatabaseSession
from pakit.api.routes.romantic_reports import OrderId
from pakit.services import report_shares as shares
from pakit.services.user_repository import StoredUser

router = APIRouter(prefix="/relationship-reports", tags=["Relationship Report"])
owner_path = "/romantic/orders/{order_id}/share"
Buyer = Annotated[StoredUser, Depends(require_current_user)]


@router.get(owner_path)
async def get_options(order_id: OrderId, user: Buyer, session: DatabaseSession) -> shares.Options:
    try:
        result = await shares.options(session, order_id, user.id)
    except shares.ShareConflict as exc:
        raise HTTPException(409, "설명서 항목을 구분할 수 없어요.") from exc
    if result is None:
        raise HTTPException(404)
    return result


@router.post(owner_path, status_code=201)
async def create_link(
    order_id: OrderId, user: Buyer, session: DatabaseSession, selection: shares.Selection
) -> shares.Link:
    try:
        result = await shares.options(session, order_id, user.id, selection)
    except shares.ShareConflict as exc:
        raise HTTPException(409, "공유 상태를 다시 확인해 주세요.") from exc
    if not result or not result.share:
        raise HTTPException(404)
    return result.share


@router.put(owner_path)
async def update_link(
    order_id: OrderId, user: Buyer, session: DatabaseSession, link: shares.Link
) -> shares.Link:
    try:
        saved = await shares.update_link(session, order_id, user.id, link)
    except shares.ShareConflict as exc:
        raise HTTPException(409, "공유 상태를 다시 확인해 주세요.") from exc
    if saved is None:
        raise HTTPException(404)
    return saved


@router.delete(owner_path, status_code=204)
async def delete_link(
    order_id: OrderId, user: Buyer, session: DatabaseSession, key: shares.ShareKey
) -> None:
    await shares.revoke(session, order_id, user.id, key.token)


@router.post("/shared")
async def shared_report(key: shares.ShareKey, session: DatabaseSession) -> shares.Excerpt:
    result = await shares.read_shared(session, key.token)
    if result is None:
        raise HTTPException(404)
    return result
