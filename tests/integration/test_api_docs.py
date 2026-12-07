from typing import Literal

import pytest
from fastapi.testclient import TestClient

from pakit.core.config import Settings
from pakit.main import create_app


@pytest.mark.parametrize(
    ("environment", "expected_status"),
    [("local", 200), ("test", 200), ("staging", 404), ("production", 404)],
)
def test_api_docs_access_depends_on_environment(
    monkeypatch: pytest.MonkeyPatch,
    environment: Literal["local", "test", "staging", "production"],
    expected_status: int,
) -> None:
    settings = Settings(_env_file=None, environment=environment)
    monkeypatch.setattr("pakit.main.get_settings", lambda: settings)

    with TestClient(create_app()) as client:
        for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
            assert client.get(path).status_code == expected_status, path
        assert client.get("/health").status_code == 200
