from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RespuestaProveedorIA:
    """Respuesta estructurada y telemetria de uso de tokens de una llamada al modelo."""

    contenido_texto: str
    modelo_utilizado: str
    tokens_entrada: int = 0
    tokens_salida: int = 0
    latencia_ms: int = 0
    datos_estructurados: dict[str, Any] = field(default_factory=dict)


class PuertoProveedorIA(ABC):
    """Puerto hexagonal para desacoplar Gemini Flash u otros modelos futuros."""

    @abstractmethod
    async def generar_texto(
        self,
        instruccion_sistema: str,
        mensaje_usuario: str,
        temperatura: float = 0.2,
    ) -> RespuestaProveedorIA:
        """Genera una respuesta de texto controlada."""

    @abstractmethod
    async def generar_json_estructurado(
        self,
        instruccion_sistema: str,
        mensaje_usuario: str,
    ) -> RespuestaProveedorIA:
        """Genera una salida JSON estricta para enrutamiento o extraccion."""

    @abstractmethod
    async def describir_imagen_opcional(
        self,
        imagen_bytes: bytes,
        mime_type: str,
        contexto_caso: str,
    ) -> RespuestaProveedorIA:
        """Analiza una imagen bajo demanda devolviendo un resumen breve de texto."""

    @abstractmethod
    async def transcribir_audio(
        self,
        audio_bytes: bytes,
        mime_type: str,
    ) -> RespuestaProveedorIA:
        """Transcribe una nota de voz en espanol a texto plano para su procesamiento."""
