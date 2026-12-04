from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MensajeEntranteWhatsApp:
    """Representacion normalizada de un mensaje entrante (Simulador o Meta Cloud)."""

    identificador_telefono: str
    canal: str
    tipo_contenido: str
    contenido_texto: str = ""
    latitud: float | None = None
    longitud: float | None = None
    media_bytes: bytes | None = None
    media_nombre: str | None = None
    media_mime: str | None = None
    audio_bytes: bytes | None = None
    audio_nombre: str | None = None
    audio_mime: str | None = None


class PuertoMensajeriaWhatsApp(ABC):
    """Puerto hexagonal que desacopla los agentes del proveedor concreto de WhatsApp."""

    @abstractmethod
    async def enviar_mensaje_texto(
        self,
        identificador_telefono: str,
        texto: str,
        metadatos: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Envia una respuesta textual al jefe de equipo."""

    @abstractmethod
    def verificar_firma_webhook(self, payload_crudo: bytes, firma_recibida: str | None) -> bool:
        """Valida autenticidad criptografica del webhook entrante."""
