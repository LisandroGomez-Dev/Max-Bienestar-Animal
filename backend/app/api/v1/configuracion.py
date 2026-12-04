from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.esquemas import (
    RespuestaBaseOperativa,
    SolicitudBaseOperativa,
    SolicitudSuscripcionSaaS,
)
from app.aplicacion.servicios.servicio_configuracion import ServicioConfiguracion
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.nucleo.base_datos import obtener_sesion_bd
from app.nucleo.cache_memoria import guardar_cache, obtener_cache
from app.nucleo.seguridad import (
    verificar_acceso_equipo,
    verificar_clave_maestra_saas,
    verificar_servicio_activo,
)

router = APIRouter()


@router.get("/base-operativa", response_model=RespuestaBaseOperativa)
async def obtener_base_operativa(
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaBaseOperativa:
    """Obtiene la ubicacion configurada desde donde parte el movil."""
    servicio = ServicioConfiguracion(UnidadDeTrabajoSQLAlchemy(sesion))
    origen = await servicio.obtener_base_operativa()
    return RespuestaBaseOperativa(
        direccion=origen.direccion,
        latitud=origen.latitud,
        longitud=origen.longitud,
    )


@router.put("/base-operativa", response_model=RespuestaBaseOperativa)
async def actualizar_base_operativa(
    cuerpo: SolicitudBaseOperativa,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaBaseOperativa:
    """Permite al equipo fijar o mover su Base Operativa desde direccion o mapa."""
    servicio = ServicioConfiguracion(UnidadDeTrabajoSQLAlchemy(sesion))
    origen = await servicio.actualizar_base_operativa(
        direccion=cuerpo.direccion,
        latitud=cuerpo.latitud,
        longitud=cuerpo.longitud,
    )
    return RespuestaBaseOperativa(
        direccion=origen.direccion,
        latitud=origen.latitud,
        longitud=origen.longitud,
    )


@router.get("/catalogos")
async def listar_catalogos_operativos(
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Retorna categorias de problema, barrios y estados para filtros y formularios."""
    en_cache = obtener_cache("catalogos_operativos")
    if en_cache is not None:
        return en_cache
    uow = UnidadDeTrabajoSQLAlchemy(sesion)
    categorias = await uow.reclamos.listar_categorias()
    barrios = await uow.reclamos.listar_barrios()
    estados = await uow.reclamos.listar_estados()
    respuesta = {
        "categorias": [
            {"id": c.id, "nombre": c.nombre, "slug": c.slug, "peso_prioridad": c.peso_prioridad}
            for c in categorias
        ],
        "barrios": [
            {
                "id": b.id,
                "nombre": b.nombre,
                "latitud_centroide": b.latitud_centroide,
                "longitud_centroide": b.longitud_centroide,
            }
            for b in barrios
        ],
        "estados": [
            {"id": e.id, "codigo": e.codigo, "nombre_visible": e.nombre_visible}
            for e in estados
        ],
    }
    guardar_cache("catalogos_operativos", respuesta, ttl_segundos=300.0)
    return respuesta


@router.get("/saas/estado")
async def consultar_estado_saas(
    _: str = Depends(verificar_clave_maestra_saas),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Consulta el estado comercial de la suscripcion (uso exclusivo del proveedor SaaS)."""
    servicio = ServicioConfiguracion(UnidadDeTrabajoSQLAlchemy(sesion))
    return await servicio.obtener_estado_suscripcion()


@router.put("/saas/estado")
async def cambiar_estado_saas(
    cuerpo: SolicitudSuscripcionSaaS,
    _: str = Depends(verificar_clave_maestra_saas),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Permite suspender o reactivar el servicio mensual desde la llave maestra SaaS."""
    servicio = ServicioConfiguracion(UnidadDeTrabajoSQLAlchemy(sesion))
    return await servicio.actualizar_estado_suscripcion(
        estado=cuerpo.estado,
        motivo=cuerpo.motivo or f"Estado actualizado a {cuerpo.estado}",
    )
