from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import crear_aplicacion
from app.nucleo.base_datos import (
    crear_motor_async,
    inicializar_esquema_local,
    obtener_motor_y_fabrica,
    obtener_sesion_bd,
)
from app.nucleo.cache_memoria import limpiar_cache_total
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.limitador_tasa import limitador_tasa
from app.scripts.cargar_datos_demo import inicializar_catalogos_base


@pytest.fixture(autouse=True)
def aislar_configuracion_pruebas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Aisla las pruebas automatizadas de credenciales externas en .env."""
    limpiar_cache_total()
    limitador_tasa.limpiar()
    cfg = obtener_configuracion()
    monkeypatch.setattr(cfg, "supabase_service_role_key", "")
    monkeypatch.setattr(cfg, "gemini_api_key", "")
    monkeypatch.setattr(cfg, "whatsapp_provider", "simulador")
    monkeypatch.setattr(cfg, "whatsapp_numeros_autorizados", "")
    monkeypatch.setattr(cfg, "ruta_almacenamiento_local", str(tmp_path / "evidencias"))


@pytest.fixture
async def sesion_prueba(tmp_path: Path) -> AsyncGenerator[AsyncSession, None]:
    """Crea una base SQLite temporal limpia con catalogos inicializados por prueba."""
    url_bd = f"sqlite+aiosqlite:///{(tmp_path / 'prueba.db').as_posix()}"
    motor, fabrica = obtener_motor_y_fabrica(url_bd)
    await inicializar_esquema_local(motor)
    async with fabrica() as sesion:
        await inicializar_catalogos_base(sesion)
        yield sesion
    await motor.dispose()


@pytest.fixture
async def cliente_api(tmp_path: Path) -> AsyncGenerator[AsyncClient, None]:
    """Cliente HTTP async contra FastAPI usando base SQLite temporal aislada."""
    url_bd = f"sqlite+aiosqlite:///{(tmp_path / 'api_prueba.db').as_posix()}"
    motor = crear_motor_async(url_bd)
    _, fabrica = obtener_motor_y_fabrica(url_bd)
    await inicializar_esquema_local(motor)
    async with fabrica() as sesion_init:
        await inicializar_catalogos_base(sesion_init)

    app = crear_aplicacion()

    async def _override_sesion() -> AsyncGenerator[AsyncSession, None]:
        async with fabrica() as s:
            yield s

    app.dependency_overrides[obtener_sesion_bd] = _override_sesion

    transporte = ASGITransport(app=app)
    async with AsyncClient(transport=transporte, base_url="http://test") as cliente:
        yield cliente

    await motor.dispose()
