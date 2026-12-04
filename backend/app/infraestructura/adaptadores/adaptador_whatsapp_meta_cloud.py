import hashlib
import hmac
from typing import Any

import httpx

from app.dominio.puertos.puerto_mensajeria import PuertoMensajeriaWhatsApp
from app.nucleo.configuracion import obtener_configuracion


class AdaptadorWhatsAppMetaCloud(PuertoMensajeriaWhatsApp):
    """Adaptador oficial de produccion para WhatsApp Business Cloud API (Meta)."""

    URL_BASE_GRAPH = "https://graph.facebook.com/v21.0"

    def __init__(self) -> None:
        config = obtener_configuracion()
        self.access_token = config.meta_whatsapp_access_token
        self.phone_number_id = config.meta_whatsapp_phone_number_id
        self.app_secret = config.meta_whatsapp_app_secret

    async def enviar_mensaje_texto(
        self,
        identificador_telefono: str,
        texto: str,
        metadatos: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.URL_BASE_GRAPH}/{self.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": identificador_telefono,
            "type": "text",
            "text": {"preview_url": False, "body": texto[:4096]},
        }
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            resp = await cliente.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()

    async def descargar_media(self, media_id: str) -> tuple[bytes, str] | None:
        """Descarga un archivo multimedia (ej. nota de voz ogg/opus) desde Meta Graph API."""
        if not self.access_token or not media_id:
            return None
        headers = {"Authorization": f"Bearer {self.access_token}"}
        async with httpx.AsyncClient(timeout=20.0) as cliente:
            meta_resp = await cliente.get(
                f"{self.URL_BASE_GRAPH}/{media_id}",
                headers=headers,
            )
            meta_resp.raise_for_status()
            info = meta_resp.json()
            url_descarga = info.get("url")
            if not url_descarga:
                return None
            mime_type = str(info.get("mime_type") or "audio/ogg")
            bin_resp = await cliente.get(url_descarga, headers=headers)
            bin_resp.raise_for_status()
            return bin_resp.content, mime_type

    def verificar_firma_webhook(self, payload_crudo: bytes, firma_recibida: str | None) -> bool:
        """Verifica X-Hub-Signature-256 usando HMAC-SHA256 y comparacion en tiempo constante."""
        if not self.app_secret or not firma_recibida:
            return False
        if not firma_recibida.startswith("sha256="):
            return False
        firma_hex = firma_recibida[7:].strip().lower()
        esperada = hmac.new(
            self.app_secret.encode("utf-8"),
            msg=payload_crudo,
            digestmod=hashlib.sha256,
        ).hexdigest().lower()
        return hmac.compare_digest(firma_hex, esperada)
