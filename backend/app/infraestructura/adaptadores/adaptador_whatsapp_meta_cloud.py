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
CODIGOS_AREA_AR_2_DIGITOS = {"11"}


def _variante_argentina_whatsapp(telefono: str) -> str | None:
    """Convierte 549<area><num> al formato 54<area>15<num> exigido a veces por Meta en Argentina."""
    digitos = "".join(c for c in (telefono or "") if c.isdigit())
    if not (digitos.startswith("549") and len(digitos) == 13):
        return None
    sin_prefijo = digitos[3:]  # 10 digitos: area + numero local
    if sin_prefijo[:2] in CODIGOS_AREA_AR_2_DIGITOS:
        area, local = sin_prefijo[:2], sin_prefijo[2:]
    else:
        area, local = sin_prefijo[:3], sin_prefijo[3:]
    return f"54{area}15{local}"


def _truncar(texto: str | None, maximo: int) -> str:
    """Recorta textos a los limites estrictos de WhatsApp Cloud API sin cortar palabras bruscamente."""
    limpio = " ".join((texto or "").split()).strip()
    if len(limpio) <= maximo:
        return limpio
    return limpio[: max(1, maximo - 1)].rstrip() + "…"


def _payload_texto(identificador_telefono: str, texto: str) -> dict[str, Any]:
    return {
        "messaging_product": "whatsapp",
        "to": identificador_telefono,
        "type": "text",
        "text": {"preview_url": False, "body": (texto or "")[:4096]},
    }


def _payload_botones(
    identificador_telefono: str,
    header_texto: str,
    body_texto: str,
    footer_texto: str,
    botones: list[tuple[str, str]],
) -> dict[str, Any]:
    vistos: set[str] = set()
    buttons_payload: list[dict[str, Any]] = []
    for btn_id, titulo in botones[:3]:
        id_limpio = _truncar(btn_id, 256) or f"btn_{len(buttons_payload) + 1}"
        if id_limpio in vistos:
            id_limpio = f"{id_limpio[:240]}_{len(buttons_payload) + 1}"
        vistos.add(id_limpio)
        buttons_payload.append(
            {
                "type": "reply",
                "reply": {
                    "id": id_limpio,
                    "title": _truncar(titulo, 20),
                },
            }
        )
    return {
        "messaging_product": "whatsapp",
        "to": identificador_telefono,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "header": {"type": "text", "text": _truncar(header_texto, 60)},
            "body": {"text": _truncar(body_texto, 1024) or "Elegí una opción:"},
            "footer": {"text": _truncar(footer_texto, 60)},
            "action": {"buttons": buttons_payload},
        },
    }


def _payload_lista(
    identificador_telefono: str,
    header_texto: str,
    body_texto: str,
    footer_texto: str,
    texto_boton: str,
    titulo_seccion: str,
    filas: list[tuple[str, str, str]],
) -> dict[str, Any]:
    vistos: set[str] = set()
    rows_payload: list[dict[str, Any]] = []
    for row_id, titulo, descripcion in filas[:10]:
        id_limpio = _truncar(row_id, 200) or f"row_{len(rows_payload) + 1}"
        if id_limpio in vistos:
            id_limpio = f"{id_limpio[:185]}_{len(rows_payload) + 1}"
        vistos.add(id_limpio)
        fila_obj: dict[str, Any] = {
            "id": id_limpio,
            "title": _truncar(titulo, 24),
        }
        desc_limpia = _truncar(descripcion, 72)
        if desc_limpia:
            fila_obj["description"] = desc_limpia
        rows_payload.append(fila_obj)
    return {
        "messaging_product": "whatsapp",
        "to": identificador_telefono,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "header": {"type": "text", "text": _truncar(header_texto, 60)},
            "body": {"text": _truncar(body_texto, 1024) or "Seleccioná una opción de la lista:"},
            "footer": {"text": _truncar(footer_texto, 60)},
            "action": {
                "button": _truncar(texto_boton, 20),
                "sections": [
                    {
                        "title": _truncar(titulo_seccion, 24),
                        "rows": rows_payload,
                    }
                ],
            },
        },
    }


