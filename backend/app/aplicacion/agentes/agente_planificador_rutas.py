import re
from dataclasses import dataclass
from typing import Any

from app.aplicacion.servicios.servicio_rutas import ServicioRutas
from app.dominio.modelos.mensajeria_agentes import SesionWhatsApp
from app.infraestructura.estrategias.estrategia_rutas_postgis import (
    construir_enlace_google_maps,
    construir_enlace_ruta_completa_google_maps,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.infraestructura.traductor_sac import normalizar_texto_clave


@dataclass
class RespuestaEspecialista:
    """Respuesta unificada de un agente especialista al Orquestador."""

    nombre_agente: str
    mensaje_texto: str
    herramientas_usadas: list[str]
    modelo_ia: str = "deterministico_postgis"
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    latencia_ms: int = 0
    estado_traza: str = "exito"
    mensaje_error: str | None = None
    datos_interactivos: dict[str, Any] | None = None


class AgentePlanificadorDeRutas:
    """Agente 2: calcula ruta optima (0 tokens) y registra casos tomados en 'en_proceso'."""

    NOMBRE_AGENTE = "AgentePlanificadorDeRutas"

    def __init__(self, uow: UnidadDeTrabajoSQLAlchemy) -> None:
        self.uow = uow
        self.servicio_rutas = ServicioRutas(uow)

    async def gestionar_solicitud_ruta(
        self,
        sesion_wa: SesionWhatsApp,
        contenido_texto: str,
        origen_latitud: float | None = None,
        origen_longitud: float | None = None,
    ) -> RespuestaEspecialista:
        """Orquesta el flujo guiado de rutas: modo general, por barrio, por categoria o urgencias."""
        if origen_latitud is not None and origen_longitud is not None:
            return await self.planificar_ruta(
                sesion_wa=sesion_wa,
                origen_latitud=origen_latitud,
                origen_longitud=origen_longitud,
                modo_cercania_estricta=False,
                etiqueta_filtro="Ruta general desde tu GPS",
            )

        ctx = dict(sesion_wa.contexto_resumido_json or {})
        flujo = dict(ctx.get("flujo_ruta") or {})
        foco = dict(ctx.get("foco_consulta") or {})
        texto_norm = normalizar_texto_clave(contenido_texto)

        # 0. Comandos compuestos explicitos (ej. "barrio: X | categoria: Y | urgencias")
        if "|" in contenido_texto:
            compuesto = await self._parsear_comando_compuesto(contenido_texto)
            if compuesto is not None:
                c_barrio = compuesto.get("barrio")
                c_cat = compuesto.get("categoria")
                c_urg = bool(compuesto.get("solo_urgentes"))
                if c_barrio is not None:
                    partes_etiqueta = [f"Barrio: {c_barrio['barrio_nombre']}"]
                    if c_cat is not None:
                        partes_etiqueta.append(str(c_cat["categoria_nombre"]))
                    if c_urg:
                        partes_etiqueta.append("Solo urgencias")
                    return await self.planificar_ruta(
                        sesion_wa=sesion_wa,
                        barrio_id=int(c_barrio["barrio_id"]),
                        categoria_id=int(c_cat["categoria_id"]) if c_cat else None,
                        solo_urgentes=c_urg,
                        modo_cercania_estricta=True,
                        etiqueta_filtro=" · ".join(partes_etiqueta),
                    )
                if c_cat is not None:
                    return await self._responder_selector_barrios(
                        categoria_id=int(c_cat["categoria_id"]),
                        categoria_nombre=str(c_cat["categoria_nombre"]),
                        solo_urgentes=c_urg,
                        contexto_filtro="urgencias" if c_urg else "categoria",
                    )

        # 1. Seleccion explicita o implicita de un barrio (en flujo activo o prefijo "barrio:")
        barrio_elegido = await self._resolver_barrio_seleccionado(
            contenido_texto=contenido_texto,
            texto_norm=texto_norm,
            flujo=flujo,
        )
        if barrio_elegido is not None:
            cat_id = flujo.get("categoria_id")
            cat_nombre = flujo.get("categoria_nombre")
            solo_urg = bool(flujo.get("solo_urgentes"))
            partes_etiqueta = [f"Barrio: {barrio_elegido['barrio_nombre']}"]
            if cat_nombre:
                partes_etiqueta.append(str(cat_nombre))
            if solo_urg:
                partes_etiqueta.append("Solo urgencias")
            return await self.planificar_ruta(
                sesion_wa=sesion_wa,
                barrio_id=int(barrio_elegido["barrio_id"]),
                categoria_id=int(cat_id) if cat_id is not None else None,
                solo_urgentes=solo_urg,
                modo_cercania_estricta=True,
                etiqueta_filtro=" · ".join(partes_etiqueta),
            )

        # 2. Seleccion explicita o implicita de una categoria (en flujo activo o prefijo "categoria:")
        cat_elegida = await self._resolver_categoria_seleccionada(
            contenido_texto=contenido_texto,
            texto_norm=texto_norm,
            flujo=flujo,
        )
        if cat_elegida is not None:
            solo_urg = bool(flujo.get("solo_urgentes"))
            if solo_urg:
                return await self.planificar_ruta(
                    sesion_wa=sesion_wa,
                    categoria_id=int(cat_elegida["categoria_id"]),
                    solo_urgentes=True,
                    modo_cercania_estricta=False,
                    etiqueta_filtro=f"Urgencias · {cat_elegida['categoria_nombre']}",
                )
            return await self._responder_selector_barrios(
                categoria_id=int(cat_elegida["categoria_id"]),
                categoria_nombre=str(cat_elegida["categoria_nombre"]),
                solo_urgentes=False,
                contexto_filtro="categoria",
            )

        # 3. Sub-opciones de urgencias (por barrio vs por categoria)
        if "urgencias por barrio" in texto_norm or (
            flujo.get("paso") == "elegir_modo_urgencias" and "barrio" in texto_norm
        ):
            return await self._responder_selector_barrios(
                solo_urgentes=True,
                contexto_filtro="urgencias",
            )

        if "urgencias por categoria" in texto_norm or (
            flujo.get("paso") == "elegir_modo_urgencias" and "categoria" in texto_norm
        ):
            return await self._responder_selector_categorias(solo_urgentes=True)

        # 4. Modos principales explicitos
        if any(p in texto_norm for p in ("ruta general", "en general", "toda la ciudad")) or (
            flujo.get("paso") == "elegir_modo" and "general" in texto_norm
        ):
            return await self.planificar_ruta(
                sesion_wa=sesion_wa,
                modo_cercania_estricta=False,
                etiqueta_filtro="Ruta general (corredor óptimo)",
            )

        if texto_norm in {"por barrio", "ruta por barrio", "ver barrios"} or (
            "ruta por barrio" in texto_norm
        ):
            return await self._responder_selector_barrios(
                solo_urgentes=False,
                contexto_filtro="general",
            )

        if texto_norm in {"por categoria", "ver categorias"}:
            return await self._responder_selector_categorias(solo_urgentes=False)

        # 4b. Deteccion en lenguaje natural con memoria de foco conversacional (categoria/barrio/urgencias)
        pide_urgentes = "urgenc" in texto_norm or "urgent" in texto_norm
        pide_lista_barrios = any(
            k in texto_norm
            for k in (
                "barrios",
                "todos los barrios",
                "donde esta",
                "en donde esta",
                "concentran",
                "lista de",
                "pasame la lista",
            )
        )
        pide_lista_cats = any(
            k in texto_norm
            for k in ("categorias", "todas las categorias", "que categorias")
        )
        cat_nat = await self._detectar_categoria_en_texto(texto_norm=texto_norm, foco=foco)
        barrio_nat = await self._detectar_barrio_en_texto(texto_norm=texto_norm, foco=foco)

        if barrio_nat is not None and (cat_nat is not None or pide_urgentes) and not pide_lista_cats:
            partes_et = [f"Barrio: {barrio_nat['barrio_nombre']}"]
            if cat_nat is not None:
                partes_et.append(str(cat_nat["categoria_nombre"]))
            if pide_urgentes:
                partes_et.append("Solo urgencias")
            return await self.planificar_ruta(
                sesion_wa=sesion_wa,
                barrio_id=int(barrio_nat["barrio_id"]),
                categoria_id=int(cat_nat["categoria_id"]) if cat_nat else None,
                solo_urgentes=pide_urgentes,
                modo_cercania_estricta=True,
                etiqueta_filtro=" · ".join(partes_et),
            )

        if cat_nat is not None:
            return await self._responder_selector_barrios(
                categoria_id=int(cat_nat["categoria_id"]),
                categoria_nombre=str(cat_nat["categoria_nombre"]),
                solo_urgentes=pide_urgentes,
                contexto_filtro="urgencias" if pide_urgentes else "categoria",
            )

        if barrio_nat is not None and pide_lista_cats:
            return await self._responder_selector_categorias(
                solo_urgentes=pide_urgentes,
                barrio_id=int(barrio_nat["barrio_id"]),
                barrio_nombre=str(barrio_nat["barrio_nombre"]),
            )

        if barrio_nat is not None:
            et_b = (
                f"Urgencias · {barrio_nat['barrio_nombre']}"
                if pide_urgentes
                else f"Barrio: {barrio_nat['barrio_nombre']}"
            )
            return await self.planificar_ruta(
                sesion_wa=sesion_wa,
                barrio_id=int(barrio_nat["barrio_id"]),
                solo_urgentes=pide_urgentes,
                modo_cercania_estricta=True,
                etiqueta_filtro=et_b,
            )

        if pide_urgentes and pide_lista_barrios:
            return await self._responder_selector_barrios(
                solo_urgentes=True,
                contexto_filtro="urgencias",
            )

        if pide_lista_cats or any(p in texto_norm for p in ("por categoria", "ver categorias")):
            return await self._responder_selector_categorias(solo_urgentes=pide_urgentes)

        if any(p in texto_norm for p in ("por barrio", "ver barrios")) or (
            pide_lista_barrios and "barrios" in texto_norm
        ):
            return await self._responder_selector_barrios(
                solo_urgentes=False,
                contexto_filtro="general",
            )

        if any(p in texto_norm for p in ("solo urgencias", "urgencias hoy", "urgencias", "urgentes")):
            resumen = await self.servicio_rutas.obtener_resumen_pendientes_ruta()
            if resumen["total_urgentes"] == 0:
                return RespuestaEspecialista(
                    nombre_agente=self.NOMBRE_AGENTE,
                    mensaje_texto=(
                        "Jefe, no hay reclamos urgentes pendientes. ¿Armamos ruta *Por barrio* o *Ruta general*?"
                    ),
                    herramientas_usadas=["analizar_urgencias_pendientes"],
                )
            flujo_nuevo = {"paso": "elegir_modo_urgencias", "solo_urgentes": True}
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto=(
                    f"Jefe, hay *{resumen['total_urgentes']} casos urgentes* pendientes. "
                    "¿Los organizamos *Por barrio* o *Por categoría*?"
                ),
                herramientas_usadas=["analizar_urgencias_pendientes"],
                datos_interactivos={
                    "tipo": "tarjeta_selector_urgencias_modo",
                    "total_urgentes": resumen["total_urgentes"],
                    "cantidad_barrios_urgentes": resumen["cantidad_barrios_urgentes"],
                    "cantidad_categorias_urgentes": resumen["cantidad_categorias_urgentes"],
                    "flujo_ruta": flujo_nuevo,
                },
            )

        # 5. Pedido abierto de ruta del dia -> analizar 5 factores, recomendar y ofrecer filtros
        resumen = await self.servicio_rutas.obtener_resumen_pendientes_ruta()
        if resumen["total_pendientes"] == 0:
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto="Jefe, no hay reclamos pendientes para planificar hoy.",
                herramientas_usadas=["analizar_pendientes_ruta"],
            )

        recomendacion = await self.servicio_rutas.calcular_recomendacion_diaria()
        if recomendacion is not None:
            nota_proceso = (
                f" (además hay {recomendacion['total_en_proceso']} en proceso)"
                if recomendacion["total_en_proceso"] > 0
                else ""
            )
            alertas_sla = recomendacion.get("alertas_sla_externas") or []
            nota_sla = ""
            if alertas_sla:
                a0 = alertas_sla[0]
                nota_sla = (
                    f" Atención: hay {len(alertas_sla)} urgencia(s) por vencer SLA 24h en otra zona "
                    f"(ej. `{a0['numero_contacto_sac']}` en {a0['barrio_nombre']})."
                )
            mensaje_ruta = (
                f"Jefe, hoy hay *{resumen['total_pendientes']} pendientes* ({resumen['total_urgentes']} urgentes). "
                f"Le recomiendo arrancar por *{recomendacion['barrio_nombre']}* "
                f"({recomendacion['total_casos']} casos, {recomendacion['urgentes']} urgentes, a {recomendacion['distancia_km']} km)"
                f"{nota_proceso}.{nota_sla} ¿Le armo esa ruta o prefiere otro filtro?"
            )
        else:
            mensaje_ruta = (
                f"Jefe, tenemos *{resumen['total_pendientes']} casos pendientes* "
                f"({resumen['total_urgentes']} urgentes) en *{resumen['cantidad_barrios']} barrios*. "
                "¿Recorremos *Por barrio* o en *Ruta general*?"
            )

        datos_selector: dict[str, Any] = {
            "tipo": "tarjeta_selector_modo_ruta",
            **resumen,
            "recomendacion_diaria": recomendacion,
            "flujo_ruta": {"paso": "elegir_modo"},
        }
        if recomendacion is not None:
            datos_selector["propuesta_ruta_recomendada"] = {
                "tipo_consulta": "recomendacion_diaria",
                "barrio_id": recomendacion["barrio_id"],
                "barrio_nombre": recomendacion["barrio_nombre"],
                "categoria_id": None,
                "solo_urgentes": False,
                "etiqueta_filtro": f"Barrio: {recomendacion['barrio_nombre']}",
            }

        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_AGENTE,
            mensaje_texto=mensaje_ruta,
            herramientas_usadas=["analizar_pendientes_ruta", "calcular_recomendacion_diaria"],
            datos_interactivos=datos_selector,
        )

    async def _responder_selector_barrios(
        self,
        categoria_id: int | None = None,
        categoria_nombre: str | None = None,
        solo_urgentes: bool = False,
        contexto_filtro: str = "general",
    ) -> RespuestaEspecialista:
        barrios = await self.servicio_rutas.analizar_barrios_para_ruta(
            categoria_id=categoria_id,
            solo_urgentes=solo_urgentes,
        )
        if not barrios:
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto="Jefe, no encontré barrios con casos pendientes para ese filtro.",
                herramientas_usadas=["analizar_barrios_ruta"],
            )

        top = barrios[0]
        barrios_visibles = barrios[:20]
        total_casos_filtro = sum(int(b["total_casos"]) for b in barrios)
        total_urgentes_filtro = sum(int(b["urgentes"]) for b in barrios)

        for b in barrios_visibles:
            partes_cmd = [f"barrio: {b['barrio_nombre']}"]
            if categoria_nombre:
                partes_cmd.append(f"categoria: {categoria_nombre}")
            if solo_urgentes:
                partes_cmd.append("urgencias")
            b["comando_directo"] = " | ".join(partes_cmd)

        if solo_urgentes and categoria_nombre:
            recomendacion = (
                f"Jefe, en urgencias de *{categoria_nombre}* ({total_casos_filtro} casos en {len(barrios)} barrio(s)) "
                f"le recomiendo *{top['barrio_nombre']}*: concentra *{top['urgentes']} urgencia(s)* a {top['distancia_desde_base_km']} km."
            )
            etiqueta_boton = f"Armar recomendada: {top['barrio_nombre']} · {categoria_nombre} (Urg.)"
        elif solo_urgentes:
            recomendacion = (
                f"Jefe, en urgencias ({total_urgentes_filtro} casos en {len(barrios)} barrio(s)) "
                f"le recomiendo empezar por *{top['barrio_nombre']}*: tiene *{top['urgentes']} urgencia(s)* a {top['distancia_desde_base_km']} km."
            )
            etiqueta_boton = f"Armar recomendada: {top['barrio_nombre']} (Urgencias)"
        elif categoria_nombre:
            recomendacion = (
                f"Jefe, en *{categoria_nombre}* hay *{total_casos_filtro} caso(s)* en {len(barrios)} barrio(s). "
                f"Le recomiendo arrancar por *{top['barrio_nombre']}*: tiene *{top['total_casos']} caso(s)* ({top['urgentes']} urgentes) a {top['distancia_desde_base_km']} km."
            )
            etiqueta_boton = f"Armar recomendada: {top['barrio_nombre']} · {categoria_nombre}"
        else:
            recomendacion = (
                f"Jefe, le recomiendo *{top['barrio_nombre']}*: "
                f"concentra *{top['total_casos']} caso(s)* ({top['urgentes']} urgentes) a {top['distancia_desde_base_km']} km."
            )
            etiqueta_boton = f"Armar recomendada: {top['barrio_nombre']}"

        recomendado_destacado = {
            "barrio_id": top["barrio_id"],
            "barrio_nombre": top["barrio_nombre"],
            "total_casos": top["total_casos"],
            "urgentes": top["urgentes"],
            "distancia_km": top["distancia_desde_base_km"],
            "motivo_corto": recomendacion.replace("*", ""),
            "comando_directo": top["comando_directo"],
            "etiqueta_boton": etiqueta_boton,
        }
        etiqueta_prop = (
            f"Barrio: {top['barrio_nombre']} · {categoria_nombre}"
            if categoria_nombre
            else (
                f"Urgencias · {top['barrio_nombre']}"
                if solo_urgentes
                else f"Barrio: {top['barrio_nombre']}"
            )
        )

        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_AGENTE,
            mensaje_texto=f"{recomendacion} Elija el barrio para armar la ruta.",
            herramientas_usadas=["analizar_barrios_ruta"],
            datos_interactivos={
                "tipo": "tarjeta_selector_barrios",
                "contexto_filtro": contexto_filtro,
                "categoria_id": categoria_id,
                "categoria_nombre": categoria_nombre,
                "solo_urgentes": solo_urgentes,
                "total_casos_filtro": total_casos_filtro,
                "total_urgentes_filtro": total_urgentes_filtro,
                "recomendacion_texto": recomendacion.replace("*", ""),
                "recomendado_destacado": recomendado_destacado,
                "barrios": barrios_visibles,
                "propuesta_ruta_recomendada": {
                    "tipo_consulta": "selector_barrios_recomendado",
                    "barrio_id": top["barrio_id"],
                    "barrio_nombre": top["barrio_nombre"],
                    "categoria_id": categoria_id,
                    "categoria_nombre": categoria_nombre,
                    "solo_urgentes": solo_urgentes,
                    "etiqueta_filtro": etiqueta_prop,
                },
                "foco_consulta": {
                    "categoria_id": categoria_id,
                    "categoria_nombre": categoria_nombre,
                    "barrio_id": top["barrio_id"],
                    "barrio_nombre": top["barrio_nombre"],
                    "solo_urgentes": solo_urgentes,
                },
                "flujo_ruta": {
                    "paso": "elegir_barrio",
                    "categoria_id": categoria_id,
                    "categoria_nombre": categoria_nombre,
                    "solo_urgentes": solo_urgentes,
                    "barrios_disponibles": [
                        {"barrio_id": b["barrio_id"], "barrio_nombre": b["barrio_nombre"]}
                        for b in barrios_visibles
                    ],
                },
            },
        )

    async def _responder_selector_categorias(
        self,
        solo_urgentes: bool = False,
        barrio_id: int | None = None,
        barrio_nombre: str | None = None,
    ) -> RespuestaEspecialista:
        categorias = await self.servicio_rutas.analizar_categorias_para_ruta(
            solo_urgentes=solo_urgentes,
            barrio_id=barrio_id,
        )
        if not categorias:
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto="Jefe, no hay categorías con casos pendientes para ese filtro.",
                herramientas_usadas=["analizar_categorias_ruta"],
            )

        top = categorias[0]
        total_casos_filtro = sum(int(c["total_casos"]) for c in categorias)
        total_urgentes_filtro = sum(int(c["urgentes"]) for c in categorias)

        for c in categorias:
            partes_cmd: list[str] = []
            if barrio_nombre:
                partes_cmd.append(f"barrio: {barrio_nombre}")
            partes_cmd.append(f"categoria: {c['categoria_nombre']}")
            if solo_urgentes:
                partes_cmd.append("urgencias")
            c["comando_directo"] = " | ".join(partes_cmd)

        if barrio_nombre and solo_urgentes:
            recomendacion = (
                f"Jefe, en *{barrio_nombre}* las urgencias se concentran en *{top['categoria_nombre']}* "
                f"({top['urgentes']} urgencia(s))."
            )
            etiqueta_boton = f"Armar recomendada: {barrio_nombre} · {top['categoria_nombre']} (Urg.)"
        elif barrio_nombre:
            recomendacion = (
                f"Jefe, en *{barrio_nombre}* ({total_casos_filtro} casos) predomina *{top['categoria_nombre']}* "
                f"({top['total_casos']} caso(s), {top['urgentes']} urgentes)."
            )
            etiqueta_boton = f"Armar recomendada: {barrio_nombre} · {top['categoria_nombre']}"
        elif solo_urgentes:
            recomendacion = (
                f"Jefe, en urgencias conviene priorizar *{top['categoria_nombre']}* "
                f"({top['urgentes']} urgencia(s) en {top['cantidad_barrios']} barrio(s), foco en {top.get('barrio_top_nombre')})."
            )
            etiqueta_boton = f"Armar recomendada: {top['categoria_nombre']} (Urgencias)"
        else:
            recomendacion = (
                f"Jefe, la categoría más demandada es *{top['categoria_nombre']}* "
                f"({top['total_casos']} casos en {top['cantidad_barrios']} barrios, foco en {top.get('barrio_top_nombre')}). Elija una para ver sus barrios."
            )
            etiqueta_boton = f"Ver barrios recomendados: {top['categoria_nombre']}"

        recomendado_destacado = {
            "categoria_id": top["categoria_id"],
            "categoria_nombre": top["categoria_nombre"],
            "total_casos": top["total_casos"],
            "urgentes": top["urgentes"],
            "cantidad_barrios": top["cantidad_barrios"],
            "barrio_top_nombre": top.get("barrio_top_nombre"),
            "motivo_corto": recomendacion.replace("*", ""),
            "comando_directo": top["comando_directo"],
            "etiqueta_boton": etiqueta_boton,
        }

        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_AGENTE,
            mensaje_texto=recomendacion,
            herramientas_usadas=["analizar_categorias_ruta"],
            datos_interactivos={
                "tipo": "tarjeta_selector_categorias",
                "solo_urgentes": solo_urgentes,
                "barrio_id": barrio_id,
                "barrio_nombre": barrio_nombre,
                "total_casos_filtro": total_casos_filtro,
                "total_urgentes_filtro": total_urgentes_filtro,
                "recomendacion_texto": recomendacion.replace("*", ""),
                "recomendado_destacado": recomendado_destacado,
                "categorias": categorias,
                "foco_consulta": {
                    "categoria_id": top["categoria_id"],
                    "categoria_nombre": top["categoria_nombre"],
                    "barrio_id": barrio_id or top.get("barrio_top_id"),
                    "barrio_nombre": barrio_nombre or top.get("barrio_top_nombre"),
                    "solo_urgentes": solo_urgentes,
                },
                "flujo_ruta": {
                    "paso": "elegir_categoria",
                    "solo_urgentes": solo_urgentes,
                    "barrio_id": barrio_id,
                    "barrio_nombre": barrio_nombre,
                    "categorias_disponibles": [
                        {
                            "categoria_id": c["categoria_id"],
                            "categoria_nombre": c["categoria_nombre"],
                        }
                        for c in categorias
                    ],
                },
            },
        )

    async def _parsear_comando_compuesto(self, contenido_texto: str) -> dict[str, Any] | None:
        segmentos = [s.strip() for s in contenido_texto.split("|") if s.strip()]
        if not segmentos:
            return None
        barrio_obj: dict[str, Any] | None = None
        cat_obj: dict[str, Any] | None = None
        solo_urg = False
        todos_barrios = await self.uow.reclamos.listar_barrios()
        todas_cats = await self.uow.reclamos.listar_categorias()

        for seg in segmentos:
            seg_norm = normalizar_texto_clave(seg)
            if seg_norm.startswith("barrio:"):
                nombre = normalizar_texto_clave(seg.split(":", 1)[1])
                for b in todos_barrios:
                    b_norm = normalizar_texto_clave(b.nombre)
                    if b_norm == nombre or (len(nombre) >= 4 and nombre in b_norm):
                        barrio_obj = {"barrio_id": b.id, "barrio_nombre": b.nombre}
                        break
            elif seg_norm.startswith("categoria:"):
                nombre = normalizar_texto_clave(seg.split(":", 1)[1])
                for c in todas_cats:
                    c_norm = normalizar_texto_clave(c.nombre)
                    if c_norm == nombre or (len(nombre) >= 4 and nombre in c_norm):
                        cat_obj = {"categoria_id": c.id, "categoria_nombre": c.nombre}
                        break
            elif "urgenc" in seg_norm:
                solo_urg = True

        if barrio_obj is None and cat_obj is None:
            return None
        return {"barrio": barrio_obj, "categoria": cat_obj, "solo_urgentes": solo_urg}

    async def _detectar_categoria_en_texto(
        self,
        texto_norm: str,
        foco: dict[str, Any],
    ) -> dict[str, Any] | None:
        tokens_genericos = {"animal", "animales", "publica", "fauna", "ilegal"}
        todas_cats = await self.uow.reclamos.listar_categorias()
        for c in todas_cats:
            c_norm = normalizar_texto_clave(c.nombre)
            if c_norm in texto_norm:
                return {"categoria_id": c.id, "categoria_nombre": c.nombre}
            tokens_dist = [t for t in c_norm.split() if len(t) >= 5 and t not in tokens_genericos]
            if any(re.search(rf"\b{re.escape(t)}\b", texto_norm) for t in tokens_dist):
                return {"categoria_id": c.id, "categoria_nombre": c.nombre}

        refiere_deictico_cat = any(
            frase in texto_norm
            for frase in (
                "esta categoria",
                "esa categoria",
                "misma categoria",
                "dicha categoria",
                "esa misma",
                "donde esta",
                "en donde esta",
                "que concentran",
                "que la concentran",
                "que lo concentran",
            )
        )
        if refiere_deictico_cat and foco.get("categoria_id"):
            return {
                "categoria_id": int(foco["categoria_id"]),
                "categoria_nombre": str(foco.get("categoria_nombre") or ""),
            }
        return None

    async def _detectar_barrio_en_texto(
        self,
        texto_norm: str,
        foco: dict[str, Any],
    ) -> dict[str, Any] | None:
        todos_barrios = await self.uow.reclamos.listar_barrios()
        barrios_ord = sorted(
            todos_barrios,
            key=lambda b: len(normalizar_texto_clave(b.nombre)),
            reverse=True,
        )
        for b in barrios_ord:
            b_norm = normalizar_texto_clave(b.nombre)
            if len(b_norm) >= 4 and re.search(rf"\b{re.escape(b_norm)}\b", texto_norm):
                return {"barrio_id": b.id, "barrio_nombre": b.nombre}

        refiere_deictico_barrio = any(
            frase in texto_norm
            for frase in (
                "ese barrio",
                "este barrio",
                "mismo barrio",
                "esa zona",
                "esta zona",
            )
        )
        if refiere_deictico_barrio and foco.get("barrio_id"):
            return {
                "barrio_id": int(foco["barrio_id"]),
                "barrio_nombre": str(foco.get("barrio_nombre") or ""),
            }
        return None

    async def _resolver_barrio_seleccionado(
        self,
        contenido_texto: str,
        texto_norm: str,
        flujo: dict[str, Any],
    ) -> dict[str, Any] | None:
        if texto_norm.startswith("barrio:"):
            nombre_buscado = normalizar_texto_clave(contenido_texto.split(":", 1)[1])
        elif flujo.get("paso") == "elegir_barrio":
            nombre_buscado = texto_norm
        else:
            return None

        disponibles = flujo.get("barrios_disponibles") or []
        for b in disponibles:
            b_norm = normalizar_texto_clave(str(b["barrio_nombre"]))
            if b_norm == nombre_buscado or (len(nombre_buscado) >= 4 and nombre_buscado in b_norm):
                return b

        todos_barrios = await self.uow.reclamos.listar_barrios()
        for barrio in todos_barrios:
            b_norm = normalizar_texto_clave(barrio.nombre)
            if b_norm == nombre_buscado or (len(nombre_buscado) >= 4 and nombre_buscado in b_norm):
                return {"barrio_id": barrio.id, "barrio_nombre": barrio.nombre}
        return None

    async def _resolver_categoria_seleccionada(
        self,
        contenido_texto: str,
        texto_norm: str,
        flujo: dict[str, Any],
    ) -> dict[str, Any] | None:
        if texto_norm.startswith("categoria:"):
            nombre_buscado = normalizar_texto_clave(contenido_texto.split(":", 1)[1])
        elif flujo.get("paso") == "elegir_categoria":
            nombre_buscado = texto_norm
        else:
            return None

        disponibles = flujo.get("categorias_disponibles") or []
        for c in disponibles:
            c_norm = normalizar_texto_clave(str(c["categoria_nombre"]))
            if c_norm == nombre_buscado or (len(nombre_buscado) >= 4 and nombre_buscado in c_norm):
                return c

        todas_cats = await self.uow.reclamos.listar_categorias()
        for cat in todas_cats:
            c_norm = normalizar_texto_clave(cat.nombre)
            if c_norm == nombre_buscado or (len(nombre_buscado) >= 4 and nombre_buscado in c_norm):
                return {"categoria_id": cat.id, "categoria_nombre": cat.nombre}
        return None

    async def planificar_ruta(
        self,
        sesion_wa: SesionWhatsApp,
        origen_latitud: float | None = None,
        origen_longitud: float | None = None,
        barrio_id: int | None = None,
        categoria_id: int | None = None,
        solo_urgentes: bool = False,
        modo_cercania_estricta: bool | None = None,
        etiqueta_filtro: str | None = None,
    ) -> RespuestaEspecialista:
        plan, sin_coords = await self.servicio_rutas.generar_plan_ruta_diario(
            maximo_paradas=8,
            origen_latitud=origen_latitud,
            origen_longitud=origen_longitud,
            barrio_id=barrio_id,
            categoria_id=categoria_id,
            solo_urgentes=solo_urgentes,
            modo_cercania_estricta=modo_cercania_estricta,
        )

        if not plan.paradas:
            nombre_barrio_filtro: str | None = None
            nombre_cat_filtro: str | None = None
            if barrio_id is not None:
                b_obj = next(
                    (b for b in await self.uow.reclamos.listar_barrios() if b.id == barrio_id),
                    None,
                )
                nombre_barrio_filtro = b_obj.nombre if b_obj else None
            if categoria_id is not None:
                c_obj = next(
                    (c for c in await self.uow.reclamos.listar_categorias() if c.id == categoria_id),
                    None,
                )
                nombre_cat_filtro = c_obj.nombre if c_obj else None

            zona_desc = " ".join(
                p
                for p in [
                    f"en *{nombre_barrio_filtro}*" if nombre_barrio_filtro else "",
                    f"de *{nombre_cat_filtro}*" if nombre_cat_filtro else "",
                ]
                if p
            ).strip()

            # Si pidio urgencias para un barrio o categoria y dio 0, revisar si hay casos normales ahi
            if solo_urgentes and (barrio_id is not None or categoria_id is not None):
                alternativos = await self.uow.reclamos.listar_candidatos_para_ruta(
                    barrio_id=barrio_id,
                    categoria_id=categoria_id,
                    solo_urgentes=False,
                )
                alt_geo = [r for r in alternativos if r.latitud is not None and r.longitud is not None]
                if alt_geo:
                    partes_et_alt: list[str] = []
                    if nombre_barrio_filtro:
                        partes_et_alt.append(f"Barrio: {nombre_barrio_filtro}")
                    if nombre_cat_filtro:
                        partes_et_alt.append(nombre_cat_filtro)
                    et_alt = " · ".join(partes_et_alt) or "Ruta disponible"
                    ctx_txt = f" {zona_desc}" if zona_desc else ""
                    return RespuestaEspecialista(
                        nombre_agente=self.NOMBRE_AGENTE,
                        mensaje_texto=(
                            f"Jefe,{ctx_txt} no quedan urgencias pendientes, pero sí hay *{len(alt_geo)} caso(s) normales*. "
                            "¿Armamos la ruta con esos casos?"
                        ),
                        herramientas_usadas=["calcular_ruta_diaria", "buscar_alternativa_ruta"],
                        datos_interactivos={
                            "tipo": "propuesta_ruta_recomendada",
                            "propuesta": {
                                "tipo_consulta": "alternativa_sin_urgencias",
                                "barrio_id": barrio_id,
                                "categoria_id": categoria_id,
                                "barrio_nombre": nombre_barrio_filtro,
                                "categoria_nombre": nombre_cat_filtro,
                                "solo_urgentes": False,
                                "etiqueta_filtro": et_alt,
                            },
                        },
                    )

            # Si combino barrio + categoria sin urgencias y dio 0, ofrecer todos los del barrio si existen
            if barrio_id is not None and categoria_id is not None and not solo_urgentes:
                alt_barrio = await self.uow.reclamos.listar_candidatos_para_ruta(
                    barrio_id=barrio_id,
                    solo_urgentes=False,
                )
                alt_barrio_geo = [
                    r for r in alt_barrio if r.latitud is not None and r.longitud is not None
                ]
                if alt_barrio_geo:
                    return RespuestaEspecialista(
                        nombre_agente=self.NOMBRE_AGENTE,
                        mensaje_texto=(
                            f"Jefe, en *{nombre_barrio_filtro or 'ese barrio'}* no quedan casos de *{nombre_cat_filtro or 'esa categoría'}*, "
                            f"pero sí hay *{len(alt_barrio_geo)} caso(s)* de otras categorías. ¿Armamos la ruta del barrio?"
                        ),
                        herramientas_usadas=["calcular_ruta_diaria", "buscar_alternativa_ruta"],
                        datos_interactivos={
                            "tipo": "propuesta_ruta_recomendada",
                            "propuesta": {
                                "tipo_consulta": "barrio_alternativo",
                                "barrio_id": barrio_id,
                                "categoria_id": None,
                                "barrio_nombre": nombre_barrio_filtro,
                                "solo_urgentes": False,
                                "etiqueta_filtro": f"Barrio: {nombre_barrio_filtro}",
                            },
                        },
                    )

            if zona_desc:
                et_urg = " urgentes" if solo_urgentes else ""
                msg_vacio = f"Jefe, no hay reclamos{et_urg} pendientes geolocalizados {zona_desc} en este momento."
            else:
                msg_vacio = (
                    f"Jefe, no hay reclamos pendientes geolocalizados partiendo desde {plan.origen_direccion}."
                )
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto=msg_vacio,
                herramientas_usadas=["calcular_ruta_diaria"],
            )

        async with self.uow:
            sesion_actual = await self.uow.mensajeria.obtener_o_crear_sesion(
                sesion_wa.identificador_telefono, sesion_wa.canal
            )
            sesion_actual.ultimo_plan_ruta_id = plan.id
            await self.uow.confirmar()

        coords_paradas: list[tuple[float, float]] = []
        paradas_payload: list[dict[str, Any]] = []
        lineas = [
            f"*Ruta recomendada (#{plan.id})*\n"
            f"Desde: {plan.origen_direccion}\n"
            f"{len(plan.paradas)} paradas · {float(plan.distancia_total_estimada_km):.2f} km estimados\n"
        ]
        for parada in plan.paradas:
            r = parada.reclamo
            icono = "🔴" if r.requiere_respuesta_inmediata else "🟡"
            urgente_tag = " · Rta. Inmediata" if r.requiere_respuesta_inmediata else ""
            barrio = r.barrio.nombre if r.barrio else "Sin barrio"
            direccion_txt = f"{r.calle} {r.altura}".strip()
            link: str | None = None
            if r.latitud is not None and r.longitud is not None:
                coords_paradas.append((r.latitud, r.longitud))
                link = construir_enlace_google_maps(r.latitud, r.longitud)

            lineas.append(
                f"{icono} *{parada.orden_parada}.* `{r.numero_contacto_sac}` — *{r.categoria_problema.nombre}*{urgente_tag}\n"
                f"   {direccion_txt} ({barrio}) · +{float(parada.distancia_desde_anterior_km):.2f} km"
            )
            paradas_payload.append(
                {
                    "orden_parada": parada.orden_parada,
                    "reclamo_id": parada.reclamo_id,
                    "numero_contacto_sac": r.numero_contacto_sac,
                    "categoria_nombre": r.categoria_problema.nombre,
                    "barrio_nombre": barrio,
                    "direccion": direccion_txt,
                    "distancia_desde_anterior_km": float(parada.distancia_desde_anterior_km),
                    "requiere_respuesta_inmediata": r.requiere_respuesta_inmediata,
                    "aceptada_por_jefe": parada.aceptada_por_jefe,
                    "enlace_google_maps": link,
                }
            )

        url_ruta_completa = construir_enlace_ruta_completa_google_maps(
            plan.origen_latitud,
            plan.origen_longitud,
            coords_paradas,
        )

        if sin_coords:
            lineas.append(
                f"\nAtencion: {len(sin_coords)} caso(s) sin coordenadas ({', '.join(sin_coords[:5])})."
            )

        puntos_ref = list(coords_paradas)
        if origen_latitud is not None and origen_longitud is not None:
            puntos_ref.insert(0, (float(origen_latitud), float(origen_longitud)))
        en_proceso_cercanos = await self.servicio_rutas.buscar_en_proceso_cercanos(
            puntos_ref, radio_km=0.5, maximo=3
        )
        if en_proceso_cercanos:
            sacs_cerc = ", ".join(f"`{c['numero_contacto_sac']}`" for c in en_proceso_cercanos)
            lineas.append(
                f"\nJefe, tiene {len(en_proceso_cercanos)} caso(s) *En proceso* a menos de 500 m de este recorrido ({sacs_cerc})."
            )

        if url_ruta_completa:
            lineas.append(
                f"\nRecorrido completo en Google Maps:\n{url_ruta_completa}"
            )

        lineas.append(
            "\nJefe, dígame qué paradas toman para pasarlas a *En proceso*."
        )
        datos_interactivos = {
            "tipo": "tarjetas_ruta",
            "plan_id": plan.id,
            "origen_direccion": plan.origen_direccion,
            "distancia_total_km": float(plan.distancia_total_estimada_km),
            "enlace_ruta_completa_maps": url_ruta_completa or None,
            "reclamos_sin_coordenadas": sin_coords,
            "paradas": paradas_payload,
            "en_proceso_cercanos": en_proceso_cercanos,
            "filtro_aplicado": etiqueta_filtro or "Ruta general",
            "estrategia_utilizada": plan.estrategia_utilizada,
            "flujo_ruta": None,
            "foco_consulta": {
                "barrio_id": barrio_id,
                "categoria_id": categoria_id,
                "solo_urgentes": solo_urgentes,
            },
        }
        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_AGENTE,
            mensaje_texto="\n".join(lineas),
            herramientas_usadas=["calcular_ruta_diaria"],
            datos_interactivos=datos_interactivos,
        )

    async def tomar_casos(
        self,
        sesion_wa: SesionWhatsApp,
        numeros_orden_o_sac: list[str],
        numero_contacto_sac: str | None = None,
    ) -> RespuestaEspecialista:
        plan_id = sesion_wa.ultimo_plan_ruta_id
        if plan_id is None:
            ultimo = await self.uow.rutas.obtener_ultimo_plan()
            plan_id = ultimo.id if ultimo else None

        if plan_id is None:
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto="Jefe, todavía no generamos la ruta de hoy. ¿La armamos ahora?",
                herramientas_usadas=[],
            )

        claves = list(numeros_orden_o_sac)
        if numero_contacto_sac and numero_contacto_sac not in claves:
            claves.append(numero_contacto_sac)

        if any(c.upper() == "TODOS" for c in claves):
            plan = await self.uow.rutas.obtener_por_id(plan_id)
            claves = [str(p.orden_parada) for p in plan.paradas] if plan else []

        if not claves:
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto="Jefe, indíqueme qué paradas o N° de caso toman.",
                herramientas_usadas=[],
            )

        ids_tomados = await self.servicio_rutas.tomar_casos_de_ruta(
            plan_ruta_id=plan_id,
            numeros_orden_o_sac=claves,
            origen_cambio="agente_whatsapp",
        )
        if not ids_tomados:
            return RespuestaEspecialista(
                nombre_agente=self.NOMBRE_AGENTE,
                mensaje_texto="Jefe, no encontré esas paradas en la ruta actual. ¿Me confirma los números?",
                herramientas_usadas=["marcar_reclamos_en_proceso"],
            )

        reclamos_tomados: list[dict[str, Any]] = []
        for rid in ids_tomados:
            reclamo = await self.uow.reclamos.obtener_por_id(rid)
            if reclamo is not None:
                reclamos_tomados.append(
                    {
                        "id": reclamo.id,
                        "numero_contacto_sac": reclamo.numero_contacto_sac,
                        "categoria": reclamo.categoria_problema.nombre,
                        "peso_prioridad": reclamo.categoria_problema.peso_prioridad,
                        "guia_protocolo": reclamo.categoria_problema.guia_protocolo,
                    }
                )

        recordatorio_linea = ""
        if reclamos_tomados:
            prioritario = max(reclamos_tomados, key=lambda x: x["peso_prioridad"])
            recordatorio = self._obtener_recordatorio_protocolo(
                prioritario["categoria"], prioritario["guia_protocolo"]
            )
            recordatorio_linea = f"\nRecordatorio: {recordatorio}"

        if len(reclamos_tomados) == 1:
            r0 = reclamos_tomados[0]
            mensaje_texto = (
                f"Listo, jefe. Pasé el caso `{r0['numero_contacto_sac']}` ({r0['categoria']}) a *En proceso*.{recordatorio_linea}"
            )
        else:
            sacs_txt = ", ".join(f"`{r['numero_contacto_sac']}`" for r in reclamos_tomados)
            detalle_sacs = f" ({sacs_txt})" if sacs_txt else ""
            mensaje_texto = (
                f"Listo, jefe. Pasé *{len(ids_tomados)} caso(s)*{detalle_sacs} a *En proceso*.{recordatorio_linea}"
            )

        return RespuestaEspecialista(
            nombre_agente=self.NOMBRE_AGENTE,
            mensaje_texto=mensaje_texto,
            herramientas_usadas=["marcar_reclamos_en_proceso"],
            datos_interactivos={
                "tipo": "actualizacion_paradas_tomadas",
                "plan_id": plan_id,
                "ids_reclamos": ids_tomados,
                "numeros_sac": [r["numero_contacto_sac"] for r in reclamos_tomados],
                "caso_activo_id": reclamos_tomados[0]["id"] if len(reclamos_tomados) == 1 else None,
                "caso_activo_sac": (
                    reclamos_tomados[0]["numero_contacto_sac"] if len(reclamos_tomados) == 1 else None
                ),
            },
        )

    @staticmethod
    def _obtener_recordatorio_protocolo(categoria_nombre: str, guia_protocolo: str) -> str:
        norm = normalizar_texto_clave(categoria_nombre)
        if "razas peligrosas" in norm:
            return "Verifique bozal, correa y cerco seguro; si hay riesgo, labre acta de intimación."
        if "animal herido" in norm:
            return "Asegure el perímetro y evalúe traslado veterinario urgente."
        if "maltrato" in norm:
            return "Constate agua, sombra, alimento y estado físico; documente según Ley 14.346."
        if "mordedor" in norm or "agresion" in norm:
            return "Solicite libreta antirrábica del propietario y notifique observación antirrábica."
        if "abandono" in norm:
            return "Verifique si hay animales sin resguardo y registre testigos en la cuadra."
        if "venta ilegal" in norm:
            return "Constate especies expuestas y dé intervención a inspectores o fauna si corresponde."
        return (guia_protocolo or "Documente lo constatado en el lugar.").split(".")[0].strip() + "."
