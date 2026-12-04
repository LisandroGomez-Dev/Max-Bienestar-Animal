from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultadoAlmacenamiento:
    """Resultado de guardar un archivo multimedia optimizado."""

    ruta_almacenamiento: str
    tamano_bytes: int
    nombre_archivo: str


class PuertoAlmacenamientoEvidencias(ABC):
    """Puerto hexagonal para almacenamiento privado de fotos/evidencias opcionales."""

    @abstractmethod
    async def guardar_evidencia(
        self,
        reclamo_id: int,
        visita_id: int,
        contenido_bytes: bytes,
        nombre_original: str,
        mime_type: str,
    ) -> ResultadoAlmacenamiento:
        """Comprime si es imagen y guarda la evidencia en almacenamiento seguro."""

    @abstractmethod
    async def obtener_url_acceso_temporal(
        self,
        ruta_almacenamiento: str,
        expiracion_segundos: int = 3600,
    ) -> str:
        """Genera una URL firmada temporal o ruta de descarga controlada."""
