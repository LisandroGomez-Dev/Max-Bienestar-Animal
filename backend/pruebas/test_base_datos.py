import ssl
from unittest.mock import patch

from app.nucleo.base_datos import _normalizar_url_async, crear_motor_async
from app.nucleo.configuracion import ConfiguracionAplicacion


def test_normalizar_url_async_aiven_y_pgbouncer() -> None:
    url_aiven = (
        "postgres://avnadmin:secreto@pg-demo.aivencloud.com:12345/defaultdb"
        "?sslmode=require&pgbouncer=true&application_name=max"
    )
    resultado = _normalizar_url_async(url_aiven)
    assert resultado == (
        "postgresql+asyncpg://avnadmin:secreto@pg-demo.aivencloud.com:12345/defaultdb"
        "?application_name=max"
    )
    assert "sslmode" not in resultado
    assert "pgbouncer" not in resultado


def test_crear_motor_async_configura_ssl_require_para_aiven() -> None:
    url_aiven = "postgres://avnadmin:pass@pg-demo.aivencloud.com:12345/defaultdb?sslmode=require"
    with patch("app.nucleo.base_datos.create_async_engine") as mock_engine:
        crear_motor_async(url_aiven)
        assert mock_engine.called
        args, kwargs = mock_engine.call_args
        assert args[0] == "postgresql+asyncpg://avnadmin:pass@pg-demo.aivencloud.com:12345/defaultdb"
        connect_args = kwargs["connect_args"]
        assert connect_args["statement_cache_size"] == 0
        assert connect_args["timeout"] == 10
        assert kwargs["pool_pre_ping"] is True
        ctx = connect_args["ssl"]
        assert isinstance(ctx, ssl.SSLContext)
        assert ctx.check_hostname is False
        assert ctx.verify_mode == ssl.CERT_NONE


def test_crear_motor_async_sqlite_conserva_connect_args_sin_opciones_asyncpg() -> None:
    url_sqlite = "sqlite+aiosqlite:///:memory:"
    with patch("app.nucleo.base_datos.create_async_engine") as mock_engine:
        crear_motor_async(url_sqlite)
        assert mock_engine.called
        args, kwargs = mock_engine.call_args
        assert args[0] == url_sqlite
        assert kwargs["connect_args"] == {"check_same_thread": False}
        assert "pool_pre_ping" not in kwargs


def test_crear_motor_async_configura_ssl_verify_y_disable() -> None:
    url_verify = (
        "postgresql://avnadmin:pass@pg-demo.aivencloud.com:12345/defaultdb?sslmode=verify-full"
    )
    with patch("app.nucleo.base_datos.create_async_engine") as mock_engine:
        crear_motor_async(url_verify)
        ctx = mock_engine.call_args.kwargs["connect_args"]["ssl"]
        assert isinstance(ctx, ssl.SSLContext)
        assert ctx.verify_mode == ssl.CERT_REQUIRED

    url_disable = "postgres://user:pass@localhost:5432/db?sslmode=disable"
    with patch("app.nucleo.base_datos.create_async_engine") as mock_engine:
        crear_motor_async(url_disable)
        assert mock_engine.call_args.kwargs["connect_args"]["ssl"] is False


def test_configuracion_reconoce_postgres_uri_como_postgresql() -> None:
    cfg = ConfiguracionAplicacion(
        database_url="postgres://avnadmin:pass@host:12345/defaultdb?sslmode=require"
    )
    assert cfg.es_postgresql is True
