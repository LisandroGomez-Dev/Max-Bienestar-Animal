from typing import Any

from app.dominio.puertos.puerto_mensajeria import PuertoMensajeriaWhatsApp


class AdaptadorWhatsAppSimulador(PuertoMensajeriaWhatsApp):
    """Adaptador Demo: devuelve mensajes estructurados para el simulador web."""

    async def enviar_mensaje_texto(
        self,
        identificador_telefono: str,
        texto: str,
        metadatos: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "canal": "simulador",
            "destinatario": identificador_telefono,
            "texto": texto,
            "metadatos": metadatos or {},
            "entregado": True,
        }

    def verificar_firma_webhook(self, payload_crudo: bytes, firma_recibida: str | None) -> bool:
        return True
