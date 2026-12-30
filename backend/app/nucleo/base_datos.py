import ssl
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.nucleo.configuracion import obtener_configuracion


class BaseORM(DeclarativeBase):
    """Clase base declarativa para todas las entidades de Bienestar Animal."""


def _separar_url_y_sslmode(url_base_datos: str) -> tuple[str, str | None]:
    """Normaliza el driver async, extrae sslmode y limpia parametros incompatibles con asyncpg."""
    if url_base_datos.startswith("postgres://"):
        url_base_datos = url_base_datos.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url_base_datos.startswith("postgresql://") and "+asyncpg" not in url_base_datos:
        url_base_datos = url_base_datos.replace("postgresql://", "postgresql+asyncpg://", 1)

    sslmode: str | None = None
    if url_base_datos.startswith("postgresql+asyncpg://") and "?" in url_base_datos:
        base_url, query = url_base_datos.split("?", 1)
        query_filtrada: list[tuple[str, str]] = []
        for clave, valor in parse_qsl(query, keep_blank_values=True):
            clave_lower = clave.lower()
            if clave_lower == "pgbouncer":
                continue
            if clave_lower == "sslmode":
                sslmode = valor.strip().lower()
                continue
            query_filtrada.append((clave, valor))
        url_base_datos = f"{base_url}?{urlencode(query_filtrada)}" if query_filtrada else base_url

    return url_base_datos, sslmode


def _normalizar_url_async(url_base_datos: str) -> str:
    """Asegura el driver async correcto y limpia parametros incompatibles con asyncpg."""
    url_normalizada, _ = _separar_url_y_sslmode(url_base_datos)
    return url_normalizada


def crear_motor_async(url_base_datos: str) -> AsyncEngine:
    """Crea el motor SQLAlchemy async adaptado a PostgreSQL (Supabase/Aiven) o SQLite."""
    url_normalizada, sslmode = _separar_url_y_sslmode(url_base_datos)
    argumentos_engine: dict[str, Any] = {"echo": False, "future": True}

    if url_normalizada.startswith("postgresql+asyncpg"):
        connect_args: dict[str, Any] = {
            "statement_cache_size": 0,
            "timeout": 10,
        }
        if sslmode in {"require", "prefer"}:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            connect_args["ssl"] = ctx
        elif sslmode in {"verify-ca", "verify-full"}:
            connect_args["ssl"] = ssl.create_default_context()
        elif sslmode == "disable":
            connect_args["ssl"] = False
        argumentos_engine["connect_args"] = connect_args
        argumentos_engine["pool_pre_ping"] = True
        argumentos_engine["pool_size"] = 5
        argumentos_engine["max_overflow"] = 10
        argumentos_engine["pool_recycle"] = 240
    elif url_normalizada.startswith("sqlite+aiosqlite"):
        ruta_archivo = url_normalizada.replace("sqlite+aiosqlite:///", "", 1)
        if ruta_archivo != ":memory:":
            Path(ruta_archivo).parent.mkdir(parents=True, exist_ok=True)
        argumentos_engine["connect_args"] = {"check_same_thread": False}

    return create_async_engine(url_normalizada, **argumentos_engine)


_motor_global: AsyncEngine | None = None
_fabrica_sesiones_global: async_sessionmaker[AsyncSession] | None = None


def obtener_motor_y_fabrica(
    url_base_datos: str | None = None,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Devuelve o inicializa el motor async y la fabrica de sesiones."""
    global _motor_global, _fabrica_sesiones_global
    if url_base_datos is not None:
        motor = crear_motor_async(url_base_datos)
        fabrica = async_sessionmaker(
            bind=motor,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        return motor, fabrica

    if _motor_global is None or _fabrica_sesiones_global is None:
        config = obtener_configuracion()
        _motor_global = crear_motor_async(config.database_url)
        _fabrica_sesiones_global = async_sessionmaker(
            bind=_motor_global,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _motor_global, _fabrica_sesiones_global


async def obtener_sesion_bd() -> AsyncGenerator[AsyncSession, None]:
    """Dependencia FastAPI que entrega una sesion async por peticion."""
    _, fabrica = obtener_motor_y_fabrica()
    async with fabrica() as sesion:
        yield sesion


async def inicializar_esquema_local(motor: AsyncEngine) -> None:
    """Crea tablas directamente cuando se ejecuta sobre SQLite local/pruebas."""
    # Importar modelos para registrar metadata completa antes de create_all
    from app.dominio import modelos  # noqa: F401

    async with motor.begin() as conexion:
        await conexion.run_sync(BaseORM.metadata.create_all)
