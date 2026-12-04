import secrets

from fastapi import APIRouter

from app.api.v1.esquemas import RespuestaAccesoEquipo, SolicitudAccesoEquipo
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.excepciones import ErrorAutenticacion

router = APIRouter()


@router.post("/verificar", response_model=RespuestaAccesoEquipo)
async def verificar_clave_equipo(cuerpo: SolicitudAccesoEquipo) -> RespuestaAccesoEquipo:
    """Valida la clave compartida del equipo operativo para ingresar al panel."""
    config = obtener_configuracion()
    if not secrets.compare_digest(cuerpo.clave_acceso.strip(), config.app_team_access_key):
        raise ErrorAutenticacion("Clave de acceso incorrecta.")
    return RespuestaAccesoEquipo(
        autorizado=True,
        mensaje="Acceso concedido al panel de Bienestar Animal.",
    )
