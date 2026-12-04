from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.base_datos import obtener_sesion_bd
from app.nucleo.configuracion import obtener_configuracion

router = APIRouter()


@router.get("/salud")
async def verificar_salud_sistema(
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, str]:
    """Comprueba estado de la API y conectividad real contra la base de datos."""
    config = obtener_configuracion()
    await sesion.execute(text("SELECT 1"))
    return {
        "estado": "operativo",
        "servicio": config.nombre_aplicacion,
        "version": config.version_api,
        "canal_whatsapp": config.whatsapp_provider,
    }
