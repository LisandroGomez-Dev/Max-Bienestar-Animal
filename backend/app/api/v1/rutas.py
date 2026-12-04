from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.esquemas import (
    RespuestaParadaRuta,
    RespuestaPlanRuta,
    SolicitudGenerarRuta,
    SolicitudTomarCasosRuta,
)
from app.aplicacion.servicios.servicio_rutas import ServicioRutas
from app.dominio.modelos.operacion_campo import PlanRuta
from app.infraestructura.estrategias.estrategia_rutas_postgis import (
    construir_enlace_google_maps,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.nucleo.base_datos import obtener_sesion_bd
from app.nucleo.excepciones import ErrorRecursoNoEncontrado
from app.nucleo.seguridad import verificar_acceso_equipo, verificar_servicio_activo

router = APIRouter()


def _serializar_plan(
    plan: PlanRuta,
    reclamos_sin_coordenadas: list[str] | None = None,
) -> RespuestaPlanRuta:
    paradas = []
    for p in plan.paradas:
        r = p.reclamo
        enlace = (
            construir_enlace_google_maps(r.latitud, r.longitud)
            if r.latitud is not None and r.longitud is not None
            else None
        )
        paradas.append(
            RespuestaParadaRuta(
                orden_parada=p.orden_parada,
                reclamo_id=r.id,
                numero_contacto_sac=r.numero_contacto_sac,
                categoria_nombre=r.categoria_problema.nombre,
                barrio_nombre=r.barrio.nombre if r.barrio else None,
                direccion=f"{r.calle} {r.altura}".strip(),
                latitud=r.latitud,
                longitud=r.longitud,
                distancia_desde_anterior_km=float(p.distancia_desde_anterior_km),
                puntaje_prioridad=float(p.puntaje_prioridad),
                aceptada_por_jefe=p.aceptada_por_jefe,
                requiere_respuesta_inmediata=r.requiere_respuesta_inmediata,
                enlace_google_maps=enlace,
            )
        )

    return RespuestaPlanRuta(
        id=plan.id,
        fecha_planificada=plan.fecha_planificada,
        origen_direccion=plan.origen_direccion,
        origen_latitud=plan.origen_latitud,
        origen_longitud=plan.origen_longitud,
        distancia_total_estimada_km=float(plan.distancia_total_estimada_km),
        estrategia_utilizada=plan.estrategia_utilizada,
        paradas=paradas,
        reclamos_sin_coordenadas=reclamos_sin_coordenadas or [],
    )


@router.post("/planificar", response_model=RespuestaPlanRuta)
async def generar_ruta_diaria(
    cuerpo: SolicitudGenerarRuta,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaPlanRuta:
    """Calcula y guarda la ruta optima del dia partiendo desde la Base Operativa."""
    servicio = ServicioRutas(UnidadDeTrabajoSQLAlchemy(sesion))
    plan, sin_coords = await servicio.generar_plan_ruta_diario(
        maximo_paradas=cuerpo.maximo_paradas,
        origen_latitud=cuerpo.origen_latitud,
        origen_longitud=cuerpo.origen_longitud,
        origen_direccion=cuerpo.origen_direccion,
        incluir_en_proceso=cuerpo.incluir_en_proceso,
    )
    return _serializar_plan(plan, sin_coords)


@router.get("/ultima", response_model=RespuestaPlanRuta)
async def obtener_ultima_ruta_generada(
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaPlanRuta:
    uow = UnidadDeTrabajoSQLAlchemy(sesion)
    plan = await uow.rutas.obtener_ultimo_plan()
    if plan is None:
        raise ErrorRecursoNoEncontrado("Aun no se ha generado ningun plan de ruta.")
    return _serializar_plan(plan)


@router.post("/{plan_ruta_id}/tomar-casos")
async def tomar_casos_de_ruta(
    plan_ruta_id: int,
    cuerpo: SolicitudTomarCasosRuta,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, object]:
    """Marca las paradas elegidas como aceptadas y pasa esos reclamos a 'en_proceso'."""
    servicio = ServicioRutas(UnidadDeTrabajoSQLAlchemy(sesion))
    ids_tomados = await servicio.tomar_casos_de_ruta(
        plan_ruta_id=plan_ruta_id,
        numeros_orden_o_sac=cuerpo.numeros_orden_o_sac,
        origen_cambio="panel_web",
    )
    return {
        "plan_ruta_id": plan_ruta_id,
        "cantidad_casos_en_proceso": len(ids_tomados),
        "ids_reclamos": ids_tomados,
    }
