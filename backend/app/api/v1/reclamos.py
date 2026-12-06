from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.esquemas import (
    RespuestaEvidenciaResumen,
    RespuestaImportacionSAC,
    RespuestaListaReclamos,
    RespuestaReclamoItem,
    RespuestaVisitaResumen,
    SolicitudCambiarEstadoReclamo,
    SolicitudConfirmarCierreVisita,
    SolicitudCrearReclamoManual,
    SolicitudMarcarEnviadoSAC,
    SolicitudPrepararCierreVisita,
)
from app.aplicacion.servicios.servicio_comandos_reclamos import ServicioComandosReclamos
from app.dominio.modelos.reclamo import Reclamo
from app.infraestructura.adaptadores.adaptador_almacenamiento import (
    AdaptadorAlmacenamientoSupabase,
    crear_adaptador_almacenamiento,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.nucleo.base_datos import obtener_sesion_bd
from app.nucleo.cache_memoria import guardar_cache, obtener_cache
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.excepciones import ErrorRecursoNoEncontrado
from app.nucleo.seguridad import verificar_acceso_equipo, verificar_servicio_activo

router = APIRouter()

MAX_IMPORT_SAC_BYTES = 10 * 1024 * 1024
EXTENSIONES_IMPORT_SAC = {".xlsx", ".csv"}


def _serializar_reclamo(reclamo: Reclamo) -> RespuestaReclamoItem:
    ultima_visita = None
    if reclamo.visitas_campo:
        v = reclamo.visitas_campo[0]
        ultima_visita = RespuestaVisitaResumen(
            id=v.id,
            estado_visita=v.estado_visita,
            descripcion_resolucion=v.descripcion_resolucion,
            resumen_plan_entrega=v.resumen_plan_entrega,
            confirmado_por_jefe_en=v.confirmado_por_jefe_en,
            evidencias=[
                RespuestaEvidenciaResumen(
                    id=e.id,
                    tipo_medio=e.tipo_medio,
                    nombre_archivo_original=e.nombre_archivo_original,
                    ruta_almacenamiento=e.ruta_almacenamiento,
                    tamano_bytes=e.tamano_bytes,
                    resumen_ia_opcional=e.resumen_ia_opcional,
                )
                for e in v.evidencias
            ],
        )

    return RespuestaReclamoItem(
        id=reclamo.id,
        numero_contacto_sac=reclamo.numero_contacto_sac,
        tipo_contacto=reclamo.tipo_contacto,
        codigo_gestor_asignado=reclamo.codigo_gestor_asignado,
        fecha_hora_contacto=reclamo.fecha_hora_contacto,
        categoria_nombre=reclamo.categoria_problema.nombre,
        descripcion_ciudadano=reclamo.descripcion_ciudadano,
        barrio_nombre=reclamo.barrio.nombre if reclamo.barrio else None,
        calle=reclamo.calle,
        altura=reclamo.altura,
        datos_adicionales_ubicacion=reclamo.datos_adicionales_ubicacion,
        telefono_extraido=reclamo.telefono_extraido,
        latitud=reclamo.latitud,
        longitud=reclamo.longitud,
        precision_ubicacion=reclamo.precision_ubicacion,
        requiere_respuesta_inmediata=reclamo.requiere_respuesta_inmediata,
        cantidad_reiterados=reclamo.cantidad_reiterados,
        estado_codigo=reclamo.estado_reclamo.codigo,
        estado_nombre=reclamo.estado_reclamo.nombre_visible,
        enviado_a_sac_en=reclamo.enviado_a_sac_en,
        forma_cierre_sac=reclamo.forma_cierre_sac,
        ultima_visita=ultima_visita,
    )


@router.get("", response_model=RespuestaListaReclamos)
async def listar_reclamos(
    estado: str | None = Query(default=None),
    categoria_id: int | None = Query(default=None),
    barrio_id: int | None = Query(default=None),
    solo_urgentes: bool = Query(default=False),
    pendientes_envio_sac: bool = Query(default=False),
    enviados_a_sac: bool = Query(default=False),
    busqueda: str | None = Query(default=None),
    limite: int = Query(default=100, ge=1, le=500),
    desplazamiento: int = Query(default=0, ge=0),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaListaReclamos:
    """Lista reclamos con filtros operativos, bandeja de salida e historial SAC."""
    clave_cache = (
        f"reclamos:lista:{estado}:{categoria_id}:{barrio_id}:{solo_urgentes}:"
        f"{pendientes_envio_sac}:{enviados_a_sac}:{(busqueda or '').strip().lower()}:{limite}:{desplazamiento}"
    )
    en_cache = obtener_cache(clave_cache)
    if en_cache is not None:
        return Response(content=en_cache, media_type="application/json")

    uow = UnidadDeTrabajoSQLAlchemy(sesion)
    filas, total = await uow.reclamos.listar_reclamos(
        codigo_estado=estado,
        categoria_id=categoria_id,
        barrio_id=barrio_id,
        solo_urgentes=solo_urgentes,
        pendientes_envio_sac=pendientes_envio_sac,
        enviados_a_sac=enviados_a_sac,
        busqueda=busqueda,
        limite=limite,
        desplazamiento=desplazamiento,
    )
    respuesta = RespuestaListaReclamos(
        total=total,
        items=[_serializar_reclamo(r) for r in filas],
    )
    json_bytes = respuesta.model_dump_json().encode("utf-8")
    guardar_cache(clave_cache, json_bytes, ttl_segundos=20.0)
    return Response(content=json_bytes, media_type="application/json")


@router.get("/evidencias/archivo")
async def descargar_evidencia_local(
    ruta: str = Query(..., min_length=3),
    _: str = Depends(verificar_acceso_equipo),
) -> Response:
    """Sirve evidencias desde almacenamiento local o Supabase Storage validando path traversal."""
    if ruta.startswith("/") or ".." in ruta or "\\" in ruta:
        raise HTTPException(status_code=403, detail="Ruta de evidencia no permitida.")

    config = obtener_configuracion()
    base_dir = Path(config.ruta_almacenamiento_local).resolve()
    objetivo = (base_dir / ruta).resolve()

    if base_dir not in objetivo.parents:
        raise HTTPException(status_code=403, detail="Ruta de evidencia no permitida.")

    headers_descarga = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=300",
    }

    adaptador = crear_adaptador_almacenamiento()
    if isinstance(adaptador, AdaptadorAlmacenamientoSupabase):
        resultado = await adaptador.descargar_evidencia_bytes(ruta)
        if resultado is not None:
            contenido, media_type = resultado
            return Response(
                content=contenido,
                media_type=media_type,
                headers=headers_descarga,
            )

    if not objetivo.is_file():
        raise HTTPException(status_code=404, detail="Archivo de evidencia no encontrado.")
    return FileResponse(path=str(objetivo), headers=headers_descarga)


@router.get("/{reclamo_id}", response_model=RespuestaReclamoItem)
async def obtener_detalle_reclamo(
    reclamo_id: int,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaReclamoItem:
    uow = UnidadDeTrabajoSQLAlchemy(sesion)
    reclamo = await uow.reclamos.obtener_por_id(reclamo_id)
    if reclamo is None:
        raise ErrorRecursoNoEncontrado(f"Reclamo #{reclamo_id} no encontrado.")
    return _serializar_reclamo(reclamo)


@router.post("", response_model=RespuestaReclamoItem, status_code=201)
async def crear_reclamo_manual(
    cuerpo: SolicitudCrearReclamoManual,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaReclamoItem:
    """Alta manual rapida de un reclamo desde Recepcion."""
    servicio = ServicioComandosReclamos(UnidadDeTrabajoSQLAlchemy(sesion))
    reclamo = await servicio.crear_reclamo_manual(**cuerpo.model_dump())
    return _serializar_reclamo(reclamo)


@router.post("/importar-sac", response_model=RespuestaImportacionSAC)
async def importar_excel_sac(
    archivo: UploadFile = File(...),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaImportacionSAC:
    """Importa archivos .xlsx o .csv exportados desde el sistema SAC."""
    nombre = archivo.filename or "export_sac.xlsx"
    extension = Path(nombre).suffix.lower()
    if extension not in EXTENSIONES_IMPORT_SAC:
        raise HTTPException(
            status_code=400,
            detail="Formato no permitido. Solo se aceptan planillas .xlsx o .csv.",
        )
    contenido = await archivo.read()
    if len(contenido) > MAX_IMPORT_SAC_BYTES:
        raise HTTPException(
            status_code=400,
            detail="El archivo supera el tamaño maximo permitido de 10 MB.",
        )
    servicio = ServicioComandosReclamos(UnidadDeTrabajoSQLAlchemy(sesion))
    lote = await servicio.importar_archivo_sac(
        contenido_bytes=contenido,
        nombre_archivo=nombre,
    )
    return RespuestaImportacionSAC(
        lote_id=lote.id,
        nombre_archivo=lote.nombre_archivo,
        total_filas=lote.total_filas,
        cantidad_insertados=lote.cantidad_insertados,
        cantidad_actualizados=lote.cantidad_actualizados,
        cantidad_errores=lote.cantidad_errores,
        detalle_errores=list(lote.detalle_errores_json),
    )


@router.patch("/{reclamo_id}/estado", response_model=RespuestaReclamoItem)
async def cambiar_estado_reclamo(
    reclamo_id: int,
    cuerpo: SolicitudCambiarEstadoReclamo,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaReclamoItem:
    servicio = ServicioComandosReclamos(UnidadDeTrabajoSQLAlchemy(sesion))
    reclamo = await servicio.cambiar_estado_reclamo(
        reclamo_id=reclamo_id,
        codigo_estado_destino=cuerpo.estado_destino,
        origen_cambio="panel_web",
        observacion=cuerpo.observacion,
    )
    return _serializar_reclamo(reclamo)


@router.post("/{reclamo_id}/borrador-cierre")
async def preparar_borrador_cierre(
    reclamo_id: int,
    cuerpo: SolicitudPrepararCierreVisita,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    servicio = ServicioComandosReclamos(
        uow=UnidadDeTrabajoSQLAlchemy(sesion),
        almacenamiento=crear_adaptador_almacenamiento(),
    )
    visita = await servicio.preparar_borrador_cierre(
        reclamo_id=reclamo_id,
        descripcion_resolucion=cuerpo.descripcion_resolucion,
    )
    return {
        "visita_id": visita.id,
        "estado_visita": visita.estado_visita,
        "resumen_plan_entrega": visita.resumen_plan_entrega,
    }


@router.post("/{reclamo_id}/confirmar-cierre", response_model=RespuestaReclamoItem)
async def confirmar_cierre_reclamo(
    reclamo_id: int,
    cuerpo: SolicitudConfirmarCierreVisita,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaReclamoItem:
    servicio = ServicioComandosReclamos(UnidadDeTrabajoSQLAlchemy(sesion))
    reclamo = await servicio.confirmar_cierre_visita(
        reclamo_id=reclamo_id,
        visita_id=cuerpo.visita_id,
        mensaje_confirmacion_jefe=cuerpo.mensaje_confirmacion_jefe,
        origen_cambio="panel_web",
    )
    return _serializar_reclamo(reclamo)


@router.post("/{reclamo_id}/marcar-enviado-sac", response_model=RespuestaReclamoItem)
async def marcar_enviado_a_sac(
    reclamo_id: int,
    cuerpo: SolicitudMarcarEnviadoSAC,
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> RespuestaReclamoItem:
    """Marca un reclamo solucionado o en revision como ya cargado en el sistema municipal SAC."""
    servicio = ServicioComandosReclamos(UnidadDeTrabajoSQLAlchemy(sesion))
    reclamo = await servicio.marcar_enviado_a_sac(
        reclamo_id=reclamo_id,
        forma_cierre_sac=cuerpo.forma_cierre_sac,
    )
    return _serializar_reclamo(reclamo)
