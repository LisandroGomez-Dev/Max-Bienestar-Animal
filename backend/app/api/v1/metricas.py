from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.aplicacion.servicios.servicio_consultas_metricas import (
    ServicioConsultasMetricas,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.nucleo.base_datos import obtener_sesion_bd
from app.nucleo.cache_memoria import guardar_cache, obtener_cache
from app.nucleo.seguridad import verificar_acceso_equipo, verificar_servicio_activo

router = APIRouter()


@router.get("/dashboard")
async def obtener_metricas_dashboard(
    fecha_desde: datetime | None = Query(default=None),
    fecha_hasta: datetime | None = Query(default=None),
    categoria_id: int | None = Query(default=None),
    barrio_id: int | None = Query(default=None),
    estado_sac: str | None = Query(default=None, pattern="^(todos|enviados_sac|pendientes_sac)$"),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Devuelve KPIs jerarquizados, deltas MoM, serie mensual y resumen de gestion SAC."""
    d_key = fecha_desde.isoformat()[:16] if fecha_desde else "auto"
    h_key = fecha_hasta.isoformat()[:16] if fecha_hasta else "auto"
    sac_key = estado_sac or "todos"
    clave_cache = f"metricas:dashboard:{d_key}:{h_key}:{categoria_id}:{barrio_id}:{sac_key}"
    en_cache = obtener_cache(clave_cache)
    if en_cache is not None:
        return en_cache

    servicio = ServicioConsultasMetricas(UnidadDeTrabajoSQLAlchemy(sesion))
    resultado = await servicio.obtener_resumen_ejecutivo_dashboard(
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        categoria_id=categoria_id,
        barrio_id=barrio_id,
        estado_sac=estado_sac,
    )
    guardar_cache(clave_cache, resultado, ttl_segundos=30.0)
    return resultado


@router.get("/comparar-rangos")
async def comparar_rangos_meses(
    periodo_a_desde: datetime = Query(...),
    periodo_a_hasta: datetime = Query(...),
    periodo_b_desde: datetime = Query(...),
    periodo_b_hasta: datetime = Query(...),
    categoria_id: int | None = Query(default=None),
    barrio_id: int | None = Query(default=None),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Compara dos rangos temporales (Periodo A vs Periodo B) en volumen, tasa y SLA."""
    clave_cache = (
        f"metricas:comparar:{periodo_a_desde.isoformat()[:16]}:{periodo_a_hasta.isoformat()[:16]}:"
        f"{periodo_b_desde.isoformat()[:16]}:{periodo_b_hasta.isoformat()[:16]}:"
        f"{categoria_id}:{barrio_id}"
    )
    en_cache = obtener_cache(clave_cache)
    if en_cache is not None:
        return en_cache

    servicio = ServicioConsultasMetricas(UnidadDeTrabajoSQLAlchemy(sesion))
    resultado = await servicio.comparar_rangos_meses(
        periodo_a_desde=periodo_a_desde,
        periodo_a_hasta=periodo_a_hasta,
        periodo_b_desde=periodo_b_desde,
        periodo_b_hasta=periodo_b_hasta,
        categoria_id=categoria_id,
        barrio_id=barrio_id,
    )
    guardar_cache(clave_cache, resultado, ttl_segundos=45.0)
    return resultado


@router.get("/mapa")
async def obtener_puntos_mapa(
    estado: str | None = Query(default=None),
    categoria_id: int | None = Query(default=None),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Devuelve Base Operativa y reclamos geolocalizados para visualizar en mapa."""
    servicio = ServicioConsultasMetricas(UnidadDeTrabajoSQLAlchemy(sesion))
    return await servicio.obtener_puntos_mapa(
        codigo_estado=estado,
        categoria_id=categoria_id,
    )
