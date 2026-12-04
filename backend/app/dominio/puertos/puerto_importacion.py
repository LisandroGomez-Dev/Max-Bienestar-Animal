from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ReclamoNormalizadoSAC:
    """Estructura limpia producida por la Capa Anticorrupcion desde el SAC."""

    numero_contacto_sac: str
    tipo_contacto: str
    codigo_gestor_asignado: str
    fecha_hora_contacto: datetime
    fecha_hora_asignacion_sac: datetime | None
    fecha_hora_visualizado_sac: datetime | None
    categoria_nombre: str
    descripcion_ciudadano: str
    barrio_nombre: str
    calle: str
    altura: str
    datos_adicionales_ubicacion: str
    telefono_extraido: str | None
    latitud: float | None
    longitud: float | None
    precision_ubicacion: str
    requiere_respuesta_inmediata: bool
    cantidad_reiterados: int
    fecha_ultimo_reiterado: datetime | None


class EstrategiaImportacionReclamos(ABC):
    """Patron Estrategia para soportar distintas fuentes de ingesta (Excel SAC, manual, etc.)."""

    @abstractmethod
    def parsear_archivo(
        self,
        contenido_bytes: bytes,
        nombre_archivo: str,
    ) -> tuple[list[ReclamoNormalizadoSAC], list[dict[str, str]]]:
        """Parsea un archivo fuente devolviendo registros normalizados y lista de errores por fila."""
