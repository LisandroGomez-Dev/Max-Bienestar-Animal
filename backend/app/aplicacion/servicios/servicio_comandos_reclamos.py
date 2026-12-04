from datetime import datetime, timezone
from typing import Any

from app.dominio.maquina_estados import (
    CodigoEstadoReclamo,
    EstadoCierreWhatsApp,
    MaquinaDeEstadosCierreWhatsApp,
    MaquinaDeEstadosReclamo,
)
from app.dominio.modelos.catalogos import LoteImportacionSAC
from app.dominio.modelos.operacion_campo import EvidenciaVisita, VisitaCampo
from app.dominio.modelos.reclamo import Reclamo
from app.dominio.puertos.puerto_almacenamiento import PuertoAlmacenamientoEvidencias
from app.dominio.puertos.puerto_importacion import (
    EstrategiaImportacionReclamos,
    ReclamoNormalizadoSAC,
)
from app.infraestructura.estrategias.estrategia_importacion_excel_sac import (
    EstrategiaImportacionExcelSAC,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.infraestructura.traductor_sac import (
    extraer_coordenadas_texto,
    extraer_telefono_texto,
)
from app.nucleo.cache_memoria import invalidar_prefijo_cache
from app.nucleo.excepciones import (
    ErrorConflictoDatos,
    ErrorRecursoNoEncontrado,
)


class ServicioComandosReclamos:
    """Comandos de escritura transaccional sobre Reclamos, Importacion SAC y Visitas."""

    def __init__(
        self,
        uow: UnidadDeTrabajoSQLAlchemy,
        estrategia_importacion: EstrategiaImportacionReclamos | None = None,
        almacenamiento: PuertoAlmacenamientoEvidencias | None = None,
    ) -> None:
        self.uow = uow
        self.estrategia_importacion = estrategia_importacion or EstrategiaImportacionExcelSAC()
        self.almacenamiento = almacenamiento

    async def crear_reclamo_manual(
        self,
        numero_contacto_sac: str,
        categoria_nombre: str,
        descripcion_ciudadano: str,
        barrio_nombre: str,
        calle: str,
        altura: str = "S/N",
        datos_adicionales_ubicacion: str = "",
        latitud: float | None = None,
        longitud: float | None = None,
        requiere_respuesta_inmediata: bool = False,
        cantidad_reiterados: int = 0,
        fecha_hora_contacto: datetime | None = None,
        tipo_contacto: str = "Reclamo",
        codigo_gestor_asignado: str = "320",
    ) -> Reclamo:
        existente = await self.uow.reclamos.obtener_por_numero_sac(numero_contacto_sac)
        if existente is not None:
            raise ErrorConflictoDatos(
                f"Ya existe un reclamo registrado con Nro. Cto. '{numero_contacto_sac}'."
            )

        lat_final, lng_final = latitud, longitud
        precision = "exacta_sac" if (lat_final is not None and lng_final is not None) else "sin_ubicacion"
        if lat_final is None or lng_final is None:
            lat_ex, lng_ex = extraer_coordenadas_texto(datos_adicionales_ubicacion)
            if lat_ex is not None and lng_ex is not None:
                lat_final, lng_final = lat_ex, lng_ex
                precision = "exacta_sac"

        telefono = extraer_telefono_texto(datos_adicionales_ubicacion) or extraer_telefono_texto(
            descripcion_ciudadano
        )

        async with self.uow:
            categoria = await self.uow.reclamos.obtener_o_crear_categoria(categoria_nombre)
            barrio = await self.uow.reclamos.obtener_o_crear_barrio(barrio_nombre)
            estado_pendiente = await self.uow.reclamos.obtener_estado_por_codigo(
                CodigoEstadoReclamo.PENDIENTE
            )
            if estado_pendiente is None:
                raise ErrorRecursoNoEncontrado("Estado 'pendiente' no inicializado.")

            if (lat_final is None or lng_final is None) and barrio is not None:
                if barrio.latitud_centroide is not None and barrio.longitud_centroide is not None:
                    lat_final = barrio.latitud_centroide
                    lng_final = barrio.longitud_centroide
                    precision = "centroide_barrio"

            reclamo = Reclamo(
                numero_contacto_sac=numero_contacto_sac.strip(),
                tipo_contacto=tipo_contacto.strip() or "Reclamo",
                codigo_gestor_asignado=codigo_gestor_asignado.strip() or "320",
                fecha_hora_contacto=fecha_hora_contacto or datetime.now(timezone.utc),
                categoria_problema_id=categoria.id,
                descripcion_ciudadano=descripcion_ciudadano.strip(),
                barrio_id=barrio.id if barrio else None,
                calle=calle.strip(),
                altura=altura.strip() or "S/N",
                datos_adicionales_ubicacion=datos_adicionales_ubicacion.strip(),
                telefono_extraido=telefono,
                latitud=lat_final,
                longitud=lng_final,
                precision_ubicacion=precision,
                requiere_respuesta_inmediata=requiere_respuesta_inmediata,
                cantidad_reiterados=max(0, cantidad_reiterados),
                estado_reclamo_id=estado_pendiente.id,
            )
            await self.uow.reclamos.crear_reclamo(reclamo)
            await self.uow.reclamos.registrar_historial_estado(
                reclamo_id=reclamo.id,
                estado_anterior_id=None,
                estado_nuevo_id=estado_pendiente.id,
                origen_cambio="panel_web",
                observacion="Alta manual en sistema por recepcion.",
                cambiado_en=reclamo.fecha_hora_contacto,
            )
            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            await self.uow.sesion.refresh(reclamo)
            return reclamo

    async def importar_archivo_sac(
        self,
        contenido_bytes: bytes,
        nombre_archivo: str,
    ) -> LoteImportacionSAC:
        registros, errores = self.estrategia_importacion.parsear_archivo(
            contenido_bytes, nombre_archivo
        )

        insertados = 0
        actualizados = 0

        async with self.uow:
            estado_pendiente = await self.uow.reclamos.obtener_estado_por_codigo(
                CodigoEstadoReclamo.PENDIENTE
            )
            if estado_pendiente is None:
                raise ErrorRecursoNoEncontrado("Estado 'pendiente' no inicializado.")

            lote = LoteImportacionSAC(
                nombre_archivo=nombre_archivo,
                total_filas=len(registros) + len(errores),
                cantidad_insertados=0,
                cantidad_actualizados=0,
                cantidad_errores=len(errores),
                detalle_errores_json=errores,
            )
            await self.uow.reclamos.registrar_lote_importacion(lote)

            for item in registros:
                era_nuevo = await self._upsert_reclamo_sac(
                    item=item,
                    lote_id=lote.id,
                    estado_pendiente_id=estado_pendiente.id,
                )
                if era_nuevo:
                    insertados += 1
                else:
                    actualizados += 1

            lote.cantidad_insertados = insertados
            lote.cantidad_actualizados = actualizados
            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            await self.uow.sesion.refresh(lote)
            return lote

    async def _upsert_reclamo_sac(
        self,
        item: ReclamoNormalizadoSAC,
        lote_id: int,
        estado_pendiente_id: int,
    ) -> bool:
        existente = await self.uow.reclamos.obtener_por_numero_sac(item.numero_contacto_sac)
        barrio = await self.uow.reclamos.obtener_o_crear_barrio(item.barrio_nombre)

        lat_final, lng_final = item.latitud, item.longitud
        precision = item.precision_ubicacion
        if (lat_final is None or lng_final is None) and barrio is not None:
            if barrio.latitud_centroide is not None and barrio.longitud_centroide is not None:
                lat_final = barrio.latitud_centroide
                lng_final = barrio.longitud_centroide
                precision = "centroide_barrio"

        if existente is not None:
            # Upsert seguro: actualiza reiterados y datos complementarios, NUNCA pisa estado operativo ni visitas
            if item.cantidad_reiterados > existente.cantidad_reiterados:
                existente.cantidad_reiterados = item.cantidad_reiterados
            if item.fecha_ultimo_reiterado is not None:
                existente.fecha_ultimo_reiterado = item.fecha_ultimo_reiterado
            if item.fecha_hora_visualizado_sac is not None:
                existente.fecha_hora_visualizado_sac = item.fecha_hora_visualizado_sac
            if item.requiere_respuesta_inmediata:
                existente.requiere_respuesta_inmediata = True
            if existente.latitud is None and lat_final is not None:
                existente.latitud = lat_final
                existente.longitud = lng_final
                existente.precision_ubicacion = precision
            if not existente.telefono_extraido and item.telefono_extraido:
                existente.telefono_extraido = item.telefono_extraido
            return False

        categoria = await self.uow.reclamos.obtener_o_crear_categoria(item.categoria_nombre)
        nuevo = Reclamo(
            numero_contacto_sac=item.numero_contacto_sac,
            tipo_contacto=item.tipo_contacto,
            codigo_gestor_asignado=item.codigo_gestor_asignado,
            lote_importacion_sac_id=lote_id,
            fecha_hora_contacto=item.fecha_hora_contacto,
            fecha_hora_asignacion_sac=item.fecha_hora_asignacion_sac,
            fecha_hora_visualizado_sac=item.fecha_hora_visualizado_sac,
            categoria_problema_id=categoria.id,
            descripcion_ciudadano=item.descripcion_ciudadano,
            barrio_id=barrio.id if barrio else None,
            calle=item.calle,
            altura=item.altura,
            datos_adicionales_ubicacion=item.datos_adicionales_ubicacion,
            telefono_extraido=item.telefono_extraido,
            latitud=lat_final,
            longitud=lng_final,
            precision_ubicacion=precision,
            requiere_respuesta_inmediata=item.requiere_respuesta_inmediata,
            cantidad_reiterados=item.cantidad_reiterados,
            fecha_ultimo_reiterado=item.fecha_ultimo_reiterado,
            estado_reclamo_id=estado_pendiente_id,
        )
        await self.uow.reclamos.crear_reclamo(nuevo)
        await self.uow.reclamos.registrar_historial_estado(
            reclamo_id=nuevo.id,
            estado_anterior_id=None,
            estado_nuevo_id=estado_pendiente_id,
            origen_cambio="importacion_sac",
            observacion=f"Ingresado desde lote SAC #{lote_id}.",
            cambiado_en=nuevo.fecha_hora_contacto,
        )
        return True

    async def cambiar_estado_reclamo(
        self,
        reclamo_id: int,
        codigo_estado_destino: str,
        origen_cambio: str = "panel_web",
        observacion: str = "",
    ) -> Reclamo:
        async with self.uow:
            reclamo = await self.uow.reclamos.obtener_por_id(reclamo_id)
            if reclamo is None:
                raise ErrorRecursoNoEncontrado(f"Reclamo #{reclamo_id} no encontrado.")

            estado_destino = await self.uow.reclamos.obtener_estado_por_codigo(
                codigo_estado_destino
            )
            if estado_destino is None:
                raise ErrorRecursoNoEncontrado(
                    f"Estado '{codigo_estado_destino}' no existe."
                )

            MaquinaDeEstadosReclamo.validar_transicion(
                reclamo.estado_reclamo.codigo, estado_destino.codigo
            )

            if reclamo.estado_reclamo_id != estado_destino.id:
                estado_ant_cod = reclamo.estado_reclamo.codigo
                estado_anterior_id = reclamo.estado_reclamo_id
                reclamo.estado_reclamo_id = estado_destino.id
                if estado_ant_cod in {
                    CodigoEstadoReclamo.EN_REVISION,
                    CodigoEstadoReclamo.SOLUCIONADO,
                } and estado_destino.codigo in {
                    CodigoEstadoReclamo.PENDIENTE,
                    CodigoEstadoReclamo.EN_PROCESO,
                }:
                    reclamo.enviado_a_sac_en = None
                    reclamo.forma_cierre_sac = None
                await self.uow.reclamos.registrar_historial_estado(
                    reclamo_id=reclamo.id,
                    estado_anterior_id=estado_anterior_id,
                    estado_nuevo_id=estado_destino.id,
                    origen_cambio=origen_cambio,
                    observacion=observacion,
                )

                if estado_destino.codigo == CodigoEstadoReclamo.EN_PROCESO:
                    visita_activa = await self.uow.visitas.obtener_visita_activa_de_reclamo(
                        reclamo.id
                    )
                    if visita_activa is None:
                        await self.uow.visitas.crear_visita(
                            VisitaCampo(reclamo_id=reclamo.id, estado_visita="en_curso")
                        )

            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            await self.uow.sesion.refresh(reclamo)
            return reclamo

    async def preparar_borrador_cierre(
        self,
        reclamo_id: int,
        descripcion_resolucion: str,
        estado_cierre_actual: str = EstadoCierreWhatsApp.SIN_CIERRE,
        plan_ruta_id: int | None = None,
        evidencias_adjuntas: list[dict[str, Any]] | None = None,
    ) -> VisitaCampo:
        descripcion_limpia = MaquinaDeEstadosCierreWhatsApp.validar_puede_solicitar_confirmacion(
            estado_cierre_actual=estado_cierre_actual,
            descripcion_resolucion=descripcion_resolucion,
        )

        async with self.uow:
            reclamo = await self.uow.reclamos.obtener_por_id(reclamo_id)
            if reclamo is None:
                raise ErrorRecursoNoEncontrado(f"Reclamo #{reclamo_id} no encontrado.")

            estado_destino_codigo = (
                CodigoEstadoReclamo.EN_PROCESO
                if reclamo.estado_reclamo.codigo == CodigoEstadoReclamo.PENDIENTE
                else reclamo.estado_reclamo.codigo
            )
            estado_en_proceso = await self.uow.reclamos.obtener_estado_por_codigo(
                CodigoEstadoReclamo.EN_PROCESO
            )
            if estado_en_proceso is None:
                raise ErrorRecursoNoEncontrado("Estado 'en_proceso' no encontrado.")

            MaquinaDeEstadosReclamo.validar_transicion(
                reclamo.estado_reclamo.codigo, estado_destino_codigo
            )

            visita = await self.uow.visitas.obtener_visita_activa_de_reclamo(reclamo.id)
            if visita is None:
                visita = VisitaCampo(
                    reclamo_id=reclamo.id,
                    plan_ruta_id=plan_ruta_id,
                    estado_visita="borrador_cierre",
                )
                await self.uow.visitas.crear_visita(visita)

            visita.descripcion_resolucion = descripcion_limpia
            visita.estado_visita = "borrador_cierre"
            visita.finalizada_en = datetime.now(timezone.utc)

            for ev in evidencias_adjuntas or []:
                if self.almacenamiento is not None and ev.get("contenido_bytes"):
                    res_alm = await self.almacenamiento.guardar_evidencia(
                        reclamo_id=reclamo.id,
                        visita_id=visita.id,
                        contenido_bytes=ev["contenido_bytes"],
                        nombre_original=ev.get("nombre_archivo", "evidencia.jpg"),
                        mime_type=ev.get("mime_type", "image/jpeg"),
                    )
                    await self.uow.visitas.adjuntar_evidencia(
                        EvidenciaVisita(
                            visita_campo_id=visita.id,
                            tipo_medio=ev.get("tipo_medio", "imagen"),
                            ruta_almacenamiento=res_alm.ruta_almacenamiento,
                            nombre_archivo_original=res_alm.nombre_archivo,
                            tamano_bytes=res_alm.tamano_bytes,
                            resumen_ia_opcional=ev.get("resumen_ia_opcional"),
                        )
                    )

            await self.uow.sesion.flush()
            cantidad_fotos = len(visita.evidencias)
            barrio_txt = reclamo.barrio.nombre if reclamo.barrio else "Sin barrio"
            visita.resumen_plan_entrega = (
                f"PLAN DE ENTREGA - RECLAMO N° {reclamo.numero_contacto_sac}\n"
                f"• Categoria: {reclamo.categoria_problema.nombre}\n"
                f"• Ubicacion: {reclamo.calle} {reclamo.altura} ({barrio_txt})\n"
                f"• Resolucion informada: {descripcion_limpia}\n"
                f"• Evidencias adjuntas: {cantidad_fotos} archivo(s)"
            )

            if (
                reclamo.estado_reclamo.codigo == CodigoEstadoReclamo.PENDIENTE
                and reclamo.estado_reclamo_id != estado_en_proceso.id
            ):
                estado_ant_id = reclamo.estado_reclamo_id
                reclamo.estado_reclamo_id = estado_en_proceso.id
                await self.uow.reclamos.registrar_historial_estado(
                    reclamo_id=reclamo.id,
                    estado_anterior_id=estado_ant_id,
                    estado_nuevo_id=estado_en_proceso.id,
                    origen_cambio="agente_whatsapp",
                    observacion="Borrador de Plan de Entrega generado; aguardando confirmacion del jefe.",
                )

            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            await self.uow.sesion.refresh(visita)
            return visita

    async def confirmar_cierre_visita(
        self,
        reclamo_id: int,
        visita_id: int,
        mensaje_confirmacion_jefe: str,
        estado_cierre_actual: str = EstadoCierreWhatsApp.ESPERANDO_CONFIRMACION_JEFE,
        confirmado_explicitamente: bool = True,
        origen_cambio: str = "agente_whatsapp",
    ) -> Reclamo:
        async with self.uow:
            reclamo = await self.uow.reclamos.obtener_por_id(reclamo_id)
            if reclamo is None:
                raise ErrorRecursoNoEncontrado(f"Reclamo #{reclamo_id} no encontrado.")

            visita = await self.uow.visitas.obtener_por_id(visita_id)
            if visita is None or visita.reclamo_id != reclamo.id:
                raise ErrorRecursoNoEncontrado(f"Visita #{visita_id} no encontrada para el reclamo.")

            descripcion_validada = MaquinaDeEstadosCierreWhatsApp.validar_confirmacion_definitiva(
                estado_cierre_actual=estado_cierre_actual,
                descripcion_resolucion=visita.descripcion_resolucion,
                confirmado_explicitamente=confirmado_explicitamente,
            )

            estado_solucionado = await self.uow.reclamos.obtener_estado_por_codigo(
                CodigoEstadoReclamo.SOLUCIONADO
            )
            if estado_solucionado is None:
                raise ErrorRecursoNoEncontrado("Estado 'solucionado' no encontrado.")

            MaquinaDeEstadosReclamo.validar_transicion(
                reclamo.estado_reclamo.codigo, CodigoEstadoReclamo.SOLUCIONADO
            )

            ahora = datetime.now(timezone.utc)
            visita.descripcion_resolucion = descripcion_validada
            visita.confirmado_por_jefe_en = ahora
            visita.mensaje_confirmacion_jefe = mensaje_confirmacion_jefe.strip()
            visita.estado_visita = "confirmada"
            if visita.finalizada_en is None:
                visita.finalizada_en = ahora

            estado_anterior_id = reclamo.estado_reclamo_id
            reclamo.estado_reclamo_id = estado_solucionado.id
            await self.uow.reclamos.registrar_historial_estado(
                reclamo_id=reclamo.id,
                estado_anterior_id=estado_anterior_id,
                estado_nuevo_id=estado_solucionado.id,
                origen_cambio=origen_cambio,
                observacion="Cierre confirmado por el jefe de equipo. Listo para recepcion / SAC.",
                cambiado_en=ahora,
            )

            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            await self.uow.sesion.refresh(reclamo)
            return reclamo

    async def marcar_enviado_a_sac(
        self,
        reclamo_id: int,
        forma_cierre_sac: str | None = None,
    ) -> Reclamo:
        async with self.uow:
            reclamo = await self.uow.reclamos.obtener_por_id(reclamo_id)
            if reclamo is None:
                raise ErrorRecursoNoEncontrado(f"Reclamo #{reclamo_id} no encontrado.")
            if reclamo.estado_reclamo.codigo not in {
                CodigoEstadoReclamo.SOLUCIONADO,
                CodigoEstadoReclamo.EN_REVISION,
            }:
                raise ErrorConflictoDatos(
                    "Solo se pueden marcar como pasados al SAC los reclamos en estado 'solucionado' o 'en_revision'."
                )
            reclamo.enviado_a_sac_en = datetime.now(timezone.utc)
            if forma_cierre_sac:
                reclamo.forma_cierre_sac = forma_cierre_sac.strip()
            elif reclamo.estado_reclamo.codigo == CodigoEstadoReclamo.EN_REVISION:
                reclamo.forma_cierre_sac = "Aviso En revisión informado al SAC"
            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            await self.uow.sesion.refresh(reclamo)
            return reclamo

    async def pasar_reclamos_a_revision(
        self,
        reclamo_ids: list[int],
        motivo_formal: str,
        titulo_aviso: str = "Revisión operativa para SAC",
        origen_cambio: str = "agente_whatsapp",
    ) -> list[Reclamo]:
        """Pasa uno o varios reclamos a 'en_revision' y genera aviso formal en Bandeja SAC."""
        motivo_limpio = (motivo_formal or "").strip()
        if len(motivo_limpio) < 10:
            motivo_limpio = f"Aviso formal para SAC: {motivo_limpio or 'Caso pasado a revisión operativa.'}"

        actualizados: list[Reclamo] = []
        ahora = datetime.now(timezone.utc)
        async with self.uow:
            estado_rev = await self.uow.reclamos.obtener_estado_por_codigo(
                CodigoEstadoReclamo.EN_REVISION
            )
            if estado_rev is None:
                raise ErrorRecursoNoEncontrado("Estado 'en_revision' no encontrado.")

            for reclamo_id in reclamo_ids:
                reclamo = await self.uow.reclamos.obtener_por_id(reclamo_id)
                if reclamo is None:
                    continue
                MaquinaDeEstadosReclamo.validar_transicion(
                    reclamo.estado_reclamo.codigo, CodigoEstadoReclamo.EN_REVISION
                )
                estado_anterior_id = reclamo.estado_reclamo_id
                reclamo.estado_reclamo_id = estado_rev.id
                # Al pasar a revision con aviso al SAC, reingresa como pendiente de envio en Recepcion
                reclamo.enviado_a_sac_en = None
                reclamo.forma_cierre_sac = None

                barrio_txt = reclamo.barrio.nombre if reclamo.barrio else "Sin barrio"
                resumen_sac = (
                    f"AVISO EN REVISIÓN PARA SAC - RECLAMO N° {reclamo.numero_contacto_sac}\n"
                    f"• Motivo: {titulo_aviso}\n"
                    f"• Ubicacion: {reclamo.calle} {reclamo.altura} ({barrio_txt})\n"
                    f"• Detalle formal: {motivo_limpio}\n"
                    "• Situacion local: Permanece En revisión ante nueva información o disponibilidad de móvil."
                )

                visita = await self.uow.visitas.obtener_visita_activa_de_reclamo(reclamo.id)
                if visita is None:
                    visita = VisitaCampo(
                        reclamo_id=reclamo.id,
                        estado_visita="confirmada",
                        descripcion_resolucion=motivo_limpio,
                        resumen_plan_entrega=resumen_sac,
                        confirmado_por_jefe_en=ahora,
                        finalizada_en=ahora,
                        mensaje_confirmacion_jefe=titulo_aviso[:500],
                    )
                    await self.uow.visitas.crear_visita(visita)
                else:
                    visita.descripcion_resolucion = motivo_limpio
                    visita.resumen_plan_entrega = resumen_sac
                    visita.confirmado_por_jefe_en = ahora
                    visita.finalizada_en = ahora
                    visita.estado_visita = "confirmada"
                    visita.mensaje_confirmacion_jefe = titulo_aviso[:500]

                await self.uow.reclamos.registrar_historial_estado(
                    reclamo_id=reclamo.id,
                    estado_anterior_id=estado_anterior_id,
                    estado_nuevo_id=estado_rev.id,
                    origen_cambio=origen_cambio,
                    observacion=f"En revisión ({titulo_aviso}): {motivo_limpio[:240]}",
                    cambiado_en=ahora,
                )
                actualizados.append(reclamo)

            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            for r in actualizados:
                await self.uow.sesion.refresh(r)
        return actualizados

    async def reactivar_reclamos_en_revision(
        self,
        reclamo_ids: list[int],
        codigo_estado_destino: str = CodigoEstadoReclamo.PENDIENTE,
        motivo: str = "Reactivado para visita operativa",
        origen_cambio: str = "agente_whatsapp",
    ) -> list[Reclamo]:
        """Devuelve reclamos desde 'en_revision' hacia 'pendiente' o 'en_proceso'."""
        actualizados: list[Reclamo] = []
        ahora = datetime.now(timezone.utc)
        async with self.uow:
            estado_dest = await self.uow.reclamos.obtener_estado_por_codigo(
                codigo_estado_destino
            )
            if estado_dest is None:
                raise ErrorRecursoNoEncontrado(
                    f"Estado '{codigo_estado_destino}' no encontrado."
                )
            for reclamo_id in reclamo_ids:
                reclamo = await self.uow.reclamos.obtener_por_id(reclamo_id)
                if reclamo is None:
                    continue
                if reclamo.estado_reclamo.codigo != CodigoEstadoReclamo.EN_REVISION:
                    continue
                MaquinaDeEstadosReclamo.validar_transicion(
                    reclamo.estado_reclamo.codigo, estado_dest.codigo
                )
                ant_id = reclamo.estado_reclamo_id
                reclamo.estado_reclamo_id = estado_dest.id
                reclamo.enviado_a_sac_en = None
                reclamo.forma_cierre_sac = None
                await self.uow.reclamos.registrar_historial_estado(
                    reclamo_id=reclamo.id,
                    estado_anterior_id=ant_id,
                    estado_nuevo_id=estado_dest.id,
                    origen_cambio=origen_cambio,
                    observacion=motivo,
                    cambiado_en=ahora,
                )
                actualizados.append(reclamo)

            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            for r in actualizados:
                await self.uow.sesion.refresh(r)
        return actualizados
