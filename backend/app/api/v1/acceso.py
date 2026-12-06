import secrets

from fastapi import APIRouter, HTTPException, Request

from app.api.v1.esquemas import RespuestaAccesoEquipo, SolicitudAccesoEquipo
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.excepciones import ErrorAutenticacion
from app.nucleo.limitador_tasa import (
    limitador_tasa,
    logger_seguridad,
    obtener_ip_cliente,
)

router = APIRouter()


@router.post("/verificar", response_model=RespuestaAccesoEquipo)
async def verificar_clave_equipo(
    cuerpo: SolicitudAccesoEquipo,
    request: Request,
) -> RespuestaAccesoEquipo:
    """Valida la clave compartida del equipo operativo con limite de tasa anti-fuerza bruta."""
    ip = obtener_ip_cliente(request)
    permitido, retry_after = limitador_tasa.verificar_y_registrar(
        f"acceso_equipo:{ip}", max_intentos=10, ventana_segundos=60
    )
    if not permitido:
        logger_seguridad.warning("rate_limit_excedido ambito=acceso_equipo ip=%s", ip)
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos de acceso. Esperá unos segundos antes de reintentar.",
            headers={"Retry-After": str(retry_after)},
        )

    config = obtener_configuracion()
    if not secrets.compare_digest(cuerpo.clave_acceso.strip(), config.app_team_access_key):
        logger_seguridad.warning("auth_fallida ambito=acceso_equipo ip=%s ruta=%s", ip, request.url.path)
        raise ErrorAutenticacion("Clave de acceso incorrecta.")
    return RespuestaAccesoEquipo(
        autorizado=True,
        mensaje="Acceso concedido al panel de Bienestar Animal.",
    )
