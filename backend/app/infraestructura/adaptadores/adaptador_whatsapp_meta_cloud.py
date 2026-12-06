import hashlib
import hmac
from typing import Any
from urllib.parse import urlparse

import httpx

from app.dominio.puertos.puerto_mensajeria import PuertoMensajeriaWhatsApp
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.limitador_tasa import logger_seguridad

DOMINIOS_MEDIA_META_PERMITIDOS = (
    ".fbsbx.com",
    ".fbcdn.net",
    ".facebook.com",
    ".whatsapp.net",
)
MAX_MEDIA_DESCARGA_BYTES = 10 * 1024 * 1024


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

    @staticmethod
    def _es_url_media_meta_segura(url: str) -> bool:
        """Valida que la URL de descarga multimedia pertenezca a dominios oficiales de Meta por HTTPS."""
        try:
            analizada = urlparse(url)
        except ValueError:
            return False
        if analizada.scheme.lower() != "https":
            return False
        if analizada.username is not None or analizada.password is not None:
            return False
        host = (analizada.hostname or "").strip().lower()
        if not host:
            return False
        return any(
            host == sufijo.lstrip(".") or host.endswith(sufijo)
            for sufijo in DOMINIOS_MEDIA_META_PERMITIDOS
        )

    async def descargar_media(self, media_id: str) -> tuple[bytes, str] | None:
        """Descarga un archivo multimedia (ej. nota de voz ogg/opus) desde Meta Graph API."""
        if not self.access_token or not media_id:
            return None
        headers = {"Authorization": f"Bearer {self.access_token}"}
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as cliente:
            meta_resp = await cliente.get(
                f"{self.URL_BASE_GRAPH}/{media_id}",
                headers=headers,
            )
            meta_resp.raise_for_status()
            info = meta_resp.json()
            url_descarga = info.get("url")
            if not url_descarga or not self._es_url_media_meta_segura(str(url_descarga)):
                logger_seguridad.warning("ssrf_bloqueado media_id=%s", media_id)
                return None
            mime_type = str(info.get("mime_type") or "audio/ogg")
            bin_resp = await cliente.get(str(url_descarga), headers=headers)
            bin_resp.raise_for_status()
            if len(bin_resp.content) > MAX_MEDIA_DESCARGA_BYTES:
                logger_seguridad.warning(
                    "media_meta_excede_tamano media_id=%s bytes=%s",
                    media_id,
                    len(bin_resp.content),
                )
                return None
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
