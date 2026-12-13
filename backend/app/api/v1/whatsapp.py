import json
import secrets
import time
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.aplicacion.agentes.orquestador_operativo import OrquestadorDeAgentesOperativos
from app.dominio.puertos.puerto_mensajeria import MensajeEntranteWhatsApp
from app.infraestructura.adaptadores.adaptador_whatsapp_meta_cloud import (
    AdaptadorWhatsAppMetaCloud,
)
from app.infraestructura.adaptadores.adaptador_whatsapp_simulador import (
    AdaptadorWhatsAppSimulador,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.nucleo.base_datos import obtener_motor_y_fabrica, obtener_sesion_bd
from app.nucleo.cache_memoria import guardar_cache, invalidar_prefijo_cache, obtener_cache
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.limitador_tasa import (
    enmascarar_telefono,
    logger_seguridad,
    obtener_ip_cliente,
)
from app.nucleo.seguridad import verificar_acceso_equipo, verificar_servicio_activo

router = APIRouter()

MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_IMAGEN_BYTES = 10 * 1024 * 1024
MAX_TEXTO_CHARS = 4000
MAX_TELEFONO_CHARS = 64
MAX_EDAD_MENSAJE_META_SEGUNDOS = 180
TTL_WAMID_SEGUNDOS = 86400.0
MIMES_IMAGEN_PERMITIDOS = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}
MIMES_AUDIO_PERMITIDOS = {
    "audio/webm",
    "audio/ogg",
    "audio/opus",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/wav",
    "audio/x-wav",
    "audio/aac",
}


def _normalizar_mime_audio(mime_crudo: str | None) -> str:
    base = (mime_crudo or "audio/webm").split(";", 1)[0].strip().lower()
    if base in MIMES_AUDIO_PERMITIDOS or base.startswith("audio/"):
        return base
    return "audio/webm"


