import asyncio
from datetime import UTC, datetime

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from pakit.api.auth_dependencies import require_current_user
from pakit.core.database import get_database_session
from pakit.core.models import Base, PaymentOrderRecord, RomanticRelationshipReportRecord
from pakit.main import create_app
from pakit.services.payment_service import ROMANTIC_REPORT_PRODUCT_CODE
from pakit.services.report_shares import ShareConflict, split_sections
from pakit.services.user_repository import StoredUser

ORDER = "test_order_123456789"
PATH = f"/api/relationship-reports/romantic/orders/{ORDER}/share"
PUBLIC = "/api/relationship-reports/shared"
CONTENT = "private\n" + "".join(f"## {i}. title{i}\nbody{i}\n" for i in range(1, 11))


def test_ambiguous_sections() -> None:
    for broken in (CONTENT.replace("## 2.", "## 3."), CONTENT.replace("## 3.", "# 3.")):
        with pytest.raises(ShareConflict):
            split_sections(broken)


def test_sharing() -> None:
    asyncio.run(_sharing())


async def _sharing() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    app = create_app()
    now = datetime.now(UTC)
    async with (
        async_sessionmaker(engine, expire_on_commit=False)() as db,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        order = PaymentOrderRecord(
            order_id=ORDER,
            user_id=1,
            product_code=ROMANTIC_REPORT_PRODUCT_CODE,
            product_name="report",
            product_payload={},
            amount=990,
            status="APPROVED",
            fulfillment_reference="report",
        )
        db.add_all(
            [
                order,
                RomanticRelationshipReportRecord(
                    report_code="report",
                    mine_result_code="x",
                    partner_result_code="y",
                    mine_gender="x",
                    partner_gender="y",
                    prompt_version="v",
                    profile_version="v",
                    model="test",
                    input_snapshot={"concern": "private"},
                    content=CONTENT,
                ),
            ]
        )
        await db.commit()
        app.dependency_overrides[get_database_session] = lambda: db
        assert (await client.get(PATH)).status_code == 401
        app.dependency_overrides[require_current_user] = lambda: StoredUser(1, now, now)
        assert len((await client.get(PATH)).json()["sections"]) == 10
        for invalid in ([], [1, 1], [11], [True], [0], ["2"]):
            assert (await client.post(PATH, json={"selected": invalid})).status_code == 422
        data = {"selected": [9, 1]}
        created = await client.post(PATH, json=data)
        assert created.status_code == 201
        key = {"token": created.json()["token"]}
        assert (await client.get(PATH)).json()["share"] == created.json()
        assert (await client.post(PATH, json=data)).status_code == 409
        app.dependency_overrides[require_current_user] = lambda: StoredUser(2, now, now)
        assert (await client.get(PATH)).status_code == 404
        assert (await client.post(PATH, json=data)).status_code == 404
        edit = {**key, "selected": [4]}
        assert (await client.put(PATH, json=edit)).status_code == 404
        await client.request("DELETE", PATH, json=key)
        del app.dependency_overrides[require_current_user]
        result = await client.post(PUBLIC, json=key)
        assert result.headers["cache-control"] == "no-store"
        assert result.json() == {
            "sections": [{"number": i, "title": f"title{i}", "body": f"body{i}"} for i in (1, 9)]
        }
        assert (await client.put(PATH, json=edit)).status_code == 401
        app.dependency_overrides[require_current_user] = lambda: StoredUser(1, now, now)
        assert (await client.put(PATH, json={**key, "selected": []})).status_code == 422
        assert (await client.put(PATH, json=edit)).json() == edit
        assert (await client.get(PATH)).json()["share"] == edit
        assert (await client.post(PUBLIC, json=key)).json() == {
            "sections": [{"number": 4, "title": "title4", "body": "body4"}]
        }
        order.status = "CANCELED"
        await db.commit()
        assert (await client.post(PUBLIC, json=key)).status_code == 404
        app.dependency_overrides[require_current_user] = lambda: StoredUser(1, now, now)
        assert (await client.put(PATH, json=edit)).status_code == 404
        assert (await client.request("DELETE", PATH, json=key)).status_code == 204
        order.status = "APPROVED"
        await db.commit()
        assert (await client.post(PUBLIC, json=key)).status_code == 404
        assert (await client.post(PATH, json=data)).json()["token"] != key["token"]
        assert (await client.put(PATH, json=edit)).status_code == 404
    await engine.dispose()