def construir_payloads_whatsapp(
    identificador_telefono: str,
    texto: str,
    datos_interactivos: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Traduce datos_interactivos a botones/listas nativas de Meta Cloud API con limites seguros."""
    if not isinstance(datos_interactivos, dict):
        return [_payload_texto(identificador_telefono, texto)]

    tipo = str(datos_interactivos.get("tipo") or "")

    if tipo == "tarjeta_selector_modo_ruta":
        botones = (
            [
                ("Si", "Sí, armar esa ruta"),
                ("Por barrio", "Por barrio"),
                ("Ruta general", "Ruta general"),
            ]
            if datos_interactivos.get("recomendacion_diaria")
            else [
                ("Por barrio", "Por barrio"),
                ("Por categoria", "Por categoría"),
                ("Ruta general", "Ruta general"),
            ]
        )
        return [
            _payload_botones(
                identificador_telefono=identificador_telefono,
                header_texto="🗺️ Planificación de Ruta",
                body_texto=texto,
                footer_texto="Max · Bienestar Animal",
                botones=botones,
            )
        ]

    if tipo == "tarjeta_selector_urgencias_modo":
        return [
            _payload_botones(
                identificador_telefono=identificador_telefono,
                header_texto="🚨 Casos Urgentes",
                body_texto=texto,
                footer_texto="Elegí cómo agrupar las urgencias",
                botones=[
                    ("Por barrio", "Por barrio"),
                    ("Por categoria", "Por categoría"),
                ],
            )
        ]

    if tipo == "tarjeta_selector_barrios":
        barrios = datos_interactivos.get("barrios") or []
        if not barrios:
            return [_payload_texto(identificador_telefono, texto)]
        filas = []
        for b in barrios[:10]:
            if not b.get("barrio_nombre"):
                continue
            dist = (
                b.get("distancia_desde_base_km")
                if b.get("distancia_desde_base_km") is not None
                else b.get("distancia_km")
            )
            desc = f"{b.get('total_casos', 0)} casos · {b.get('urgentes', 0)} urg." + (
                f" · {dist} km" if dist is not None else ""
            )
            filas.append(
                (
                    f"Barrio {b.get('barrio_nombre', '')}",
                    str(b.get("barrio_nombre") or "Barrio"),
                    desc,
                )
            )
        if not filas:
            return [_payload_texto(identificador_telefono, texto)]
        return [
            _payload_lista(
                identificador_telefono=identificador_telefono,
                header_texto="📍 Elegí un barrio",
                body_texto=texto,
                footer_texto="Tocá Ver barrios para elegir",
                texto_boton="Ver barrios",
                titulo_seccion="Barrios con casos",
                filas=filas,
            )
        ]

    if tipo == "tarjeta_selector_categorias":
        categorias = datos_interactivos.get("categorias") or []
        if not categorias:
            return [_payload_texto(identificador_telefono, texto)]
        filas = [
            (
                f"Categoria {c.get('categoria_nombre', '')}",
                str(c.get("categoria_nombre") or "Categoría"),
                f"{c.get('total_casos', 0)} casos · {c.get('urgentes', 0)} urgentes",
            )
            for c in categorias[:10]
            if c.get("categoria_nombre")
        ]
        if not filas:
            return [_payload_texto(identificador_telefono, texto)]
        return [
            _payload_lista(
                identificador_telefono=identificador_telefono,
                header_texto="📋 Elegí una categoría",
                body_texto=texto,
                footer_texto="Tocá Ver categorías para elegir",
                texto_boton="Ver categorías",
                titulo_seccion="Categorías activas",
                filas=filas,
            )
        ]

    if tipo == "tarjetas_ruta":
        paradas = datos_interactivos.get("paradas") or []
        if not paradas:
            return [_payload_texto(identificador_telefono, texto)]
        filtro = str(datos_interactivos.get("filtro_aplicado") or "Ruta de hoy")
        filas: list[tuple[str, str, str]] = [
            (
                "Tomamos todos los casos",
                "✅ Tomar todas",
                f"Asignar las {len(paradas)} paradas de esta ruta",
            )
        ]
        for p in paradas[:9]:
            prefijo_urg = "🚨 " if p.get("urgente") else ""
            filas.append(
                (
                    f"Tomamos {p.get('orden')}",
                    f"#{p.get('orden')} SAC {p.get('numero_contacto_sac')}",
                    f"{prefijo_urg}{p.get('barrio_nombre', '')} · {p.get('direccion', '')}",
                )
            )
        if len(texto or "") > 1024:
            return [
                _payload_texto(identificador_telefono, texto),
                _payload_lista(
                    identificador_telefono=identificador_telefono,
                    header_texto=f"🚗 {filtro}",
                    body_texto="Tocá el botón para tomar todas las paradas o elegir una específica.",
                    footer_texto="Max · Gestión en terreno",
                    texto_boton="Tomar paradas",
                    titulo_seccion="Paradas de la ruta",
                    filas=filas,
                ),
            ]
        return [
            _payload_lista(
                identificador_telefono=identificador_telefono,
                header_texto=f"🚗 {filtro}",
                body_texto=texto,
                footer_texto="Max · Gestión en terreno",
                texto_boton="Tomar paradas",
                titulo_seccion="Paradas de la ruta",
                filas=filas,
            )
        ]

    if tipo == "tarjeta_pregunta_fotos":
        sac = str(datos_interactivos.get("numero_contacto_sac") or "Caso")
        return [
            _payload_botones(
                identificador_telefono=identificador_telefono,
                header_texto=f"📸 Evidencia · {sac}",
                body_texto=texto,
                footer_texto="También podés enviar una foto",
                botones=[
                    ("Sin fotos", "Sin fotos, seguir"),
                    ("Cancelar cierre", "Cancelar"),
                ],
            )
        ]

    if tipo == "tarjeta_plan_entrega":
        if datos_interactivos.get("estado_plan") != "pendiente_confirmacion":
            return [_payload_texto(identificador_telefono, texto)]
        sac = str(datos_interactivos.get("numero_contacto_sac") or "Caso")
        return [
            _payload_botones(
                identificador_telefono=identificador_telefono,
                header_texto=f"📝 Confirmar · {sac}",
                body_texto=texto,
                footer_texto="Revisión antes de cerrar el caso",
                botones=[
                    ("Si, confirmar cierre", "✅ Confirmar cierre"),
                    ("Cancelar cierre", "❌ Cancelar"),
                ],
            )
        ]

    if tipo == "tarjeta_cierre_resultado":
        sig = datos_interactivos.get("siguiente_parada_sugerida")
        if not isinstance(sig, dict) or not sig:
            return [_payload_texto(identificador_telefono, texto)]
        sac = str(datos_interactivos.get("numero_contacto_sac") or "Caso")
        sac_sig = str(sig.get("numero_contacto_sac") or "").strip()
        botones_sig = (
            [
                (f"Tomamos {sac_sig}", "📍 Ir a la siguiente"),
                ("Ruta del dia", "🗺️ Ver ruta"),
            ]
            if sac_sig
            else [
                ("Ruta del dia", "🗺️ Ver ruta"),
            ]
        )
        return [
            _payload_botones(
                identificador_telefono=identificador_telefono,
                header_texto=f"✅ Caso {sac}",
                body_texto=texto,
                footer_texto="Max · Siguiente paso",
                botones=botones_sig,
            )
        ]

    if tipo == "tarjeta_casos_hoy":
        total_hoy = int(datos_interactivos.get("total_hoy") or 0)
        total_pend = int(datos_interactivos.get("total_pendientes") or 0)
        b_rec = str(datos_interactivos.get("barrio_recomendado") or "").strip()
        if total_hoy == 0:
            if total_pend <= 0:
                return [_payload_texto(identificador_telefono, texto)]
            botones_hoy = [
                ("Ruta general", "🗺️ Ver pendientes"),
                ("Por barrio", "📍 Ver por barrio"),
            ]
            header_hoy = "📥 Ingresos de hoy"
        elif b_rec:
            botones_hoy = [
                ("Si", "✅ Armar recomendada"),
                ("Por barrio", "📍 Ver por barrio"),
                ("Ruta general", "🗺️ Ruta de hoy"),
            ]
            header_hoy = f"📥 Ingresos de hoy ({total_hoy})"
        else:
            botones_hoy = [
                ("Ruta general", "🗺️ Ruta de hoy"),
                ("Por barrio", "📍 Ver por barrio"),
            ]
            header_hoy = f"📥 Ingresos de hoy ({total_hoy})"
        return [
            _payload_botones(
                identificador_telefono=identificador_telefono,
                header_texto=header_hoy,
                body_texto=texto,
                footer_texto="Max · Recomendación del día",
                botones=botones_hoy,
            )
        ]

    if tipo in {
        "propuesta_ruta_recomendada",
        "propuesta_cierre_ausencia",
        "propuesta_revision_pendiente",
    }:
        return [
            _payload_botones(
                identificador_telefono=identificador_telefono,
                header_texto="💡 Sugerencia de Max",
                body_texto=texto,
                footer_texto="Respondé con un toque",
                botones=[
                    ("Si", "✅ Sí, hacerlo"),
                    ("No", "No, gracias"),
                ],
            )
        ]

    return [_payload_texto(identificador_telefono, texto)]


class AdaptadorWhatsAppMetaCloud(PuertoMensajeriaWhatsApp):
    """Adaptador oficial de produccion para WhatsApp Business Cloud API (Meta)."""

    URL_BASE_GRAPH = "https://graph.facebook.com/v21.0"

    def __init__(self) -> None:
        config = obtener_configuracion()
        self.access_token = config.meta_whatsapp_access_token
        self.phone_number_id = config.meta_whatsapp_phone_number_id
        self.app_secret = config.meta_whatsapp_app_secret

    async def _enviar_payload_meta(
        self,
        cliente: httpx.AsyncClient,
        url: str,
        headers: dict[str, str],
        identificador_telefono: str,
        payload: dict[str, Any],
    ) -> httpx.Response:
        resp = await cliente.post(url, json=payload, headers=headers)
        if resp.status_code == 400 and "131030" in resp.text:
            variante_ar = _variante_argentina_whatsapp(identificador_telefono)
            if variante_ar and variante_ar != identificador_telefono:
                payload_ar = {**payload, "to": variante_ar}
                resp = await cliente.post(url, json=payload_ar, headers=headers)
        return resp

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
        datos_int = (metadatos or {}).get("datos_interactivos")
        payloads = construir_payloads_whatsapp(identificador_telefono, texto, datos_int)

        ultimo_json: dict[str, Any] = {}
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            for idx, payload in enumerate(payloads):
                resp = await self._enviar_payload_meta(
                    cliente, url, headers, identificador_telefono, payload
                )
                if (
                    resp.status_code == 400
                    and payload.get("type") == "interactive"
                    and "131030" not in resp.text
                ):
                    logger_seguridad.warning(
                        "meta_interactive_fallback idx=%s detalle=%s",
                        idx,
                        resp.text[:300],
                    )
                    if idx == 0:
                        fallback_payload = _payload_texto(identificador_telefono, texto)
                        resp = await self._enviar_payload_meta(
                            cliente, url, headers, identificador_telefono, fallback_payload
                        )
                    else:
                        continue
                if resp.status_code >= 400:
                    logger_seguridad.warning(
                        "meta_envio_fallido status=%s detalle=%s",
                        resp.status_code,
                        resp.text[:300],
                    )
                resp.raise_for_status()
                ultimo_json = resp.json()
        return ultimo_json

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