@router.post("/simulador/mensaje")
async def enviar_mensaje_simulador(
    identificador_telefono: str = Form(default="jefe-movil-demo"),
    contenido_texto: str = Form(default=""),
    latitud: float | None = Form(default=None),
    longitud: float | None = Form(default=None),
    archivo: UploadFile | None = File(default=None),
    audio: UploadFile | None = File(default=None),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Recibe un mensaje del Simulador WhatsApp Demo y ejecuta el sistema multi-agente."""
    identificador_telefono = identificador_telefono.strip()[:MAX_TELEFONO_CHARS] or "jefe-movil-demo"
    contenido_texto = contenido_texto[:MAX_TEXTO_CHARS]
    media_bytes: bytes | None = None
    media_nombre: str | None = None
    media_mime: str | None = None
    audio_bytes: bytes | None = None
    audio_nombre: str | None = None
    audio_mime: str | None = None
    tipo_contenido = (
        "ubicacion"
        if (latitud is not None and longitud is not None and not contenido_texto.strip())
        else "texto"
    )

    if audio is not None:
        audio_bytes = await audio.read()
        if audio_bytes:
            if len(audio_bytes) > MAX_AUDIO_BYTES:
                raise HTTPException(
                    status_code=400,
                    detail="La nota de voz supera el maximo permitido de 5 MB.",
                )
            audio_nombre = audio.filename or "nota_voz.webm"
            audio_mime = _normalizar_mime_audio(audio.content_type)
            tipo_contenido = "audio"

    if archivo is not None:
        raw_archivo = await archivo.read()
        if raw_archivo:
            mime_archivo = (archivo.content_type or "").split(";", 1)[0].strip().lower()
            if mime_archivo.startswith("audio/") and audio_bytes is None:
                if len(raw_archivo) > MAX_AUDIO_BYTES:
                    raise HTTPException(
                        status_code=400,
                        detail="La nota de voz supera el maximo permitido de 5 MB.",
                    )
                audio_bytes = raw_archivo
                audio_nombre = archivo.filename or "nota_voz.ogg"
                audio_mime = _normalizar_mime_audio(mime_archivo)
                tipo_contenido = "audio"
            else:
                if len(raw_archivo) > MAX_IMAGEN_BYTES:
                    raise HTTPException(
                        status_code=400,
                        detail="La imagen supera el maximo permitido de 10 MB.",
                    )
                if mime_archivo and mime_archivo not in MIMES_IMAGEN_PERMITIDOS:
                    logger_seguridad.warning("archivo_rechazado mime=%s", mime_archivo)
                    raise HTTPException(
                        status_code=400,
                        detail="Formato de archivo no permitido. Solo imágenes JPG, PNG o WEBP, o audios.",
                    )
                media_bytes = raw_archivo
                media_nombre = archivo.filename or "foto_visita.jpg"
                media_mime = mime_archivo or "image/jpeg"
                tipo_contenido = "imagen"

    orquestador = OrquestadorDeAgentesOperativos(
        uow=UnidadDeTrabajoSQLAlchemy(sesion),
        mensajeria=AdaptadorWhatsAppSimulador(),
    )
    resultado = await orquestador.procesar_mensaje_entrante(
        MensajeEntranteWhatsApp(
            identificador_telefono=identificador_telefono,
            canal="simulador",
            tipo_contenido=tipo_contenido,
            contenido_texto=contenido_texto,
            latitud=latitud,
            longitud=longitud,
            media_bytes=media_bytes,
            media_nombre=media_nombre,
            media_mime=media_mime,
            audio_bytes=audio_bytes,
            audio_nombre=audio_nombre,
            audio_mime=audio_mime,
        )
    )
    return {
        "id_traza": resultado.id_traza,
        "respuesta_texto": resultado.respuesta_texto,
        "agente_responsable": resultado.agente_responsable,
        "estado_cierre_activo": resultado.estado_cierre_activo,
        "trazas_turno": resultado.trazas_turno,
        "datos_interactivos": resultado.datos_interactivos,
        "texto_transcrito": resultado.texto_transcrito,
    }


@router.get("/simulador/historial")
async def obtener_historial_simulador(
    identificador_telefono: str = Query(default="jefe-movil-demo"),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Devuelve historial de mensajes, trazas y consumo acumulado sin escrituras en GET."""
    clave_cache = f"simulador:historial:{identificador_telefono.strip()}"
    en_cache = obtener_cache(clave_cache)
    if en_cache is not None:
        return en_cache

    uow = UnidadDeTrabajoSQLAlchemy(sesion)
    sesion_wa = await uow.mensajeria.obtener_sesion_por_telefono(identificador_telefono)
    if sesion_wa is None:
        vacio = {
            "identificador_telefono": identificador_telefono.strip(),
            "estado_cierre_activo": "sin_cierre",
            "ultimo_plan_ruta_id": None,
            "mensajes": [],
            "trazas": [],
            "resumen_consumo": {
                "total_ejecuciones": 0,
                "tokens_entrada_total": 0,
                "tokens_salida_total": 0,
                "costo_estimado_total_usd": 0.0,
            },
        }
        guardar_cache(clave_cache, vacio, ttl_segundos=20.0)
        return vacio

    mensajes = await uow.mensajeria.listar_mensajes_sesion(sesion_wa.id, limite=60)
    trazas = await uow.mensajeria.listar_trazas_sesion(sesion_wa.id, limite=30)
    resumen_consumo = await uow.mensajeria.obtener_resumen_consumo(sesion_wa.id)
    tarjetas_por_traza = (sesion_wa.contexto_resumido_json or {}).get("tarjetas_por_traza") or {}

    respuesta = {
        "identificador_telefono": sesion_wa.identificador_telefono,
        "estado_cierre_activo": sesion_wa.estado_cierre_activo,
        "ultimo_plan_ruta_id": sesion_wa.ultimo_plan_ruta_id,
        "mensajes": [
            {
                "id": m.id,
                "direccion": m.direccion,
                "tipo_contenido": m.tipo_contenido,
                "contenido_texto": m.contenido_texto,
                "referencia_media": m.referencia_media,
                "agente_responsable": m.agente_responsable,
                "id_traza": m.id_traza,
                "creado_en": m.creado_en.isoformat(),
                "datos_interactivos": (
                    tarjetas_por_traza.get(m.id_traza)
                    if m.direccion == "saliente" and m.id_traza
                    else None
                ),
            }
            for m in mensajes
        ],
        "trazas": [
            {
                "id": t.id,
                "id_traza": t.id_traza,
                "nombre_agente": t.nombre_agente,
                "modelo_ia": t.modelo_ia,
                "tokens_entrada": t.tokens_entrada,
                "tokens_salida": t.tokens_salida,
                "costo_estimado_usd": float(t.costo_estimado_usd),
                "latencia_ms": t.latencia_ms,
                "herramientas_usadas": list(t.herramientas_usadas),
                "estado": t.estado,
                "creado_en": t.creado_en.isoformat(),
            }
            for t in trazas
        ],
        "resumen_consumo": resumen_consumo,
    }
    guardar_cache(clave_cache, respuesta, ttl_segundos=20.0)
    return respuesta


@router.post("/simulador/reiniciar")
async def reiniciar_simulador(
    identificador_telefono: str = Query(default="jefe-movil-demo"),
    _: str = Depends(verificar_acceso_equipo),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, str]:
    uow = UnidadDeTrabajoSQLAlchemy(sesion)
    async with uow:
        await uow.mensajeria.reiniciar_sesion(identificador_telefono)
        await uow.confirmar()
    invalidar_prefijo_cache("simulador:")
    return {"estado": "reiniciado", "identificador_telefono": identificador_telefono}


@router.get("/webhook")
async def verificar_webhook_meta(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> PlainTextResponse:
    """Handshake oficial de verificacion de Webhook para Meta WhatsApp Cloud API."""
    config = obtener_configuracion()
    if (
        hub_mode == "subscribe"
        and config.meta_whatsapp_verify_token
        and secrets.compare_digest(hub_verify_token, config.meta_whatsapp_verify_token)
    ):
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Token de verificacion Meta invalido.")


async def _procesar_mensaje_meta_en_segundo_plano(
    telefono: str,
    tipo: str,
    texto: str,
    lat: float | None,
    lng: float | None,
    media_id_audio: str | None,
) -> None:
    """Procesa mensajes de Meta en background para responder 200 OK inmediato y evitar reintentos."""
    adaptador_meta = AdaptadorWhatsAppMetaCloud()
    audio_bytes_meta, audio_mime_meta, audio_nombre_meta = None, None, None
    try:
        if media_id_audio:
            descargado = await adaptador_meta.descargar_media(media_id_audio)
            if descargado is not None:
                audio_bytes_meta, audio_mime_meta = descargado
                audio_nombre_meta = f"whatsapp_{media_id_audio}.ogg"

        _, fabrica = obtener_motor_y_fabrica()
        async with fabrica() as sesion:
            orquestador = OrquestadorDeAgentesOperativos(
                uow=UnidadDeTrabajoSQLAlchemy(sesion),
                mensajeria=adaptador_meta,
            )
            await orquestador.procesar_mensaje_entrante(
                MensajeEntranteWhatsApp(
                    identificador_telefono=telefono,
                    canal="meta_cloud",
                    tipo_contenido="texto" if tipo in {"text", "interactive"} else tipo,
                    contenido_texto=texto,
                    latitud=lat,
                    longitud=lng,
                    audio_bytes=audio_bytes_meta,
                    audio_nombre=audio_nombre_meta,
                    audio_mime=audio_mime_meta,
                )
            )
    except Exception:
        logger_seguridad.exception(
            "meta_procesamiento_fallido tel=%s",
            enmascarar_telefono(telefono),
        )


@router.post("/webhook")
async def recibir_webhook_meta(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    __: None = Depends(verificar_servicio_activo),
    sesion: AsyncSession = Depends(obtener_sesion_bd),
) -> dict[str, Any]:
    """Recibe eventos reales de Meta Cloud API validando firma HMAC-SHA256, deduplicando y respondiendo rapido."""
    payload_crudo = await request.body()
    adaptador_meta = AdaptadorWhatsAppMetaCloud()

    if not adaptador_meta.verificar_firma_webhook(payload_crudo, x_hub_signature_256):
        logger_seguridad.warning("webhook_firma_invalida ip=%s", obtener_ip_cliente(request))
        raise HTTPException(status_code=401, detail="Firma X-Hub-Signature-256 invalida.")

    try:
        datos = json.loads(payload_crudo.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Payload JSON invalido.") from exc

    config = obtener_configuracion()
    ejecutar_en_linea = obtener_sesion_bd in request.app.dependency_overrides
    orquestador_inline = (
        OrquestadorDeAgentesOperativos(
            uow=UnidadDeTrabajoSQLAlchemy(sesion),
            mensajeria=adaptador_meta,
        )
        if ejecutar_en_linea
        else None
    )

    procesados = 0
    ahora_epoch = int(time.time())
    for entrada in datos.get("entry", []):
        for cambio in entrada.get("changes", []):
            mensajes = cambio.get("value", {}).get("messages", [])
            for msg in mensajes:
                wamid = str(msg.get("id") or "").strip()
                if wamid:
                    clave_wamid = f"wa_wamid:{wamid}"
                    if obtener_cache(clave_wamid) is not None:
                        logger_seguridad.info("whatsapp_wamid_duplicado id=%s", wamid[:24])
                        continue
                    guardar_cache(clave_wamid, True, ttl_segundos=TTL_WAMID_SEGUNDOS)

                ts_raw = msg.get("timestamp")
                if ts_raw is not None and str(ts_raw).strip().isdigit():
                    edad_seg = ahora_epoch - int(str(ts_raw).strip())
                    if edad_seg > MAX_EDAD_MENSAJE_META_SEGUNDOS:
                        logger_seguridad.warning(
                            "whatsapp_mensaje_obsoleto edad_seg=%s",
                            edad_seg,
                        )
                        continue

                telefono = str(msg.get("from") or "").strip()[:MAX_TELEFONO_CHARS]
                if not telefono:
                    continue
                if not config.telefono_whatsapp_autorizado(telefono):
                    logger_seguridad.warning(
                        "whatsapp_numero_no_autorizado tel=%s",
                        enmascarar_telefono(telefono),
                    )
                    continue
                tipo = str(msg.get("type") or "text")
                texto = ""
                lat, lng = None, None
                media_id_audio: str | None = None
                if tipo == "text":
                    texto = str(msg.get("text", {}).get("body") or "")[:MAX_TEXTO_CHARS]
                elif tipo == "interactive":
                    inter = msg.get("interactive") or {}
                    seleccion = inter.get("button_reply") or inter.get("list_reply") or {}
                    texto = str(
                        seleccion.get("id") or seleccion.get("title") or ""
                    )[:MAX_TEXTO_CHARS]
                elif tipo == "location":
                    loc = msg.get("location", {})
                    lat = loc.get("latitude")
                    lng = loc.get("longitude")
                elif tipo == "audio":
                    media_id_audio = str(msg.get("audio", {}).get("id") or "") or None

                if ejecutar_en_linea and orquestador_inline is not None:
                    audio_bytes_meta, audio_mime_meta, audio_nombre_meta = None, None, None
                    if media_id_audio:
                        descargado = await adaptador_meta.descargar_media(media_id_audio)
                        if descargado is not None:
                            audio_bytes_meta, audio_mime_meta = descargado
                            audio_nombre_meta = f"whatsapp_{media_id_audio}.ogg"
                    await orquestador_inline.procesar_mensaje_entrante(
                        MensajeEntranteWhatsApp(
                            identificador_telefono=telefono,
                            canal="meta_cloud",
                            tipo_contenido="texto" if tipo in {"text", "interactive"} else tipo,
                            contenido_texto=texto,
                            latitud=lat,
                            longitud=lng,
                            audio_bytes=audio_bytes_meta,
                            audio_nombre=audio_nombre_meta,
                            audio_mime=audio_mime_meta,
                        )
                    )
                else:
                    background_tasks.add_task(
                        _procesar_mensaje_meta_en_segundo_plano,
                        telefono=telefono,
                        tipo=tipo,
                        texto=texto,
                        lat=lat,
                        lng=lng,
                        media_id_audio=media_id_audio,
                    )
                procesados += 1

    return {"recibido": True, "mensajes_procesados": procesados}
