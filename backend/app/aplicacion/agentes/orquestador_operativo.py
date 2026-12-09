import re
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.aplicacion.agentes.agente_consultor_reclamos import AgenteConsultorDeReclamos
from app.aplicacion.agentes.agente_enrutador_mensajes import (
    PALABRAS_CIERRE_EXPLICITO,
    AgenteEnrutadorDeMensajes,
)
from app.aplicacion.agentes.agente_gestor_cierres import AgenteGestorDeCierres
from app.aplicacion.agentes.agente_planificador_rutas import (
    AgentePlanificadorDeRutas,
    RespuestaEspecialista,
)
from app.aplicacion.agentes.disyuntor_ia import DisyuntorProveedorIA
from app.dominio.maquina_estados import CodigoEstadoReclamo, EstadoCierreWhatsApp
from app.dominio.puertos.puerto_almacenamiento import PuertoAlmacenamientoEvidencias
from app.dominio.puertos.puerto_ia import PuertoProveedorIA
from app.dominio.puertos.puerto_mensajeria import (
    MensajeEntranteWhatsApp,
    PuertoMensajeriaWhatsApp,
)
from app.infraestructura.adaptadores.adaptador_almacenamiento import (
    crear_adaptador_almacenamiento,
)
from app.infraestructura.adaptadores.adaptador_gemini_flash import (
    AdaptadorGeminiFlash,
    calcular_costo_estimado_usd,
)
from app.infraestructura.adaptadores.adaptador_whatsapp_meta_cloud import (
    AdaptadorWhatsAppMetaCloud,
)
from app.infraestructura.adaptadores.adaptador_whatsapp_simulador import (
    AdaptadorWhatsAppSimulador,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.infraestructura.traductor_sac import normalizar_texto_clave
from app.nucleo.cache_memoria import invalidar_prefijo_cache
from app.nucleo.configuracion import obtener_configuracion


ZONA_HORARIA_ARGENTINA = timezone(timedelta(hours=-3))

INSTRUCCION_CONVERSACION_MAX = (
    "Sos Max, asistente operativo del equipo de campo de Bienestar Animal. "
    "Respondé de forma respetuosa y directa, tratando al interlocutor de usted. "
    "REGLA ESTRICTA DE ESTILO: respuestas cortas (máximo 2 frases), SIN repetir saludos ni expresiones de relleno, "
    "y usá la palabra 'jefe' como máximo UNA vez por oración. "
    "Si el jefe pregunta qué casos llegaron hoy o cuántos entraron, respondé exacto según 'Ingresados hoy' del PANORAMA OPERATIVO EN VIVO. "
    "Si te consultan por barrios afectados, categorías concentradas, urgencias o cómo optimizar tiempo, "
    "usá UNICAMENTE los datos reales del PANORAMA OPERATIVO EN VIVO provisto, "
    "recomendá dónde ir y cerrá preguntando '¿Le armo esa ruta?'. "
    "Si el mensaje del jefe resulta confuso o incompleto, pedí una aclaración breve sin inventar datos. "
    "NUNCA muestres listas numeradas largas ni menús de comandos. "
    "NO digas 'Soy Max' ni te presentes salvo que te pregunten cómo te llamás."
)

FRASES_AUSENCIA_DOMICILIO = (
    "no habia nadie",
    "no hay nadie",
    "no atiende nadie",
    "no atendio nadie",
    "no me atiende",
    "no nos atendio",
    "no nos atiende",
    "no encontramos a nadie",
    "no encontre a nadie",
    "nadie en el domicilio",
    "nadie en la casa",
    "domicilio vacio",
    "casa vacia",
    "no respondio nadie",
    "no responde nadie",
)

FRASES_SI_PROPUESTA = {
    "si",
    "dale",
    "bueno",
    "ok",
    "claro",
    "confirmo",
    "pasalo",
    "si pasalo",
    "marcalo",
    "hacelo",
    "por favor",
    "si por favor",
    "de acuerdo",
    "si jefe",
    "si, jefe",
}

FRASES_NO_PROPUESTA = {
    "no",
    "todavia no",
    "dejalo",
    "dejalo asi",
    "cancelar",
    "no gracias",
    "despues",
    "ahora no",
}

FRASES_PARTE_JORNADA = (
    "listo por hoy",
    "hasta manana",
    "terminamos por hoy",
    "cerramos el dia",
    "cerramos la jornada",
    "resumen del dia",
    "parte del dia",
    "como nos fue hoy",
    "fin de jornada",
)

TIPOS_TARJETA_UI = {
    "tarjetas_ruta",
    "tarjeta_ficha_reclamo",
    "tarjeta_plan_entrega",
    "tarjeta_cierre_resultado",
    "tarjeta_pregunta_fotos",
    "tarjeta_selector_modo_ruta",
    "tarjeta_selector_barrios",
    "tarjeta_selector_categorias",
    "tarjeta_selector_urgencias_modo",
    "tarjeta_casos_hoy",
}


@dataclass
class ResultadoOrquestacionTurno:
    """Resultado completo devuelto al canal WhatsApp o Simulador Demo."""

    id_traza: str
    respuesta_texto: str
    agente_responsable: str
    estado_cierre_activo: str
    trazas_turno: list[dict[str, Any]] = field(default_factory=list)
    datos_interactivos: dict[str, Any] | None = None
    texto_transcrito: str | None = None


class OrquestadorDeAgentesOperativos:
    """Orquestador jerarquico con Guardia de Estado (0 tokens), Disyuntor y Telemetria."""

    NOMBRE_ORQUESTADOR = "OrquestadorDeAgentesOperativos"

    def __init__(
        self,
        uow: UnidadDeTrabajoSQLAlchemy,
        proveedor_ia: PuertoProveedorIA | None = None,
        mensajeria: PuertoMensajeriaWhatsApp | None = None,
        almacenamiento: PuertoAlmacenamientoEvidencias | None = None,
        disyuntor: DisyuntorProveedorIA | None = None,
    ) -> None:
        self.uow = uow
        self.proveedor_ia = proveedor_ia or AdaptadorGeminiFlash()
        self.mensajeria = mensajeria or self._crear_mensajeria_por_defecto()
        self.almacenamiento = almacenamiento or crear_adaptador_almacenamiento()
        self.disyuntor = disyuntor or DisyuntorProveedorIA()

        self.agente_enrutador = AgenteEnrutadorDeMensajes(
            proveedor_ia=self.proveedor_ia,
            disyuntor=self.disyuntor,
        )
        self.agente_rutas = AgentePlanificadorDeRutas(uow=self.uow)
        self.agente_consultor = AgenteConsultorDeReclamos(
            uow=self.uow,
            proveedor_ia=self.proveedor_ia,
            disyuntor=self.disyuntor,
        )
        self.agente_cierres = AgenteGestorDeCierres(
            uow=self.uow,
            almacenamiento=self.almacenamiento,
            proveedor_ia=self.proveedor_ia,
            disyuntor=self.disyuntor,
        )

    @staticmethod
    def _crear_mensajeria_por_defecto() -> PuertoMensajeriaWhatsApp:
        config = obtener_configuracion()
        if config.whatsapp_provider == "meta_cloud":
            return AdaptadorWhatsAppMetaCloud()
        return AdaptadorWhatsAppSimulador()

    async def procesar_mensaje_entrante(
        self,
        mensaje: MensajeEntranteWhatsApp,
    ) -> ResultadoOrquestacionTurno:
        id_traza = uuid4().hex[:16]
        trazas_turno: list[dict[str, Any]] = []
        fecha_hoy_ar = datetime.now(ZONA_HORARIA_ARGENTINA).date().isoformat()

        async with self.uow:
            sesion_wa = await self.uow.mensajeria.obtener_o_crear_sesion(
                identificador_telefono=mensaje.identificador_telefono,
                canal=mensaje.canal,
            )
            await self.uow.confirmar()
            await self.uow.sesion.refresh(sesion_wa)

        ctx_inicial = dict(sesion_wa.contexto_resumido_json or {})
        es_primer_turno_del_dia = ctx_inicial.get("ultimo_saludo_fecha") != fecha_hoy_ar
        texto_transcrito: str | None = None
        mensaje_efectivo = mensaje

        # Paso 0: Transcripcion de nota de voz / audio con Gemini Flash
        if mensaje.audio_bytes:
            audio_mime = (mensaje.audio_mime or "audio/webm").split(";", 1)[0].strip().lower()
            audio_bytes_val = mensaje.audio_bytes
            resp_audio, degradado_audio, err_audio = (
                await self.disyuntor.ejecutar_con_respaldo(
                    lambda: self.proveedor_ia.transcribir_audio(audio_bytes_val, audio_mime)
                )
            )
            texto_transcrito = (
                resp_audio.contenido_texto.strip()
                if not degradado_audio and resp_audio is not None and resp_audio.contenido_texto
                else ""
            )
            trazas_turno.append(
                await self._guardar_traza(
                    id_traza=id_traza,
                    sesion_whatsapp_id=sesion_wa.id,
                    nombre_agente="MaxTranscriptorAudio",
                    modelo_ia=(
                        resp_audio.modelo_utilizado
                        if resp_audio is not None and not degradado_audio
                        else "audio_no_transcrito"
                    ),
                    tokens_entrada=resp_audio.tokens_entrada if resp_audio else 0,
                    tokens_salida=resp_audio.tokens_salida if resp_audio else 0,
                    costo_usd=(
                        calcular_costo_estimado_usd(
                            resp_audio.tokens_entrada, resp_audio.tokens_salida
                        )
                        if resp_audio
                        else 0.0
                    ),
                    latencia_ms=resp_audio.latencia_ms if resp_audio else 0,
                    herramientas=["transcribir_audio"],
                    estado="degradado" if degradado_audio or not texto_transcrito else "exito",
                    mensaje_error=err_audio,
                )
            )

            if not texto_transcrito:
                saludo_prefijo = "¡Buen día, jefe! " if es_primer_turno_del_dia else "Jefe, "
                texto_fallo = (
                    f"{saludo_prefijo}no llegué a escuchar bien esa nota de voz. "
                    "¿Me la repite o me la escribe?"
                )
                async with self.uow:
                    sesion_err = await self.uow.mensajeria.obtener_o_crear_sesion(
                        identificador_telefono=mensaje.identificador_telefono,
                        canal=mensaje.canal,
                    )
                    await self.uow.mensajeria.registrar_mensaje(
                        sesion_whatsapp_id=sesion_err.id,
                        direccion="entrante",
                        tipo_contenido="audio",
                        contenido_texto="[Nota de voz sin transcripción]",
                        referencia_media=mensaje.audio_nombre or "nota_voz.webm",
                        id_traza=id_traza,
                    )
                    await self.uow.mensajeria.registrar_mensaje(
                        sesion_whatsapp_id=sesion_err.id,
                        direccion="saliente",
                        tipo_contenido="texto",
                        contenido_texto=texto_fallo,
                        agente_responsable=self.NOMBRE_ORQUESTADOR,
                        id_traza=id_traza,
                    )
                    if es_primer_turno_del_dia:
                        ctx_err = dict(sesion_err.contexto_resumido_json or {})
                        ctx_err["ultimo_saludo_fecha"] = fecha_hoy_ar
                        sesion_err.contexto_resumido_json = ctx_err
                    await self.uow.confirmar()
                    estado_err = sesion_err.estado_cierre_activo
                invalidar_prefijo_cache("simulador:")
                await self.mensajeria.enviar_mensaje_texto(
                    identificador_telefono=mensaje.identificador_telefono,
                    texto=texto_fallo,
                    metadatos={"id_traza": id_traza, "agente": self.NOMBRE_ORQUESTADOR},
                )
                return ResultadoOrquestacionTurno(
                    id_traza=id_traza,
                    respuesta_texto=texto_fallo,
                    agente_responsable=self.NOMBRE_ORQUESTADOR,
                    estado_cierre_activo=estado_err,
                    trazas_turno=trazas_turno,
                    datos_interactivos=None,
                    texto_transcrito=None,
                )

            contenido_efectivo = (
                f"{texto_transcrito}\n{mensaje.contenido_texto}".strip()
                if mensaje.contenido_texto.strip()
                else texto_transcrito
            )
            tipo_entrante = "audio_imagen" if mensaje.media_bytes else "audio"
            mensaje_efectivo = replace(
                mensaje,
                contenido_texto=contenido_efectivo,
                tipo_contenido=tipo_entrante,
            )

        async with self.uow:
            referencia_entrante = (
                mensaje_efectivo.media_nombre or "foto_visita.jpg"
                if mensaje_efectivo.media_bytes
                else (
                    mensaje_efectivo.audio_nombre or "nota_voz.webm"
                    if mensaje_efectivo.audio_bytes
                    else mensaje_efectivo.media_nombre
                )
            )
            await self.uow.mensajeria.registrar_mensaje(
                sesion_whatsapp_id=sesion_wa.id,
                direccion="entrante",
                tipo_contenido=mensaje_efectivo.tipo_contenido,
                contenido_texto=mensaje_efectivo.contenido_texto,
                referencia_media=referencia_entrante,
                id_traza=id_traza,
            )
            await self.uow.confirmar()
            await self.uow.sesion.refresh(sesion_wa)

        ctx_antes_turno = dict(sesion_wa.contexto_resumido_json or {})
        propuesta_pendiente = ctx_antes_turno.get("propuesta_cierre_ausencia")
        limpiar_propuesta_ausencia = bool(propuesta_pendiente)
        propuesta_ruta_pendiente = ctx_antes_turno.get("propuesta_ruta_recomendada")
        limpiar_propuesta_ruta = bool(propuesta_ruta_pendiente)
        propuesta_revision_pend = ctx_antes_turno.get("propuesta_revision_pendiente")
        limpiar_propuesta_revision = bool(propuesta_revision_pend)

        # Guardia de Estado HITL (0 tokens): si estamos dentro del flujo guiado de cierre
        if sesion_wa.estado_cierre_activo in {
            EstadoCierreWhatsApp.RECOLECTANDO_EVIDENCIA,
            EstadoCierreWhatsApp.PREGUNTANDO_FOTOS,
            EstadoCierreWhatsApp.ESPERANDO_CONFIRMACION_JEFE,
            EstadoCierreWhatsApp.CORRIGIENDO_DESCRIPCION,
        }:
            t0 = time.perf_counter()
            trazas_turno.append(
                await self._guardar_traza(
                    id_traza=id_traza,
                    sesion_whatsapp_id=sesion_wa.id,
                    nombre_agente=self.NOMBRE_ORQUESTADOR,
                    modelo_ia="guardia_estado_hitl_0_tokens",
                    tokens_entrada=0,
                    tokens_salida=0,
                    costo_usd=0.0,
                    latencia_ms=int((time.perf_counter() - t0) * 1000),
                    herramientas=["guardia_estado_cierre"],
                    estado="exito",
                )
            )
            respuesta_esp = await self.agente_cierres.procesar_cierre(
                sesion_wa=sesion_wa,
                contenido_texto=mensaje_efectivo.contenido_texto,
                numero_contacto_sac=AgenteEnrutadorDeMensajes._extraer_nro_sac(
                    mensaje_efectivo.contenido_texto
                ),
                media_bytes=mensaje_efectivo.media_bytes,
                media_nombre=mensaje_efectivo.media_nombre,
                media_mime=mensaje_efectivo.media_mime,
            )
        else:
            respuesta_esp = None
            texto_prop_norm = normalizar_texto_clave(
                mensaje_efectivo.contenido_texto
            ).strip(" .!¡¿?")

            # 0a. Propuesta pendiente de ruta recomendada en chat libre -> Generar tarjetas de ruta
            if isinstance(propuesta_ruta_pendiente, dict) and respuesta_esp is None:
                frases_si_ruta = FRASES_SI_PROPUESTA | {"armala", "si armala", "armame", "vamos", "hacela"}
                es_si_ruta = self._es_respuesta_corta_afirmativa(
                    texto_prop_norm,
                    frases_extra=frases_si_ruta,
                    prefijos_extra=("armala", "armame", "vamos "),
                )
                es_no_ruta = self._es_respuesta_corta_negativa(texto_prop_norm)
                if es_si_ruta:
                    barrio_id_raw = propuesta_ruta_pendiente.get("barrio_id")
                    cat_id_raw = propuesta_ruta_pendiente.get("categoria_id")
                    respuesta_esp = await self.agente_rutas.planificar_ruta(
                        sesion_wa=sesion_wa,
                        barrio_id=int(barrio_id_raw) if barrio_id_raw is not None else None,
                        categoria_id=int(cat_id_raw) if cat_id_raw is not None else None,
                        solo_urgentes=bool(propuesta_ruta_pendiente.get("solo_urgentes")),
                        modo_cercania_estricta=barrio_id_raw is not None,
                        etiqueta_filtro=str(
                            propuesta_ruta_pendiente.get("etiqueta_filtro") or "Ruta recomendada"
                        ),
                    )
                elif es_no_ruta:
                    respuesta_esp = RespuestaEspecialista(
                        nombre_agente=self.agente_rutas.NOMBRE_AGENTE,
                        mensaje_texto="Perfecto, jefe. Dígame qué otra zona o categoría prefiere ver.",
                        herramientas_usadas=[],
                    )

            # 0b. Propuesta pendiente por ausencia en domicilio -> Confirmar pase directo al Plan
            if isinstance(propuesta_pendiente, dict) and propuesta_pendiente.get("reclamo_id") and respuesta_esp is None:
                es_afirmativo = self._es_respuesta_corta_afirmativa(texto_prop_norm)
                es_negativo = self._es_respuesta_corta_negativa(texto_prop_norm)
                if es_afirmativo:
                    respuesta_esp = await self.agente_cierres.preparar_plan_desde_propuesta(
                        sesion_wa=sesion_wa,
                        reclamo_id=int(propuesta_pendiente["reclamo_id"]),
                        descripcion_resolucion=str(
                            propuesta_pendiente.get("descripcion_propuesta")
                            or "Se visitó el domicilio y no había nadie presente."
                        ),
                    )
                elif es_negativo:
                    respuesta_esp = RespuestaEspecialista(
                        nombre_agente=self.agente_cierres.NOMBRE_AGENTE,
                        mensaje_texto="Perfecto, jefe, lo dejo en proceso. Avíseme cómo seguimos.",
                        herramientas_usadas=[],
                    )

            # 0b2. Propuesta pendiente de En revision / Reactivacion -> Confirmar ejecucion
            if isinstance(propuesta_revision_pend, dict) and respuesta_esp is None:
                frases_si_rev = FRASES_SI_PROPUESTA | {"confirmar", "confirma", "mandalo", "ponelos", "reactivalos", "si pasalos"}
                es_afirmativo = self._es_respuesta_corta_afirmativa(
                    texto_prop_norm, frases_extra=frases_si_rev
                )
                es_negativo = self._es_respuesta_corta_negativa(texto_prop_norm)
                if es_afirmativo:
                    ids_obj = [int(x) for x in (propuesta_revision_pend.get("reclamo_ids") or [])]
                    if propuesta_revision_pend.get("accion") == "reactivar":
                        respuesta_esp = await self.agente_cierres.ejecutar_reactivacion_revision(
                            reclamo_ids=ids_obj,
                            motivo=str(propuesta_revision_pend.get("motivo_formal") or "Reactivado desde WhatsApp"),
                        )
                    else:
                        respuesta_esp = await self.agente_cierres.ejecutar_pase_a_revision(
                            sesion_wa=sesion_wa,
                            reclamo_ids=ids_obj,
                            motivo_formal=str(
                                propuesta_revision_pend.get("motivo_formal")
                                or "Imposibilidad operativa temporal para visitar el reclamo."
                            ),
                            titulo_aviso=str(
                                propuesta_revision_pend.get("titulo_aviso")
                                or "Aviso En revisión para SAC"
                            ),
                        )
                elif es_negativo:
                    respuesta_esp = RespuestaEspecialista(
                        nombre_agente=self.agente_cierres.NOMBRE_AGENTE,
                        mensaje_texto="Perfecto, jefe, quedan sin cambios.",
                        herramientas_usadas=[],
                    )

            # 0c. Detectar aviso de ausencia en domicilio (ej. 'no había nadie')
            if respuesta_esp is None and self._detectar_ausencia_en_domicilio(
                mensaje_efectivo.contenido_texto
            ):
                respuesta_esp = await self._proponer_cierre_por_ausencia(
                    sesion_wa=sesion_wa,
                    contenido_texto=mensaje_efectivo.contenido_texto,
                )

            if respuesta_esp is None:
                # 1. AgenteEnrutadorDeMensajes clasifica intencion con contexto de sesion
                contexto_sesion = dict(sesion_wa.contexto_resumido_json or {})
                caso_activo_id = contexto_sesion.get("caso_activo_id")
                caso_activo_sac = contexto_sesion.get("caso_activo_sac")
                flujo_ruta_activo = bool(contexto_sesion.get("flujo_ruta"))
                enrutamiento = await self.agente_enrutador.clasificar(
                    contenido_texto=mensaje_efectivo.contenido_texto,
                    tiene_media=mensaje_efectivo.media_bytes is not None,
                    tiene_ubicacion=(
                        mensaje_efectivo.latitud is not None
                        and mensaje_efectivo.longitud is not None
                    ),
                    tiene_ruta_reciente=sesion_wa.ultimo_plan_ruta_id is not None,
                    tiene_caso_activo=caso_activo_id is not None,
                    caso_activo_sac=str(caso_activo_sac) if caso_activo_sac else None,
                    flujo_ruta_activo=flujo_ruta_activo,
                )
                trazas_turno.append(
                    await self._guardar_traza(
                        id_traza=id_traza,
                        sesion_whatsapp_id=sesion_wa.id,
                        nombre_agente=self.agente_enrutador.NOMBRE_AGENTE,
                        modelo_ia=enrutamiento.modelo_ia,
                        tokens_entrada=enrutamiento.tokens_entrada,
                        tokens_salida=enrutamiento.tokens_salida,
                        costo_usd=enrutamiento.costo_usd,
                        latencia_ms=enrutamiento.latencia_ms,
                        herramientas=[f"clasificar:{enrutamiento.intencion}"],
                        estado=enrutamiento.estado_traza,
                        mensaje_error=enrutamiento.mensaje_error,
                    )
                )

                # 2. Despacho al especialista correspondiente
                respuesta_esp = await self._despachar_especialista(
                    intencion=enrutamiento.intencion,
                    sesion_wa=sesion_wa,
                    mensaje=mensaje_efectivo,
                    numero_contacto_sac=enrutamiento.numero_contacto_sac,
                    numeros_parada=enrutamiento.numeros_parada,
                    id_traza=id_traza,
                    es_primer_turno_del_dia=es_primer_turno_del_dia,
                )

        # Saludo educado automatico de Max la primera vez de cada dia (UTC-3) sin duplicar saludos
        if es_primer_turno_del_dia:
            texto_inicio = normalizar_texto_clave(respuesta_esp.mensaje_texto.lstrip("¡! \t\n"))
            prefijos_saludo = (
                "buen dia",
                "muy buen",
                "buenos dias",
                "hola",
                "buenas",
            )
            if not any(texto_inicio.startswith(p) for p in prefijos_saludo):
                cuerpo = respuesta_esp.mensaje_texto.lstrip()
                cuerpo_lower = cuerpo.lower()
                for prefijo in ("jefe,", "jefe:"):
                    if cuerpo_lower.startswith(prefijo):
                        cuerpo = cuerpo[len(prefijo) :].lstrip()
                        if cuerpo:
                            cuerpo = cuerpo[0].upper() + cuerpo[1:]
                        break
                respuesta_esp.mensaje_texto = f"¡Buen día, jefe! {cuerpo}"
            if (
                respuesta_esp.datos_interactivos
                and respuesta_esp.datos_interactivos.get("tipo") in TIPOS_TARJETA_UI
            ):
                respuesta_esp.datos_interactivos = {
                    **respuesta_esp.datos_interactivos,
                    "saludo_del_dia": "¡Buen día, jefe!",
                }

        respuesta_esp.mensaje_texto = self._pulir_respuesta_max(respuesta_esp.mensaje_texto)

        trazas_turno.append(
            await self._guardar_traza(
                id_traza=id_traza,
                sesion_whatsapp_id=sesion_wa.id,
                nombre_agente=respuesta_esp.nombre_agente,
                modelo_ia=respuesta_esp.modelo_ia,
                tokens_entrada=respuesta_esp.tokens_entrada,
                tokens_salida=respuesta_esp.tokens_salida,
                costo_usd=respuesta_esp.costo_usd,
                latencia_ms=respuesta_esp.latencia_ms,
                herramientas=respuesta_esp.herramientas_usadas,
                estado=respuesta_esp.estado_traza,
                mensaje_error=respuesta_esp.mensaje_error,
            )
        )

        # Enviar respuesta por el puerto de mensajeria y registrar en historial
        metadatos_envio: dict[str, Any] = {
            "id_traza": id_traza,
            "agente": respuesta_esp.nombre_agente,
        }
        if respuesta_esp.datos_interactivos:
            metadatos_envio["datos_interactivos"] = respuesta_esp.datos_interactivos

        await self.mensajeria.enviar_mensaje_texto(
            identificador_telefono=mensaje.identificador_telefono,
            texto=respuesta_esp.mensaje_texto,
            metadatos=metadatos_envio,
        )

        async with self.uow:
            sesion_final = await self.uow.mensajeria.obtener_o_crear_sesion(
                identificador_telefono=mensaje.identificador_telefono,
                canal=mensaje.canal,
            )
            await self.uow.mensajeria.registrar_mensaje(
                sesion_whatsapp_id=sesion_final.id,
                direccion="saliente",
                tipo_contenido="texto",
                contenido_texto=respuesta_esp.mensaje_texto,
                agente_responsable=respuesta_esp.nombre_agente,
                id_traza=id_traza,
            )
            datos_int = respuesta_esp.datos_interactivos
            if datos_int:
                contexto_actual = dict(sesion_final.contexto_resumido_json or {})
                tarjetas = dict(contexto_actual.get("tarjetas_por_traza") or {})
                tipo_int = datos_int.get("tipo")
                tiene_flujo_ruta = "flujo_ruta" in datos_int
                flujo_ruta_valor = datos_int.get("flujo_ruta")
                propuesta_ruta_card = datos_int.get("propuesta_ruta_recomendada")
                foco_consulta_nuevo = datos_int.get("foco_consulta")

                if tipo_int in TIPOS_TARJETA_UI:
                    card_limpia = {
                        k: v
                        for k, v in datos_int.items()
                        if k not in {"flujo_ruta", "propuesta_ruta_recomendada", "foco_consulta"}
                    }
                    tarjetas[id_traza] = card_limpia
                    while len(tarjetas) > 20:
                        clave_antigua = next(iter(tarjetas))
                        tarjetas.pop(clave_antigua, None)

                if tipo_int == "tarjeta_ficha_reclamo":
                    sesion_final.contexto_resumido_json = {
                        **contexto_actual,
                        "tarjetas_por_traza": tarjetas,
                        "caso_activo_id": datos_int.get("reclamo_id"),
                        "caso_activo_sac": datos_int.get("numero_contacto_sac"),
                    }
                elif tipo_int == "tarjeta_plan_entrega":
                    reclamo_plan_id = datos_int.get("reclamo_id")
                    tarjetas_act: dict[str, Any] = {}
                    for traza_k, card in tarjetas.items():
                        if (
                            isinstance(card, dict)
                            and card.get("tipo") == "tarjeta_pregunta_fotos"
                            and card.get("reclamo_id") == reclamo_plan_id
                        ):
                            tarjetas_act[traza_k] = {**card, "resuelta": True}
                        else:
                            tarjetas_act[traza_k] = card
                    sesion_final.contexto_resumido_json = {
                        **contexto_actual,
                        "tarjetas_por_traza": tarjetas_act,
                    }
                elif tipo_int == "tarjeta_cierre_resultado":
                    estado_res = datos_int.get("estado_resultado")
                    reclamo_res_id = datos_int.get("reclamo_id")
                    nuevo_ctx = dict(contexto_actual)

                    if estado_res in {"solucionado", "anulado", "corrigiendo_descripcion"}:
                        nuevo_estado_plan = (
                            "confirmado" if estado_res == "solucionado" else "anulado"
                        )
                        tarjetas_act = {}
                        for traza_k, card in tarjetas.items():
                            if (
                                isinstance(card, dict)
                                and card.get("tipo") == "tarjeta_plan_entrega"
                                and card.get("reclamo_id") == reclamo_res_id
                            ):
                                tarjetas_act[traza_k] = {
                                    **card,
                                    "estado_plan": nuevo_estado_plan,
                                }
                            elif (
                                isinstance(card, dict)
                                and card.get("tipo") == "tarjeta_pregunta_fotos"
                                and card.get("reclamo_id") == reclamo_res_id
                            ):
                                tarjetas_act[traza_k] = {**card, "resuelta": True}
                            else:
                                tarjetas_act[traza_k] = card
                        tarjetas = tarjetas_act

                    if estado_res in {"solucionado", "en_revision"}:
                        if nuevo_ctx.get("caso_activo_id") == reclamo_res_id:
                            nuevo_ctx["caso_activo_id"] = None
                            nuevo_ctx["caso_activo_sac"] = None
                        nuevo_ctx["casos_tomados_recientes"] = [
                            rid
                            for rid in (nuevo_ctx.get("casos_tomados_recientes") or [])
                            if rid != reclamo_res_id
                        ]

                    nuevo_ctx["tarjetas_por_traza"] = tarjetas
                    sesion_final.contexto_resumido_json = nuevo_ctx
                elif tipo_int == "actualizacion_paradas_tomadas":
                    plan_id_upd = datos_int.get("plan_id")
                    ids_tomados_list = list(datos_int.get("ids_reclamos") or [])
                    ids_set = set(ids_tomados_list)
                    tarjetas_actualizadas: dict[str, Any] = {}
                    for traza_k, card in tarjetas.items():
                        if isinstance(card, dict) and card.get("plan_id") == plan_id_upd:
                            paradas_upd = [
                                {
                                    **p,
                                    "aceptada_por_jefe": bool(
                                        p.get("aceptada_por_jefe") or p.get("reclamo_id") in ids_set
                                    ),
                                }
                                for p in card.get("paradas", [])
                            ]
                            tarjetas_actualizadas[traza_k] = {**card, "paradas": paradas_upd}
                        else:
                            tarjetas_actualizadas[traza_k] = card
                    sesion_final.contexto_resumido_json = {
                        **contexto_actual,
                        "tarjetas_por_traza": tarjetas_actualizadas,
                        "casos_tomados_recientes": ids_tomados_list,
                        "caso_activo_id": datos_int.get("caso_activo_id"),
                        "caso_activo_sac": datos_int.get("caso_activo_sac"),
                    }
                elif tipo_int == "foco_caso_activo":
                    sesion_final.contexto_resumido_json = {
                        **contexto_actual,
                        "caso_activo_id": datos_int.get("reclamo_id"),
                        "caso_activo_sac": datos_int.get("numero_contacto_sac"),
                    }
                elif tipo_int == "limpiar_foco_caso_activo":
                    reclamo_cerrado_id = datos_int.get("reclamo_id")
                    nuevo_ctx = dict(contexto_actual)
                    if nuevo_ctx.get("caso_activo_id") == reclamo_cerrado_id:
                        nuevo_ctx["caso_activo_id"] = None
                        nuevo_ctx["caso_activo_sac"] = None
                    nuevo_ctx["casos_tomados_recientes"] = [
                        rid
                        for rid in (nuevo_ctx.get("casos_tomados_recientes") or [])
                        if rid != reclamo_cerrado_id
                    ]
                    sesion_final.contexto_resumido_json = nuevo_ctx
                elif tipo_int == "propuesta_cierre_ausencia":
                    sesion_final.contexto_resumido_json = {
                        **contexto_actual,
                        "propuesta_cierre_ausencia": datos_int.get("propuesta"),
                    }
                    limpiar_propuesta_ausencia = False
                elif tipo_int == "propuesta_ruta_recomendada":
                    prop_ruta = datos_int.get("propuesta")
                    nuevo_ctx_prop = {
                        **contexto_actual,
                        "propuesta_ruta_recomendada": prop_ruta,
                    }
                    if isinstance(prop_ruta, dict):
                        nuevo_ctx_prop["foco_consulta"] = {
                            "categoria_id": prop_ruta.get("categoria_id"),
                            "categoria_nombre": prop_ruta.get("categoria_nombre"),
                            "barrio_id": prop_ruta.get("barrio_id"),
                            "barrio_nombre": prop_ruta.get("barrio_nombre"),
                            "solo_urgentes": bool(prop_ruta.get("solo_urgentes")),
                        }
                    sesion_final.contexto_resumido_json = nuevo_ctx_prop
                    limpiar_propuesta_ruta = False
                elif tipo_int == "propuesta_revision_pendiente":
                    sesion_final.contexto_resumido_json = {
                        **contexto_actual,
                        "propuesta_revision_pendiente": datos_int.get("propuesta"),
                    }
                    limpiar_propuesta_revision = False
                elif tipo_int == "contexto_casos_hoy":
                    sesion_final.contexto_resumido_json = {
                        **contexto_actual,
                        "casos_hoy_ids": list(datos_int.get("casos_hoy_ids") or []),
                    }
                elif tipo_int == "tarjeta_casos_hoy":
                    nuevo_ctx_hoy = {
                        **contexto_actual,
                        "tarjetas_por_traza": tarjetas,
                        "casos_hoy_ids": list(datos_int.get("casos_hoy_ids") or []),
                    }
                    if isinstance(propuesta_ruta_card, dict):
                        nuevo_ctx_hoy["propuesta_ruta_recomendada"] = propuesta_ruta_card
                        nuevo_ctx_hoy["foco_consulta"] = {
                            "categoria_id": propuesta_ruta_card.get("categoria_id"),
                            "categoria_nombre": propuesta_ruta_card.get("categoria_nombre"),
                            "barrio_id": propuesta_ruta_card.get("barrio_id"),
                            "barrio_nombre": propuesta_ruta_card.get("barrio_nombre"),
                            "solo_urgentes": bool(propuesta_ruta_card.get("solo_urgentes")),
                        }
                        limpiar_propuesta_ruta = False
                    sesion_final.contexto_resumido_json = nuevo_ctx_hoy
                elif tipo_int in TIPOS_TARJETA_UI:
                    nuevo_ctx = {
                        **contexto_actual,
                        "tarjetas_por_traza": tarjetas,
                    }
                    if tiene_flujo_ruta:
                        nuevo_ctx["flujo_ruta"] = flujo_ruta_valor
                    if isinstance(propuesta_ruta_card, dict):
                        nuevo_ctx["propuesta_ruta_recomendada"] = propuesta_ruta_card
                        limpiar_propuesta_ruta = False
                    if isinstance(foco_consulta_nuevo, dict):
                        nuevo_ctx["foco_consulta"] = foco_consulta_nuevo
                    sesion_final.contexto_resumido_json = nuevo_ctx
            if limpiar_propuesta_ausencia:
                ctx_limpio = dict(sesion_final.contexto_resumido_json or {})
                if "propuesta_cierre_ausencia" in ctx_limpio:
                    ctx_limpio.pop("propuesta_cierre_ausencia", None)
                    sesion_final.contexto_resumido_json = ctx_limpio
            if limpiar_propuesta_ruta:
                ctx_limpio = dict(sesion_final.contexto_resumido_json or {})
                if "propuesta_ruta_recomendada" in ctx_limpio:
                    ctx_limpio.pop("propuesta_ruta_recomendada", None)
                    sesion_final.contexto_resumido_json = ctx_limpio
            if limpiar_propuesta_revision:
                ctx_limpio = dict(sesion_final.contexto_resumido_json or {})
                if "propuesta_revision_pendiente" in ctx_limpio:
                    ctx_limpio.pop("propuesta_revision_pendiente", None)
                    sesion_final.contexto_resumido_json = ctx_limpio
            # Limpiar flujo_ruta si el turno actual no devolvio un selector de ruta activo
            mantiene_flujo_ruta = bool(datos_int and "flujo_ruta" in datos_int and datos_int.get("flujo_ruta") is not None)
            if not mantiene_flujo_ruta:
                ctx_flujo = dict(sesion_final.contexto_resumido_json or {})
                if ctx_flujo.get("flujo_ruta") is not None:
                    ctx_flujo["flujo_ruta"] = None
                    sesion_final.contexto_resumido_json = ctx_flujo
            if es_primer_turno_del_dia:
                ctx_saludo = dict(sesion_final.contexto_resumido_json or {})
                ctx_saludo["ultimo_saludo_fecha"] = fecha_hoy_ar
                sesion_final.contexto_resumido_json = ctx_saludo
            await self.uow.confirmar()
            invalidar_prefijo_cache("simulador:")
            estado_cierre_final = sesion_final.estado_cierre_activo

        datos_interactivos_turno = (
            {
                k: v
                for k, v in respuesta_esp.datos_interactivos.items()
                if k not in {"flujo_ruta", "propuesta_ruta_recomendada", "foco_consulta"}
            }
            if respuesta_esp.datos_interactivos
            and respuesta_esp.datos_interactivos.get("tipo") in TIPOS_TARJETA_UI
            else None
        )
        return ResultadoOrquestacionTurno(
            id_traza=id_traza,
            respuesta_texto=respuesta_esp.mensaje_texto,
            agente_responsable=respuesta_esp.nombre_agente,
            estado_cierre_activo=estado_cierre_final,
            trazas_turno=trazas_turno,
            datos_interactivos=datos_interactivos_turno,
            texto_transcrito=texto_transcrito,
        )

    async def _despachar_especialista(
        self,
        intencion: str,
        sesion_wa,
        mensaje: MensajeEntranteWhatsApp,
        numero_contacto_sac: str | None,
        numeros_parada: list[str],
        id_traza: str = "",
        es_primer_turno_del_dia: bool = False,
    ) -> RespuestaEspecialista:
        if intencion == "pedir_ruta":
            return await self.agente_rutas.gestionar_solicitud_ruta(
                sesion_wa=sesion_wa,
                contenido_texto=mensaje.contenido_texto,
                origen_latitud=mensaje.latitud,
                origen_longitud=mensaje.longitud,
            )
        if intencion == "tomar_casos":
            return await self.agente_rutas.tomar_casos(
                sesion_wa=sesion_wa,
                numeros_orden_o_sac=numeros_parada,
                numero_contacto_sac=numero_contacto_sac,
            )
        if intencion == "consultar_caso":
            mensajes_recientes = await self.uow.mensajeria.listar_mensajes_sesion(
                sesion_wa.id, limite=7
            )
            historial_reciente = [
                {
                    "rol": "jefe" if m.direccion == "entrante" else "asistente",
                    "texto": (m.contenido_texto or "")[:320],
                }
                for m in mensajes_recientes
                if m.id_traza != id_traza
            ][-6:]
            return await self.agente_consultor.responder_consulta(
                pregunta_jefe=mensaje.contenido_texto,
                numero_contacto_sac=numero_contacto_sac,
                sesion_wa=sesion_wa,
                historial_reciente=historial_reciente,
            )
        if intencion == "reportar_cierre":
            return await self.agente_cierres.procesar_cierre(
                sesion_wa=sesion_wa,
                contenido_texto=mensaje.contenido_texto,
                numero_contacto_sac=numero_contacto_sac,
                media_bytes=mensaje.media_bytes,
                media_nombre=mensaje.media_nombre,
                media_mime=mensaje.media_mime,
            )
        if intencion == "gestionar_revision":
            return await self._manejar_gestion_revision(
                sesion_wa=sesion_wa,
                contenido_texto=mensaje.contenido_texto,
                id_traza=id_traza,
            )
        return await self._responder_conversacion_max(
            sesion_wa=sesion_wa,
            contenido_texto=mensaje.contenido_texto,
            id_traza=id_traza,
            es_primer_turno_del_dia=es_primer_turno_del_dia,
        )

    @staticmethod
    def _es_respuesta_corta_afirmativa(
        texto_norm: str,
        frases_extra: set[str] | None = None,
        prefijos_extra: tuple[str, ...] = (),
    ) -> bool:
        limpio = " ".join((texto_norm or "").replace(",", " ").split()).strip(" .!¡¿?")
        if not limpio:
            return False
        if AgenteEnrutadorDeMensajes._contiene_palabra_cierre(limpio):
            return False
        if len(limpio.split()) > 6:
            return False
        conjunto = FRASES_SI_PROPUESTA | (frases_extra or set())
        if limpio in conjunto:
            return True
        prefijos = ("si ", "dale ", "claro ") + prefijos_extra
        return any(limpio.startswith(p) for p in prefijos)

    @staticmethod
    def _es_respuesta_corta_negativa(texto_norm: str) -> bool:
        limpio = " ".join((texto_norm or "").replace(",", " ").split()).strip(" .!¡¿?")
        if not limpio:
            return False
        if AgenteEnrutadorDeMensajes._contiene_palabra_cierre(limpio):
            return False
        if len(limpio.split()) > 6:
            return False
        return limpio in FRASES_NO_PROPUESTA or limpio.startswith("no ")

    @staticmethod
    def _detectar_ausencia_en_domicilio(contenido_texto: str) -> bool:
        norm = normalizar_texto_clave(contenido_texto)
        if not norm:
            return False
        # Si ya viene como orden o reporte explicito de cierre, se procesa por el gestor directo
        if AgenteEnrutadorDeMensajes._contiene_palabra_cierre(norm):
            return False
        return any(f in norm for f in FRASES_AUSENCIA_DOMICILIO)

    async def _proponer_cierre_por_ausencia(
        self,
        sesion_wa,
        contenido_texto: str,
    ) -> RespuestaEspecialista:
        sac_explicito = AgenteEnrutadorDeMensajes._extraer_nro_sac(contenido_texto)
        reclamo = await self.agente_cierres.resolver_reclamo_para_propuesta(
            sesion_wa=sesion_wa,
            numero_contacto_sac=sac_explicito,
        )
        if reclamo is not None:
            desc_limpia = contenido_texto.strip()
            desc_limpia = desc_limpia.replace(reclamo.numero_contacto_sac, " ").strip(" :-–.,")
            desc_limpia = desc_limpia.replace(
                reclamo.numero_contacto_sac.replace(".", ""), " "
            ).strip(" :-–.,")
            desc_limpia = " ".join(desc_limpia.split())
            if len(desc_limpia) < 10:
                desc_limpia = "Se visitó el domicilio y no había nadie presente."
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_ORQUESTADOR,
                mensaje_texto=(
                    f"Perfecto, jefe. ¿Quiere que lo marque como descripción del caso "
                    f"`{reclamo.numero_contacto_sac}` y lo pase a Solucionado?"
                ),
                herramientas_usadas=["proponer_cierre_ausencia"],
                datos_interactivos={
                    "tipo": "propuesta_cierre_ausencia",
                    "propuesta": {
                        "reclamo_id": reclamo.id,
                        "numero_contacto_sac": reclamo.numero_contacto_sac,
                        "descripcion_propuesta": desc_limpia,
                    },
                },
            )

        from app.dominio.maquina_estados import CodigoEstadoReclamo

        en_proceso, _ = await self.uow.reclamos.listar_reclamos(
            codigo_estado=CodigoEstadoReclamo.EN_PROCESO, limite=10
        )
        if len(en_proceso) > 1:
            listado = "\n".join(
                f"• `{r.numero_contacto_sac}` — {r.categoria_problema.nombre} ({r.barrio.nombre if r.barrio else 'Sin barrio'})"
                for r in en_proceso
            )
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_ORQUESTADOR,
                mensaje_texto=f"Entendido, jefe. ¿De cuál caso se trata para anotarlo?\n{listado}",
                herramientas_usadas=[],
            )
        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_ORQUESTADOR,
            mensaje_texto="Entendido, jefe. ¿Qué N° de caso visitaron así lo anoto?",
            herramientas_usadas=[],
        )

    async def _manejar_gestion_revision(
        self,
        sesion_wa,
        contenido_texto: str,
        id_traza: str,
    ) -> RespuestaEspecialista:
        """Interpreta libremente (texto o audio) solicitudes de En revision / sin vehiculo / falta info."""
        inicio = time.perf_counter()
        ctx = dict(sesion_wa.contexto_resumido_json or {})
        caso_activo_id = ctx.get("caso_activo_id")
        caso_activo_sac = ctx.get("caso_activo_sac")
        casos_hoy_ids = [int(x) for x in (ctx.get("casos_hoy_ids") or [])]
        casos_tomados_ids = [int(x) for x in (ctx.get("casos_tomados_recientes") or [])]

        info_hoy = await self.agente_rutas.servicio_rutas.obtener_casos_ingresados_hoy()
        if not casos_hoy_ids and info_hoy["casos_hoy"]:
            casos_hoy_ids = [int(c["id"]) for c in info_hoy["casos_hoy"]]

        extraido = await self._extraer_intencion_revision_llm(
            contenido_texto=contenido_texto,
            caso_activo_sac=str(caso_activo_sac) if caso_activo_sac else None,
            total_hoy=len(casos_hoy_ids),
            total_en_revision=int(info_hoy.get("total_en_revision") or 0),
        )
        accion = extraido.get("accion") or "poner_en_revision"
        alcance = extraido.get("alcance") or "todos_hoy"
        numeros_sac = list(extraido.get("numeros_sac") or [])
        motivo_cat = extraido.get("motivo_categoria") or "otro"
        motivo_det = str(extraido.get("motivo_detalle") or contenido_texto).strip()

        objetivos = []
        if accion == "reactivar":
            if numeros_sac:
                for sac in numeros_sac:
                    rec = await self.uow.reclamos.obtener_por_numero_sac(sac)
                    if rec and rec.estado_reclamo.codigo == CodigoEstadoReclamo.EN_REVISION:
                        objetivos.append(rec)
            else:
                en_rev, _ = await self.uow.reclamos.listar_reclamos(
                    codigo_estado=CodigoEstadoReclamo.EN_REVISION,
                    limite=50,
                )
                objetivos = en_rev

            if not objetivos:
                return RespuestaEspecialista(
                    nombre_agente=self.agente_cierres.NOMBRE_AGENTE,
                    mensaje_texto="Jefe, ahora mismo no hay casos en revisión para reactivar.",
                    herramientas_usadas=[],
                    latencia_ms=int((time.perf_counter() - inicio) * 1000),
                )
            sacs_obj = [r.numero_contacto_sac for r in objetivos]
            return RespuestaEspecialista(
                nombre_agente=self.agente_cierres.NOMBRE_AGENTE,
                mensaje_texto=(
                    f"Jefe, reactivo *{len(objetivos)} caso(s)* que estaban *En revisión* a *Pendiente*. ¿Confirma?"
                ),
                herramientas_usadas=["preparar_reactivacion_revision"],
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
                datos_interactivos={
                    "tipo": "propuesta_revision_pendiente",
                    "propuesta": {
                        "accion": "reactivar",
                        "reclamo_ids": [r.id for r in objetivos],
                        "numeros_sac": sacs_obj,
                        "motivo_formal": motivo_det or "Movilidad restablecida; reactivado desde WhatsApp.",
                        "titulo_aviso": "Reactivación operativa",
                    },
                },
            )

        # Accion: poner_en_revision
        if numeros_sac:
            for sac in numeros_sac:
                rec = await self.uow.reclamos.obtener_por_numero_sac(sac)
                if rec and rec.esta_activo:
                    objetivos.append(rec)
        elif alcance == "caso_activo" and caso_activo_id:
            rec = await self.uow.reclamos.obtener_por_id(int(caso_activo_id))
            if rec:
                objetivos = [rec]
        elif alcance == "todos_pendientes":
            pendientes, _ = await self.uow.reclamos.listar_reclamos(
                codigo_estado=CodigoEstadoReclamo.PENDIENTE, limite=50
            )
            en_proc, _ = await self.uow.reclamos.listar_reclamos(
                codigo_estado=CodigoEstadoReclamo.EN_PROCESO, limite=25
            )
            objetivos = [*en_proc, *pendientes]
        elif alcance == "todos_hoy":
            for rid in casos_hoy_ids:
                rec = await self.uow.reclamos.obtener_por_id(rid)
                if rec and rec.estado_reclamo.codigo in {
                    CodigoEstadoReclamo.PENDIENTE,
                    CodigoEstadoReclamo.EN_PROCESO,
                }:
                    objetivos.append(rec)
            if not objetivos and casos_tomados_ids:
                for rid in casos_tomados_ids:
                    rec = await self.uow.reclamos.obtener_por_id(rid)
                    if rec and rec.estado_reclamo.codigo in {
                        CodigoEstadoReclamo.PENDIENTE,
                        CodigoEstadoReclamo.EN_PROCESO,
                    }:
                        objetivos.append(rec)

        if not objetivos:
            if not casos_hoy_ids:
                pendientes_activos, total_pend = await self.uow.reclamos.listar_reclamos(
                    codigo_estado=CodigoEstadoReclamo.PENDIENTE, limite=1
                )
                return RespuestaEspecialista(
                    nombre_agente=self.agente_cierres.NOMBRE_AGENTE,
                    mensaje_texto=(
                        f"Jefe, hoy no ingresaron casos nuevos al sistema (hay {total_pend} pendientes anteriores). "
                        "¿Quiere pasar los pendientes activos o indicarme qué N° SAC mandar a revisión?"
                    ),
                    herramientas_usadas=[],
                    latencia_ms=int((time.perf_counter() - inicio) * 1000),
                )
            return RespuestaEspecialista(
                nombre_agente=self.agente_cierres.NOMBRE_AGENTE,
                mensaje_texto="Jefe, ¿qué casos pongo en revisión: los de hoy o algún N° SAC puntual?",
                herramientas_usadas=[],
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        sacs_obj = [r.numero_contacto_sac for r in objetivos]
        titulo_aviso, desc_formal, meta_ia = await self.agente_cierres.redactar_aviso_revision_sac(
            motivo_crudo=motivo_det,
            motivo_categoria=motivo_cat,
            numeros_sac=sacs_obj,
        )
        etiqueta_casos = (
            f"el caso `{sacs_obj[0]}`"
            if len(sacs_obj) == 1
            else f"*{len(sacs_obj)} caso(s)* ({', '.join(sacs_obj[:4])}{'...' if len(sacs_obj) > 4 else ''})"
        )
        return RespuestaEspecialista(
            nombre_agente=self.agente_cierres.NOMBRE_AGENTE,
            mensaje_texto=(
                f"Jefe, pongo {etiqueta_casos} *En revisión* con este aviso para el SAC: "
                f"«{desc_formal}». ¿Confirma?"
            ),
            herramientas_usadas=["preparar_pase_a_revision"],
            modelo_ia=meta_ia["modelo_ia"],
            tokens_entrada=meta_ia["tokens_entrada"],
            tokens_salida=meta_ia["tokens_salida"],
            costo_usd=meta_ia["costo_usd"],
            latencia_ms=int((time.perf_counter() - inicio) * 1000),
            datos_interactivos={
                "tipo": "propuesta_revision_pendiente",
                "propuesta": {
                    "accion": "poner_en_revision",
                    "reclamo_ids": [r.id for r in objetivos],
                    "numeros_sac": sacs_obj,
                    "motivo_formal": desc_formal,
                    "titulo_aviso": titulo_aviso,
                },
            },
        )

    async def _extraer_intencion_revision_llm(
        self,
        contenido_texto: str,
        caso_activo_sac: str | None,
        total_hoy: int,
        total_en_revision: int,
    ) -> dict[str, Any]:
        """Extrae accion, alcance y motivo de revision de forma semantica (sin palabras rigidas)."""
        instruccion = (
            "Extrae los parametros operativos de un mensaje del jefe (texto o audio transcrito) sobre casos en revision.\n"
            "Responde SOLO JSON con claves exactas:\n"
            "- accion: 'poner_en_revision' o 'reactivar'\n"
            "- alcance: 'especificos' (si nombra N° SAC), 'todos_hoy' (si dice todos / los de hoy / sin movilidad hoy), "
            "'todos_pendientes' (si pide todos los pendientes), 'caso_activo' (si habla de este/ese caso puntual sin numero), "
            "o 'todos_en_revision' (al reactivar)\n"
            "- numeros_sac: lista de strings con N° SAC encontrados (formato XXX.XXX)\n"
            "- motivo_categoria: 'sin_vehiculo' (falta movilidad/camioneta/auto/vehiculo), "
            "'falta_datos_telefono' (no hay telefono/direccion incompleta/no se pudo ubicar), u 'otro'\n"
            "- motivo_detalle: frase corta con el motivo real explicado por el jefe"
        )
        res_ia, degradado, _ = await self.disyuntor.ejecutar_con_respaldo(
            lambda: self.proveedor_ia.generar_json_estructurado(
                instruccion_sistema=instruccion,
                mensaje_usuario=(
                    f"Mensaje del jefe: {contenido_texto}\n"
                    f"Contexto: caso_activo={caso_activo_sac or 'ninguno'}, "
                    f"casos_ingresados_hoy={total_hoy}, en_revision_actuales={total_en_revision}"
                ),
            )
        )
        sacs_regex = [
            f"{m[:3]}.{m[3:]}" if len(m) == 6 and m.isdigit() else m
            for m in re.findall(r"\b(\d{3}\.\d{3}(?:-\d{3})?|\d{6})\b", contenido_texto or "")
        ]
        if not degradado and res_ia is not None and isinstance(res_ia.datos_estructurados, dict):
            d = res_ia.datos_estructurados
            sacs_ia = [str(x).strip() for x in (d.get("numeros_sac") or []) if str(x).strip()]
            return {
                "accion": "reactivar" if d.get("accion") == "reactivar" else "poner_en_revision",
                "alcance": str(d.get("alcance") or ("especificos" if sacs_ia or sacs_regex else "todos_hoy")),
                "numeros_sac": sacs_ia or sacs_regex,
                "motivo_categoria": str(d.get("motivo_categoria") or "otro"),
                "motivo_detalle": str(d.get("motivo_detalle") or contenido_texto).strip(),
            }

        norm = normalizar_texto_clave(contenido_texto)
        es_reactivar = any(w in norm for w in ("reactiva", "volver a pendiente", "ya tenemos vehiculo", "ya hay movilidad"))
        sin_movil = any(w in norm for w in ("vehiculo", "movil", "movilidad", "camioneta", "auto"))
        sin_datos = any(w in norm for w in ("telefono", "dato", "ubicar", "inexistente", "duplicado", "direccion"))
        if es_reactivar:
            return {
                "accion": "reactivar",
                "alcance": "especificos" if sacs_regex else "todos_en_revision",
                "numeros_sac": sacs_regex,
                "motivo_categoria": "otro",
                "motivo_detalle": contenido_texto.strip(),
            }
        alcance = (
            "especificos"
            if sacs_regex
            else (
                "todos_pendientes"
                if "pendientes" in norm and "hoy" not in norm
                else (
                    "todos_hoy"
                    if ("hoy" in norm or "todos" in norm or sin_movil or total_hoy > 0)
                    else ("caso_activo" if caso_activo_sac else "todos_hoy")
                )
            )
        )
        motivo_cat = "sin_vehiculo" if sin_movil else ("falta_datos_telefono" if sin_datos else "otro")
        return {
            "accion": "poner_en_revision",
            "alcance": alcance,
            "numeros_sac": sacs_regex,
            "motivo_categoria": motivo_cat,
            "motivo_detalle": contenido_texto.strip(),
        }

    @staticmethod
    def _pulir_respuesta_max(texto: str) -> str:
        """Elimina saludos repetidos consecutivos y limita 'jefe' a como maximo una vez por oracion."""
        limpio = (texto or "").strip()
        if not limpio:
            return limpio

        # Colapsar dos saludos separados consecutivos al inicio (ej. "¡Buen día, jefe! ¡Muy buenos días, jefe! ...")
        saludo_unit = r"[¡!]?(?:muy\s+)?(?:buen(?:os|as)?\s+d[ií]as?|hola|buenas\s+tardes|buenas\s+noches|buenas)(?:[\s,]+jefe)?[.!¡]?"
        patron_doble_saludo = re.compile(
            rf"^({saludo_unit})\s+(({saludo_unit})\s*)+", re.IGNORECASE
        )
        m_sal = patron_doble_saludo.match(limpio)
        if m_sal:
            primer_saludo = m_sal.group(1).strip()
            bloque_completo = m_sal.group(0)
            if "buen d" in bloque_completo.lower() and "buen d" not in primer_saludo.lower():
                primer_saludo = "¡Buen día, jefe!"
            resto = limpio[m_sal.end() :].lstrip()
            if resto:
                if not primer_saludo.endswith(("!", ".", "?")):
                    primer_saludo += "!" if primer_saludo.startswith("¡") else "."
                limpio = f"{primer_saludo} {resto}"
            else:
                limpio = primer_saludo

        # Limitar 'jefe' a maximo 1 ocurrencia por oracion / linea
        lineas_pulidas: list[str] = []
        for linea in limpio.splitlines():
            partes = re.split(r"(?<=[.!?])\s+", linea)
            oraciones_pulidas: list[str] = []
            for oracion in partes:
                conteo = [0]

                def _reemplazar_jefe(match: re.Match[str]) -> str:
                    conteo[0] += 1
                    if conteo[0] == 1:
                        return match.group(0)
                    return ""

                pulida = re.sub(r",?\s*\bjefe\b,?", _reemplazar_jefe, oracion, flags=re.IGNORECASE)
                pulida = re.sub(r"\s+([,.!?])", r"\1", pulida)
                pulida = re.sub(r",\s*([.!?])", r"\1", pulida)
                pulida = re.sub(r"\s{2,}", " ", pulida).strip()
                if pulida:
                    oraciones_pulidas.append(pulida)
            lineas_pulidas.append(" ".join(oraciones_pulidas))
        return "\n".join(lineas_pulidas).strip()

    async def _responder_conversacion_max(
        self,
        sesion_wa,
        contenido_texto: str,
        id_traza: str,
        es_primer_turno_del_dia: bool,
    ) -> RespuestaEspecialista:
        inicio = time.perf_counter()
        norm_msg = normalizar_texto_clave(contenido_texto)
        es_parte_jornada = any(f in norm_msg for f in FRASES_PARTE_JORNADA)

        palabras_msg = norm_msg.split()
        claves_operativas = (
            "caso",
            "ruta",
            "barrio",
            "urgenc",
            "hoy",
            "categori",
            "pendient",
            "cerrar",
            "cuanto",
            "lista",
            "sac",
            "visita",
            "perro",
            "gato",
            "animal",
            "reclamo",
            "ubicacion",
            "mapa",
            "direccion",
            "telefono",
            "protocolo",
            "siguiente",
            "parada",
            "ayuda",
            "nombre",
            "llamas",
            "quien",
            "cierre",
            "semana",
            "mes",
        )
        saludos_puros = (
            "hola",
            "buen dia",
            "buenos dias",
            "buenas tardes",
            "buenas noches",
            "buenas",
            "como estas",
            "todo bien",
            "gracias",
            "muchas gracias",
            "chau",
            "adios",
            "hasta manana",
            "nos vemos",
        )
        if (
            not es_parte_jornada
            and len(palabras_msg) <= 6
            and not any(ch.isdigit() for ch in norm_msg)
            and not any(k in norm_msg for k in claves_operativas)
            and any(s in norm_msg for s in saludos_puros)
        ):
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_ORQUESTADOR,
                mensaje_texto=self._respaldo_conversacion_corto(
                    contenido_texto=contenido_texto,
                    es_primer_turno_del_dia=es_primer_turno_del_dia,
                ),
                herramientas_usadas=["conversacion_rapida_saludo"],
                modelo_ia="deterministico_rapido",
                tokens_entrada=0,
                tokens_salida=0,
                costo_usd=0.0,
                latencia_ms=max(1, int((time.perf_counter() - inicio) * 1000)),
                estado_traza="exito",
                datos_interactivos=None,
            )

        panorama = await self.agente_rutas.servicio_rutas.obtener_panorama_operativo_max()

        frases_hoy = (
            "llegaron hoy",
            "entraron hoy",
            "ingresaron hoy",
            "casos de hoy",
            "casos hoy",
            "que llego hoy",
            "que entro hoy",
            "que ingreso hoy",
            "subieron hoy",
            "cargaron hoy",
            "casos llegaron",
            "casos entraron",
            "casos ingresaron",
        )
        if not es_parte_jornada and any(f in norm_msg for f in frases_hoy):
            return self._construir_respuesta_casos_hoy(panorama=panorama, inicio=inicio)

        parte_jornada = (
            await self.agente_rutas.servicio_rutas.obtener_parte_jornada_hoy()
            if es_parte_jornada
            else None
        )
        propuesta_ruta = (
            None
            if es_parte_jornada
            else self._inferir_propuesta_ruta_desde_pregunta(
                contenido_texto=contenido_texto,
                panorama=panorama,
            )
        )

        mensajes_recientes = await self.uow.mensajeria.listar_mensajes_sesion(
            sesion_wa.id, limite=7
        )
        lineas_hist = [
            f"- {'Jefe' if m.direccion == 'entrante' else 'Max'}: {(m.contenido_texto or '')[:240]}"
            for m in mensajes_recientes
            if m.id_traza != id_traza and m.contenido_texto
        ][-6:]
        bloque_hist = (
            "Historial reciente:\n" + "\n".join(lineas_hist) + "\n\n"
            if lineas_hist
            else ""
        )
        nota_dia = (
            "Es el primer mensaje de hoy: incluí un saludo cordial de buen día.\n"
            if es_primer_turno_del_dia
            else ""
        )
        bloque_parte = ""
        if parte_jornada is not None:
            bloque_parte = (
                "PARTE DE JORNADA ACTUAL:\n"
                f"Cerrados hoy: {parte_jornada['cerrados_hoy']} | "
                f"En proceso: {parte_jornada['en_proceso_actuales']} | "
                f"Listos para cargar al SAC en Recepcion: {parte_jornada['pendientes_envio_sac']} | "
                f"Urgentes pendientes: {parte_jornada['urgentes_restantes']}\n\n"
            )
        contexto_operativo = (
            "PANORAMA OPERATIVO EN VIVO (datos reales actuales):\n"
            f"{panorama['texto_contexto_ia']}\n\n"
            f"{bloque_parte}"
        )
        respuesta_ia, degradado, error_msg = await self.disyuntor.ejecutar_con_respaldo(
            lambda: self.proveedor_ia.generar_texto(
                instruccion_sistema=INSTRUCCION_CONVERSACION_MAX,
                mensaje_usuario=(
                    f"{contexto_operativo}"
                    f"{bloque_hist}{nota_dia}Mensaje actual del jefe: {contenido_texto}"
                ),
                temperatura=0.25,
            )
        )
        reclamos_hoy = panorama.get("casos_hoy") or []
        casos_hoy_ids = [int(c["id"]) for c in reclamos_hoy]
        datos_int_propuesta = (
            {"tipo": "propuesta_ruta_recomendada", "propuesta": propuesta_ruta}
            if propuesta_ruta is not None
            else (
                {"tipo": "contexto_casos_hoy", "casos_hoy_ids": casos_hoy_ids}
                if casos_hoy_ids
                else None
            )
        )
        if not degradado and respuesta_ia is not None and respuesta_ia.contenido_texto:
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_ORQUESTADOR,
                mensaje_texto=respuesta_ia.contenido_texto.strip(),
                herramientas_usadas=(
                    ["conversacion_libre_max", "parte_jornada_hoy"]
                    if parte_jornada is not None
                    else ["conversacion_libre_max", "panorama_operativo_bd"]
                ),
                modelo_ia=respuesta_ia.modelo_utilizado,
                tokens_entrada=respuesta_ia.tokens_entrada,
                tokens_salida=respuesta_ia.tokens_salida,
                costo_usd=calcular_costo_estimado_usd(
                    respuesta_ia.tokens_entrada, respuesta_ia.tokens_salida
                ),
                latencia_ms=respuesta_ia.latencia_ms,
                estado_traza="exito",
                datos_interactivos=datos_int_propuesta,
            )

        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_ORQUESTADOR,
            mensaje_texto=self._respaldo_conversacion_corto(
                contenido_texto=contenido_texto,
                es_primer_turno_del_dia=es_primer_turno_del_dia,
                panorama=panorama,
                propuesta_ruta=propuesta_ruta,
                parte_jornada=parte_jornada,
            ),
            herramientas_usadas=(
                ["conversacion_libre_max", "parte_jornada_hoy"]
                if parte_jornada is not None
                else ["conversacion_libre_max", "panorama_operativo_bd"]
            ),
            modelo_ia="respaldo_conversacional_0_tokens",
            latencia_ms=int((time.perf_counter() - inicio) * 1000),
            estado_traza="degradado" if degradado else "exito",
            mensaje_error=error_msg,
            datos_interactivos=datos_int_propuesta,
        )

    @staticmethod
    def _inferir_propuesta_ruta_desde_pregunta(
        contenido_texto: str,
        panorama: dict[str, Any],
    ) -> dict[str, Any] | None:
        norm = normalizar_texto_clave(contenido_texto)
        if not norm:
            return None
        if any(
            p in norm
            for p in (
                "llegaron hoy",
                "entraron hoy",
                "casos de hoy",
                "ya salimos",
                "en camino",
                "estoy saliendo",
                "ya llegamos",
                "como te llamas",
                "quien sos",
                "tu nombre",
                "gracias",
                "hasta manana",
                "nos vemos",
                "chau",
                "adios",
                "listo por hoy",
                "terminamos por hoy",
                "cerramos el dia",
                "cerramos la jornada",
                "resumen del dia",
                "parte del dia",
                "como nos fue hoy",
                "fin de jornada",
            )
        ):
            return None

        senales_consulta = (
            "urgenc",
            "urgent",
            "categori",
            "concentr",
            "afectad",
            "demand",
            "conviene",
            "recomiend",
            "optimiz",
            "abarcar",
            "tiene mas",
            "hay mas",
            "mas casos",
            "cuantos casos",
            "panorama",
            "resumen",
        )
        if not any(s in norm for s in senales_consulta) and not (
            ("barrio" in norm or "categori" in norm)
            and ("cual" in norm or "que " in norm or "donde" in norm)
        ):
            return None

        if int(panorama.get("total_pendientes") or 0) == 0:
            return None

        pide_urgentes = "urgenc" in norm or "urgent" in norm
        cats_top = panorama.get("categorias_top") or []
        barrios_top = panorama.get("barrios_top") or []
        urg_cats = panorama.get("urgencias_por_categoria") or []
        urg_barrios = panorama.get("urgencias_por_barrio") or []

        cat_mencionada = None
        for c in cats_top:
            c_norm = normalizar_texto_clave(str(c["categoria_nombre"]))
            tokens_cat = [t for t in c_norm.split() if len(t) >= 5]
            if c_norm in norm or any(t in norm for t in tokens_cat):
                cat_mencionada = c
                break

        barrio_mencionado = None
        for b in barrios_top:
            b_norm = normalizar_texto_clave(str(b["barrio_nombre"]))
            if len(b_norm) >= 4 and b_norm in norm:
                barrio_mencionado = b
                break

        if cat_mencionada is not None:
            if pide_urgentes and cat_mencionada.get("barrio_top_urg_id"):
                return {
                    "tipo_consulta": "categoria_especifica",
                    "categoria_id": cat_mencionada["categoria_id"],
                    "categoria_nombre": cat_mencionada["categoria_nombre"],
                    "barrio_id": cat_mencionada["barrio_top_urg_id"],
                    "barrio_nombre": cat_mencionada["barrio_top_urg_nombre"],
                    "solo_urgentes": True,
                    "etiqueta_filtro": f"Urgencias · {cat_mencionada['categoria_nombre']} en {cat_mencionada['barrio_top_urg_nombre']}",
                }
            return {
                "tipo_consulta": "categoria_especifica",
                "categoria_id": cat_mencionada["categoria_id"],
                "categoria_nombre": cat_mencionada["categoria_nombre"],
                "barrio_id": cat_mencionada.get("barrio_top_id"),
                "barrio_nombre": cat_mencionada.get("barrio_top_nombre"),
                "solo_urgentes": False,
                "etiqueta_filtro": f"{cat_mencionada['categoria_nombre']} · {cat_mencionada.get('barrio_top_nombre')}",
            }

        if barrio_mencionado is not None:
            return {
                "tipo_consulta": "barrio_especifico",
                "barrio_id": barrio_mencionado["barrio_id"],
                "barrio_nombre": barrio_mencionado["barrio_nombre"],
                "categoria_id": None,
                "solo_urgentes": pide_urgentes,
                "etiqueta_filtro": (
                    f"Urgencias · {barrio_mencionado['barrio_nombre']}"
                    if pide_urgentes
                    else f"Barrio: {barrio_mencionado['barrio_nombre']}"
                ),
            }

        if pide_urgentes:
            if "barrio" in norm and "categori" not in norm and urg_barrios:
                top_bu = urg_barrios[0]
                return {
                    "tipo_consulta": "urgencias_barrio",
                    "barrio_id": top_bu["barrio_id"],
                    "barrio_nombre": top_bu["barrio_nombre"],
                    "categoria_id": None,
                    "solo_urgentes": True,
                    "etiqueta_filtro": f"Urgencias · {top_bu['barrio_nombre']}",
                }
            if urg_cats:
                top_cu = urg_cats[0]
                return {
                    "tipo_consulta": "urgencias_categoria",
                    "categoria_id": top_cu["categoria_id"],
                    "categoria_nombre": top_cu["categoria_nombre"],
                    "barrio_id": top_cu.get("barrio_top_urg_id"),
                    "barrio_nombre": top_cu.get("barrio_top_urg_nombre"),
                    "solo_urgentes": True,
                    "etiqueta_filtro": f"Urgencias · {top_cu['categoria_nombre']} en {top_cu.get('barrio_top_urg_nombre')}",
                }

        if "categori" in norm and cats_top:
            top_c = cats_top[0]
            return {
                "tipo_consulta": "categoria_especifica",
                "categoria_id": top_c["categoria_id"],
                "categoria_nombre": top_c["categoria_nombre"],
                "barrio_id": top_c.get("barrio_top_id"),
                "barrio_nombre": top_c.get("barrio_top_nombre"),
                "solo_urgentes": False,
                "etiqueta_filtro": f"{top_c['categoria_nombre']} · {top_c.get('barrio_top_nombre')}",
            }

        if barrios_top:
            top_b = barrios_top[0]
            return {
                "tipo_consulta": "optimizar_barrio",
                "barrio_id": top_b["barrio_id"],
                "barrio_nombre": top_b["barrio_nombre"],
                "categoria_id": None,
                "solo_urgentes": False,
                "etiqueta_filtro": f"Barrio: {top_b['barrio_nombre']}",
            }
        return None

    def _construir_respuesta_casos_hoy(
        self,
        panorama: dict[str, Any],
        inicio: float,
    ) -> RespuestaEspecialista:
        """Agrupa los casos ingresados hoy por barrio, muestra urgencias y recomienda ruta."""
        casos_hoy = panorama.get("casos_hoy") or []
        total_hoy = int(panorama.get("total_hoy") or 0)
        total_pend = int(panorama.get("total_pendientes") or 0)
        total_urg = int(panorama.get("total_urgentes") or 0)

        if total_hoy == 0:
            if total_pend == 0:
                return RespuestaEspecialista(
                    nombre_agente=self.NOMBRE_ORQUESTADOR,
                    mensaje_texto=(
                        "Jefe, todavía no ingresaron casos hoy y no hay pendientes cargados. "
                        "Apenas Recepción cargue los primeros reclamos, me avisa y le armo la ruta."
                    ),
                    herramientas_usadas=["consultar_casos_hoy"],
                    modelo_ia="deterministico_rapido",
                    latencia_ms=max(1, int((time.perf_counter() - inicio) * 1000)),
                )
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_ORQUESTADOR,
                mensaje_texto=(
                    f"Jefe, todavía no ingresaron casos nuevos hoy, pero hay *{total_pend} pendientes* "
                    f"de días anteriores ({total_urg} urgentes). ¿Le armo la ruta con esos pendientes?"
                ),
                herramientas_usadas=["consultar_casos_hoy"],
                modelo_ia="deterministico_rapido",
                latencia_ms=max(1, int((time.perf_counter() - inicio) * 1000)),
                datos_interactivos={
                    "tipo": "tarjeta_casos_hoy",
                    "total_hoy": 0,
                    "total_pendientes": total_pend,
                    "casos_hoy_ids": [],
                },
            )

        agrupado: dict[str, dict[str, Any]] = {}
        urg_hoy = 0
        for c in casos_hoy:
            if c.get("urgente"):
                urg_hoy += 1
            b_nom = str(c.get("barrio_nombre") or "Sin barrio")
            g = agrupado.get(b_nom)
            if g is None:
                g = {
                    "barrio_id": c.get("barrio_id"),
                    "barrio_nombre": b_nom,
                    "total": 0,
                    "urgentes": 0,
                    "sacs": [],
                }
                agrupado[b_nom] = g
            g["total"] += 1
            if c.get("urgente"):
                g["urgentes"] += 1
            sac = str(c.get("numero_contacto_sac") or "").strip()
            if sac:
                g["sacs"].append(sac)

        grupos = sorted(
            agrupado.values(),
            key=lambda x: (-x["urgentes"], -x["total"], x["barrio_nombre"]),
        )
        top_hoy = next((g for g in grupos if g.get("barrio_id") is not None), grupos[0])

        lineas = [
            f"Jefe, hoy ingresaron *{total_hoy} caso(s)* ({urg_hoy} urgente(s)):"
        ]
        for g in grupos[:4]:
            sacs_txt = ", ".join(g["sacs"][:4])
            if len(g["sacs"]) > 4:
                sacs_txt += f" (+{len(g['sacs']) - 4})"
            urg_txt = f" · {g['urgentes']} urg." if g["urgentes"] > 0 else ""
            lineas.append(f"• *{g['barrio_nombre']}*: {g['total']} caso(s){urg_txt} ({sacs_txt})")

        if len(grupos) > 4:
            lineas.append(f"• _Y {len(grupos) - 4} barrio(s) más._")

        b_rec = top_hoy["barrio_nombre"]
        if total_hoy <= 8 and len(grupos) > 1:
            lineas.append(
                f"\nLe recomiendo arrancar por *{b_rec}* o armar la *Ruta de hoy* con los {total_hoy} casos juntos."
            )
        else:
            lineas.append(
                f"\nLe recomiendo arrancar por *{b_rec}* ({top_hoy['total']} caso(s), {top_hoy['urgentes']} urg.)."
            )

        propuesta_hoy = (
            {
                "tipo_consulta": "casos_hoy_barrio",
                "barrio_id": top_hoy["barrio_id"],
                "barrio_nombre": b_rec,
                "categoria_id": None,
                "solo_urgentes": False,
                "etiqueta_filtro": f"Barrio: {b_rec}",
            }
            if top_hoy.get("barrio_id") is not None
            else None
        )

        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_ORQUESTADOR,
            mensaje_texto="\n".join(lineas),
            herramientas_usadas=["consultar_casos_hoy", "panorama_operativo_bd"],
            modelo_ia="deterministico_rapido",
            latencia_ms=max(1, int((time.perf_counter() - inicio) * 1000)),
            datos_interactivos={
                "tipo": "tarjeta_casos_hoy",
                "total_hoy": total_hoy,
                "urgentes_hoy": urg_hoy,
                "total_pendientes": total_pend,
                "casos_hoy_ids": [int(c["id"]) for c in casos_hoy],
                "barrio_recomendado": b_rec if top_hoy.get("barrio_id") is not None else None,
                "propuesta_ruta_recomendada": propuesta_hoy,
            },
        )

    @staticmethod
    def _respaldo_conversacion_corto(
        contenido_texto: str,
        es_primer_turno_del_dia: bool,
        panorama: dict[str, Any] | None = None,
        propuesta_ruta: dict[str, Any] | None = None,
        parte_jornada: dict[str, int] | None = None,
    ) -> str:
        norm = normalizar_texto_clave(contenido_texto)
        if parte_jornada is not None:
            cerrados = int(parte_jornada.get("cerrados_hoy") or 0)
            en_proc = int(parte_jornada.get("en_proceso_actuales") or 0)
            pend_sac = int(parte_jornada.get("pendientes_envio_sac") or 0)
            urg_rest = int(parte_jornada.get("urgentes_restantes") or 0)
            nota_urg = f" Quedan *{urg_rest}* urgentes pendientes." if urg_rest > 0 else ""
            return (
                f"Parte del día, jefe: hoy cerraron *{cerrados} caso(s)*, quedan *{en_proc} en proceso* "
                f"y hay *{pend_sac}* listo(s) para cargar al SAC.{nota_urg} Que descanse, jefe."
            )
        if any(p in norm for p in ("como te llamas", "quien sos", "tu nombre")):
            return "Me llamo *Max*, jefe. Estoy para ayudarlo con rutas, casos y cierres."
        if "gracias" in norm:
            return "De nada, jefe, cuando necesite me avisa."
        if any(p in norm for p in ("hasta manana", "nos vemos", "chau", "adios", "listo por hoy")):
            return "Hasta mañana, jefe. Que descanse, quedo atento por acá."
        if any(p in norm for p in ("ya salimos", "en camino", "estoy saliendo", "ya llegamos", "lluvia", "llueve", "suspendemos")):
            return "Entendido, jefe. Quedo atento por acá para lo que necesite."

        if panorama is not None and propuesta_ruta is not None:
            tipo = propuesta_ruta.get("tipo_consulta")
            if tipo == "urgencias_categoria":
                urg_cats = panorama.get("urgencias_por_categoria") or []
                if urg_cats:
                    tc = urg_cats[0]
                    return (
                        f"Jefe, la categoría con más urgencias es *{tc['categoria_nombre']}* ({tc['urgentes']} casos), "
                        f"concentrada en *{tc.get('barrio_top_urg_nombre')}* ({tc.get('barrio_top_urg_casos')} urgencias). "
                        "Le recomiendo arrancar por ahí para resolverlas juntas. ¿Le armo esa ruta?"
                    )
            if tipo == "urgencias_barrio":
                urg_bars = panorama.get("urgencias_por_barrio") or []
                if urg_bars:
                    tb = urg_bars[0]
                    return (
                        f"Jefe, el barrio con más urgencias es *{tb['barrio_nombre']}* ({tb['urgentes']} urgencias, "
                        f"mayor foco en {tb.get('categoria_top_urg_nombre')}). ¿Le armo esa ruta?"
                    )
            if tipo == "categoria_especifica":
                cat_nom = propuesta_ruta.get("categoria_nombre")
                cat_obj = next(
                    (c for c in (panorama.get("categorias_top") or []) if c["categoria_nombre"] == cat_nom),
                    None,
                )
                if cat_obj:
                    b_nom = propuesta_ruta.get("barrio_nombre") or cat_obj.get("barrio_top_nombre")
                    cant = (
                        cat_obj.get("barrio_top_urg_casos")
                        if propuesta_ruta.get("solo_urgentes")
                        else cat_obj.get("barrio_top_casos")
                    )
                    return (
                        f"Jefe, en *{cat_nom}* hay *{cat_obj['total_casos']} casos* ({cat_obj['urgentes']} urgentes), "
                        f"y su mayor concentración está en *{b_nom}* ({cant} casos). ¿Le armo esa ruta?"
                    )
            if tipo in {"barrio_especifico", "optimizar_barrio"}:
                b_nom = propuesta_ruta.get("barrio_nombre")
                b_obj = next(
                    (b for b in (panorama.get("barrios_top") or []) if b["barrio_nombre"] == b_nom),
                    None,
                )
                if b_obj:
                    return (
                        f"Jefe, para optimizar el día le recomiendo *{b_obj['barrio_nombre']}*: "
                        f"concentra *{b_obj['total_casos']} pendientes* ({b_obj['urgentes']} urgentes) "
                        f"a {b_obj['distancia_km']} km de la base. ¿Le armo esa ruta?"
                    )

        if panorama is not None and any(
            p in norm for p in ("llegaron hoy", "entraron hoy", "casos de hoy", "casos llegaron", "casos entraron")
        ):
            total_hoy = int(panorama.get("total_hoy") or 0)
            casos_h = panorama.get("casos_hoy") or []
            if total_hoy == 0:
                return f"Jefe, hoy no ingresaron casos nuevos (hay *{int(panorama.get('total_pendientes') or 0)}* pendientes activos)."
            sacs = ", ".join(c["numero_contacto_sac"] for c in casos_h[:6])
            return f"Jefe, hoy ingresaron *{total_hoy} caso(s)*: {sacs}."
        if panorama is not None and any(p in norm for p in ("urgenc", "urgent", "categori", "barrio")):
            total_p = int(panorama.get("total_pendientes") or 0)
            total_u = int(panorama.get("total_urgentes") or 0)
            if total_p == 0:
                return "Jefe, ahora no tenemos casos pendientes cargados."
            return (
                f"Jefe, hoy hay *{total_p} pendientes* ({total_u} urgentes). "
                "Dígame si prefiere priorizar urgencias o arrancar por el barrio más cargado."
            )

        if any(p in norm for p in ("ayuda", "que podes hacer", "que haces")):
            return "Jefe, pídamelo directo por texto o audio: armar la ruta, consultar un caso o registrar un cierre."
        if any(p in norm for p in ("buenas tardes",)):
            return "Buenas tardes, jefe, espero se encuentre bien. ¿En qué le ayudo?"
        if any(p in norm for p in ("buenas noches",)):
            return "Buenas noches, jefe, espero se encuentre bien. ¿En qué le ayudo?"
        if any(p in norm for p in ("buen dia", "hola", "buenas", "como estas", "todo bien")):
            if es_primer_turno_del_dia or "buen dia" in norm:
                return "¡Buen día, jefe! ¿En qué arrancamos hoy?"
            return "Hola, jefe, ¿en qué le ayudo?"
        if es_primer_turno_del_dia:
            return "¡Buen día, jefe! No llegué a entender bien qué necesita con ese mensaje. ¿Me aclara si quiere ver una ruta, consultar un caso o cerrar una visita?"
        return "Jefe, no llegué a entender bien qué necesita con ese mensaje. ¿Me confirma si quiere ver una ruta, consultar un caso o cerrar una visita?"

    async def _guardar_traza(
        self,
        id_traza: str,
        sesion_whatsapp_id: int,
        nombre_agente: str,
        modelo_ia: str,
        tokens_entrada: int,
        tokens_salida: int,
        costo_usd: float,
        latencia_ms: int,
        herramientas: list[str],
        estado: str,
        mensaje_error: str | None = None,
    ) -> dict[str, Any]:
        async with self.uow:
            traza = await self.uow.mensajeria.registrar_traza(
                id_traza=id_traza,
                sesion_whatsapp_id=sesion_whatsapp_id,
                nombre_agente=nombre_agente,
                modelo_ia=modelo_ia,
                tokens_entrada=tokens_entrada,
                tokens_salida=tokens_salida,
                costo_estimado_usd=costo_usd,
                latencia_ms=latencia_ms,
                herramientas_usadas=herramientas,
                estado=estado,
                mensaje_error=mensaje_error,
            )
            await self.uow.confirmar()
            return {
                "id": traza.id,
                "id_traza": traza.id_traza,
                "nombre_agente": traza.nombre_agente,
                "modelo_ia": traza.modelo_ia,
                "tokens_entrada": traza.tokens_entrada,
                "tokens_salida": traza.tokens_salida,
                "costo_estimado_usd": float(traza.costo_estimado_usd),
                "latencia_ms": traza.latencia_ms,
                "herramientas_usadas": list(traza.herramientas_usadas),
                "estado": traza.estado,
            }
