import asyncio
from collections.abc import AsyncIterator
from uuid import UUID

from httpx2 import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from pakit.api.schemas.assessment_submissions import ASSESSMENT_SUBMISSION_EXAMPLE
from pakit.core.config import Settings, get_settings
from pakit.core.database import get_database_session
from pakit.core.models import Base
from pakit.main import create_app


def test_share() -> None:
    asyncio.run(_share())


async def _share() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    app = create_app()
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def session() -> AsyncIterator[AsyncSession]:
        async with factory() as db:
            yield db

    app.dependency_overrides[get_database_session] = session
    config = Settings(kakao_javascript_key="public", kakao_admin_key=None)
    app.dependency_overrides[get_settings] = lambda: config
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        submitted = (
            await client.post("/api/tests/submissions", json=ASSESSMENT_SUBMISSION_EXAMPLE)
        ).json()
        assert "friend_chat" not in submitted
        code = submitted["result_code"]
        result = f"/api/results/{code}"
        assert "friend_chat" not in (await client.get(result)).json()
        path = result + "/friend-chat"
        assert (await client.get(path)).json() is None
        hook = "/api/webhooks/kakao/share"
        headers = {"X-Kakao-Resource-ID": "1"}
        data = {
            "CHAT_TYPE": "DirectChat",
            "HASH_CHAT_ID": "a",
            "pakit_result": code,
            "pakit_share": str(UUID(int=1)),
        }
        assert (await client.post(hook, json=data, headers=headers)).status_code == 503
        config.kakao_admin_key = SecretStr("private")
        assert (await client.post(hook, json=data, headers=headers)).status_code == 401
        headers["Authorization"] = "KakaoAK private"
        extras: list[dict[str, object]] = [
            {"CHAT_TYPE": "MemoChat"},
            {"IS_SINGLE_CHATROOM": True},
            {"pakit_result": None},
            {"pakit_result": "MISSING1"},
        ]
        for extra in extras:
            assert (await client.post(hook, json=data | extra, headers=headers)).status_code == 204
        assert (await client.get(path)).json() == {"javascript_key": "public", "messages": []}
        for event, share, room, count in [
            (1, 1, "a", 1),
            (1, 2, "b", 1),
            (2, 1, "b", 1),
            (3, 2, "a", 1),
            (4, 3, "c", 2),
            (5, 4, "d", 3),
            (6, 5, "e", 3),
        ]:
            headers["X-Kakao-Resource-ID"] = str(event)
            data.update(HASH_CHAT_ID=room, pakit_share=str(UUID(int=share)))
            assert (await client.post(hook, json=data, headers=headers)).status_code == 204
            response = await client.get(path)
            assert response.headers["cache-control"] == "no-store"
            assert len(response.json()["messages"]) == count
        ids = [str(UUID(int=i)) for i in range(1, 6)]
        header = "X-Pakit-Share-Ids"
        response = await client.get(path, headers={header: ",".join(ids[:3])})
        assert response.json()["confirmed"] == [ids[0], ids[2]]
        for invalid in ["invalid", ",".join(ids * 3)]:
            assert (await client.get(path, headers={header: invalid})).status_code == 422
    await engine.dispose()
