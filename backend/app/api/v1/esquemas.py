from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class SolicitudAccesoEquipo(BaseModel):
    clave_acceso: str = Field(..., min_length=3)


class RespuestaAccesoEquipo(BaseModel):
    autorizado: bool
    mensaje: str


class SolicitudBaseOperativa(BaseModel):
    direccion: str = Field(..., min_length=4, max_length=255)
    latitud: float = Field(..., ge=-90.0, le=90.0)
    longitud: float = Field(..., ge=-180.0, le=180.0)


class RespuestaBaseOperativa(BaseModel):
    direccion: str
    latitud: float
    longitud: float


class SolicitudSuscripcionSaaS(BaseModel):
    estado: str = Field(..., pattern="^(activo|suspendido)$")
    motivo: str = Field(default="", max_length=255)


class SolicitudCrearReclamoManual(BaseModel):
    numero_contacto_sac: str = Field(..., min_length=2, max_length=32)
    categoria_nombre: str = Field(..., min_length=2, max_length=120)
    descripcion_ciudadano: str = Field(default="", max_length=4000)
    barrio_nombre: str = Field(default="", max_length=140)
    calle: str = Field(default="", max_length=180)
    altura: str = Field(default="S/N", max_length=40)
    datos_adicionales_ubicacion: str = Field(default="", max_length=1000)
    latitud: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitud: float | None = Field(default=None, ge=-180.0, le=180.0)
    requiere_respuesta_inmediata: bool = False
    cantidad_reiterados: int = Field(default=0, ge=0)
    fecha_hora_contacto: datetime | None = None
    tipo_contacto: str = Field(default="Reclamo", max_length=60)
    codigo_gestor_asignado: str = Field(default="320", max_length=32)


class SolicitudCambiarEstadoReclamo(BaseModel):
    estado_destino: str = Field(
        ...,
        pattern="^(pendiente|en_proceso|en_revision|solucionado)$",
    )
    observacion: str = Field(default="", max_length=1000)


class SolicitudPrepararCierreVisita(BaseModel):
    descripcion_resolucion: str = Field(..., min_length=10, max_length=4000)


class SolicitudConfirmarCierreVisita(BaseModel):
    visita_id: int = Field(..., ge=1)
    mensaje_confirmacion_jefe: str = Field(default="Confirmado desde panel", max_length=500)


class SolicitudMarcarEnviadoSAC(BaseModel):
    forma_cierre_sac: str | None = Field(default=None, max_length=120)


class RespuestaEvidenciaResumen(BaseModel):
    id: int
    tipo_medio: str
    nombre_archivo_original: str
    ruta_almacenamiento: str
    tamano_bytes: int
    resumen_ia_opcional: str | None


class RespuestaVisitaResumen(BaseModel):
    id: int
    estado_visita: str
    descripcion_resolucion: str
    resumen_plan_entrega: str
    confirmado_por_jefe_en: datetime | None
    evidencias: list[RespuestaEvidenciaResumen]


class RespuestaReclamoItem(BaseModel):
    id: int
    numero_contacto_sac: str
    tipo_contacto: str
    codigo_gestor_asignado: str
    fecha_hora_contacto: datetime
    categoria_nombre: str
    descripcion_ciudadano: str
    barrio_nombre: str | None
    calle: str
    altura: str
    datos_adicionales_ubicacion: str
    telefono_extraido: str | None
    latitud: float | None
    longitud: float | None
    precision_ubicacion: str
    requiere_respuesta_inmediata: bool
    cantidad_reiterados: int
    estado_codigo: str
    estado_nombre: str
    enviado_a_sac_en: datetime | None
    forma_cierre_sac: str | None
    ultima_visita: RespuestaVisitaResumen | None = None


class RespuestaListaReclamos(BaseModel):
    total: int
    items: list[RespuestaReclamoItem]


class RespuestaImportacionSAC(BaseModel):
    lote_id: int
    nombre_archivo: str
    total_filas: int
    cantidad_insertados: int
    cantidad_actualizados: int
    cantidad_errores: int
    detalle_errores: list[dict[str, Any]]


class SolicitudGenerarRuta(BaseModel):
    maximo_paradas: int = Field(default=8, ge=1, le=25)
    origen_latitud: float | None = Field(default=None, ge=-90.0, le=90.0)
    origen_longitud: float | None = Field(default=None, ge=-180.0, le=180.0)
    origen_direccion: str | None = Field(default=None, max_length=255)
    incluir_en_proceso: bool = False


class RespuestaParadaRuta(BaseModel):
    orden_parada: int
    reclamo_id: int
    numero_contacto_sac: str
    categoria_nombre: str
    barrio_nombre: str | None
    direccion: str
    latitud: float | None
    longitud: float | None
    distancia_desde_anterior_km: float
    puntaje_prioridad: float
    aceptada_por_jefe: bool
    requiere_respuesta_inmediata: bool
    enlace_google_maps: str | None


class RespuestaPlanRuta(BaseModel):
    id: int
    fecha_planificada: date
    origen_direccion: str
    origen_latitud: float
    origen_longitud: float
    distancia_total_estimada_km: float
    estrategia_utilizada: str
    paradas: list[RespuestaParadaRuta]
    reclamos_sin_coordenadas: list[str] = Field(default_factory=list)


class SolicitudTomarCasosRuta(BaseModel):
    numeros_orden_o_sac: list[str] = Field(..., min_length=1)
