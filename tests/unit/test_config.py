from pydantic import SecretStr

from pakit.api.dependencies import get_payment_gateway
from pakit.core.config import Settings


def test_builds_an_async_postgres_url_and_escapes_credentials() -> None:
    settings = Settings(
        database_host="db",
        database_port=5432,
        database_name="pakit",
        database_user="pakit@example.com",
        database_password=SecretStr("p@ss/word"),
    )

    assert settings.database_url == (
        "postgresql+asyncpg://pakit%40example.com:p%40ss%2Fword@db:5432/pakit"
    )


def test_admin_and_usage_tracking_are_disabled_by_default() -> None:
    settings = Settings(_env_file=None)

    assert settings.admin_username is None
    assert settings.admin_password is None
    assert settings.usage_tracking_started_at is None
    assert settings.kakao_rest_api_key is None
    assert settings.kakao_client_secret is None
    assert settings.kakao_redirect_uri is None
    assert settings.kakaopay_cid is None
    assert settings.kakaopay_secret_key is None
    assert settings.kakaopay_timeout_seconds == 10
    assert settings.frontend_payment_redirect_url.endswith("/payments/kakaopay/complete")
    assert settings.session_secret is None
    assert settings.openai_timeout_seconds == 150


def test_production_rejects_kakaopay_test_merchant() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        kakaopay_cid="TC0ONETIME",
        kakaopay_secret_key=SecretStr("fake"),
    )
    assert get_payment_gateway(settings) is None
    assert get_payment_gateway(settings.model_copy(update={"environment": "local"})) is not None
    assert (
        get_payment_gateway(settings.model_copy(update={"kakaopay_cid": "live-example"}))
        is not None
    )
