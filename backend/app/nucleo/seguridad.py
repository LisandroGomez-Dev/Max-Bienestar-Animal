import secrets
from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.base_datos import obtener_sesion_bd
from app.nucleo.cache_memoria import guardar_cache, obtener_cache
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.excepciones import ErrorAutenticacion, ErrorServicioSuspendido


def _extraer_token_acceso(
    x_clave_equipo: str | None,
    authorization: str | None,
) -> str | None:
    """Extrae la clave del equipo desde header dedicado o Bearer token."""
    if x_clave_equipo:
        return x_clave_equipo.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


async def verificar_acceso_equipo(
    x_clave_equipo: str | None = Header(default=None, alias="X-Clave-Equipo"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """Valida el acceso unificado del equipo operativo de Bienestar Animal."""
    config = obtener_configuracion()
    token_recibido = _extraer_token_acceso(x_clave_equipo, authorization)
    if not token_recibido or not secrets.compare_digest(
        token_recibido, config.app_team_access_key
    ):
        raise ErrorAutenticacion("Clave de acceso del equipo invalida o ausente.")
    return "equipo_operativo"


async def verificar_clave_maestra_saas(
    x_clave_maestra_saas: str | None = Header(default=None, alias="X-Clave-Maestra-SaaS"),
) -> str:
    """Valida la credencial exclusiva del proveedor SaaS para pausar/reactivar el servicio."""
    config = obtener_configuracion()
    if not x_clave_maestra_saas or not secrets.compare_digest(
        x_clave_maestra_saas.strip(), config.saas_admin_master_key
    ):
        raise ErrorAutenticacion("Credencial maestra SaaS invalida o ausente.")
    return "administrador_saas"


async def verificar_servicio_activo(
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> None:
    """Guardia SaaS: bloquea operaciones operativas si la suscripcion fue suspendida."""
    datos = obtener_cache("estado_suscripcion_servicio")
    if datos is None:
        from app.infraestructura.repositorios.repositorio_configuracion import (
            RepositorioDeConfiguracion,
        )

        repo = RepositorioDeConfiguracion(sesion)
        registro = await repo.obtener_por_clave("estado_suscripcion_servicio")
        if registro and isinstance(registro.valor_json, dict):
            datos = {
                "estado": str(registro.valor_json.get("estado", "activo")).lower(),
                "motivo": str(
                    registro.valor_json.get(
                        "motivo",
                        "Suscripcion suspendida por el proveedor del servicio.",
                    )
                ),
            }
        else:
            datos = {
                "estado": "activo",
                "motivo": "Suscripcion suspendida por el proveedor del servicio.",
            }
        guardar_cache("estado_suscripcion_servicio", datos, ttl_segundos=30.0)

    if datos.get("estado") == "suspendido":
        raise ErrorServicioSuspendido(str(datos.get("motivo") or "Servicio suspendido."))
