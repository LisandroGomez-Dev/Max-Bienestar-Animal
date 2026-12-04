from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from app.aplicacion.servicios.servicio_configuracion import ServicioConfiguracion
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy


NOMBRES_MESES_ES = {
    1: "Ene",
    2: "Feb",
    3: "Mar",
    4: "Abr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Ago",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dic",
}


class ServicioConsultasMetricas:
    """Servicio CQRS de lectura analitica disenado segun las 5 Notas de Dashboard Senior."""

    def __init__(self, uow: UnidadDeTrabajoSQLAlchemy) -> None:
        self.uow = uow

    async def obtener_resumen_ejecutivo_dashboard(
        self,
        fecha_desde: datetime | None = None,
        fecha_hasta: datetime | None = None,
        categoria_id: int | None = None,
        barrio_id: int | None = None,
        estado_sac: str | None = None,
    ) -> dict[str, Any]:
        ahora = datetime.now(timezone.utc)
        hasta = self._asegurar_utc(fecha_hasta) or ahora
        desde = self._asegurar_utc(fecha_desde) or (hasta - timedelta(days=30))

        duracion = max(hasta - desde, timedelta(days=1))
        prev_hasta = desde - timedelta(seconds=1)
        prev_desde = prev_hasta - duracion

        servicio_cfg = ServicioConfiguracion(self.uow)
        meta_pct = await servicio_cfg.obtener_meta_resolucion_pct()

        inicio_6_meses = (
            hasta.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            - timedelta(days=155)
        ).replace(day=1)
        ventana_inicio = min(prev_desde, inicio_6_meses)

        estado_sac_norm = estado_sac if estado_sac in {"enviados_sac", "pendientes_sac"} else None
        todos = await self.uow.metricas.listar_resumen_reclamos_periodo(
            fecha_desde=ventana_inicio,
            fecha_hasta=hasta,
            categoria_id=categoria_id,
            barrio_id=barrio_id,
            estado_sac=estado_sac_norm,
        )
        ultimos_enviados_sac = await self.uow.metricas.listar_ultimos_enviados_sac(
            categoria_id=categoria_id,
            barrio_id=barrio_id,
            limite=10,
        )

        actuales: list[dict[str, Any]] = []
        anteriores: list[dict[str, Any]] = []
        historicos_6m: list[dict[str, Any]] = []
        ids_sol_set: set[int] = set()

        for r in todos:
            dt = self._asegurar_utc(r["fecha_hora_contacto"])
            if dt is None:
                continue
            if desde <= dt <= hasta:
                actuales.append(r)
                if r["estado_codigo"] == "solucionado":
                    ids_sol_set.add(r["id"])
            elif prev_desde <= dt <= prev_hasta:
                anteriores.append(r)
                if r["estado_codigo"] == "solucionado":
                    ids_sol_set.add(r["id"])
            if inicio_6_meses <= dt <= hasta:
                historicos_6m.append(r)

        cierres_map = await self.uow.metricas.listar_cierres_por_reclamos(list(ids_sol_set))

        resumen_actual = self._calcular_agregados_periodo(actuales, cierres_map)
        resumen_anterior = self._calcular_agregados_periodo(anteriores, cierres_map)

        serie_mensual = self._construir_serie_mensual(historicos_6m, meta_pct)
        desglose_categorias = self._construir_desglose_categorias(actuales)
        top_barrios = self._construir_top_barrios(actuales)
        resumen_gestion_sac = self._construir_resumen_gestion_sac(
            actuales=actuales,
            ultimos_enviados=ultimos_enviados_sac,
        )

        tasa_actual = resumen_actual["tasa_resolucion_pct"]
        en_meta = tasa_actual >= meta_pct
        delta_tasa = round(tasa_actual - resumen_anterior["tasa_resolucion_pct"], 1)

        titulo_conclusivo, texto_resumen = self._generar_narrativa_ejecutiva(
            resumen_actual=resumen_actual,
            resumen_anterior=resumen_anterior,
            serie_mensual=serie_mensual,
            top_barrios=top_barrios,
            meta_pct=meta_pct,
        )

        return {
            "periodo": {
                "desde": desde.isoformat(),
                "hasta": hasta.isoformat(),
            },
            "estado_sac": estado_sac_norm or "todos",
            "meta_resolucion_mensual_pct": meta_pct,
            "kpi_principal": {
                "titulo": "Tasa de Resolucion del Periodo",
                "valor_pct": tasa_actual,
                "delta_vs_anterior_pts": delta_tasa,
                "en_meta": en_meta,
                "etiqueta_estado": "En meta" if en_meta else "Bajo meta",
            },
            "kpis_secundarios": {
                "total": resumen_actual["total"],
                "delta_total_pct": self._variacion_pct(
                    resumen_actual["total"], resumen_anterior["total"]
                ),
                "pendientes": resumen_actual["pendientes"],
                "delta_pendientes_pct": self._variacion_pct(
                    resumen_actual["pendientes"], resumen_anterior["pendientes"]
                ),
                "en_proceso": resumen_actual["en_proceso"],
                "en_revision": resumen_actual["en_revision"],
                "solucionados": resumen_actual["solucionados"],
                "delta_solucionados_pct": self._variacion_pct(
                    resumen_actual["solucionados"], resumen_anterior["solucionados"]
                ),
                "urgencias_activas": resumen_actual["urgencias_activas"],
                "listos_para_sac": resumen_actual["listos_para_sac"],
                "pendientes_envio_sac": resumen_actual["listos_para_sac"],
                "enviados_sac": resumen_actual["enviados_sac"],
                "pct_enviados_sac": resumen_actual["pct_enviados_sac"],
                "sla_promedio_horas": resumen_actual["sla_promedio_horas"],
                "delta_sla_horas": round(
                    resumen_actual["sla_promedio_horas"]
                    - resumen_anterior["sla_promedio_horas"],
                    1,
                ),
            },
            "evolucion_mensual": {
                "pregunta": "¿En que meses crecio la demanda o vario la capacidad de respuesta?",
                "titulo_conclusivo": titulo_conclusivo,
                "resumen_ejecutivo": texto_resumen,
                "meses": serie_mensual,
            },
            "por_categoria": {
                "pregunta": "¿Que tipo de problema concentra mayor volumen?",
                "items": desglose_categorias,
            },
            "top_barrios_pendientes": {
                "pregunta": "¿Que barrios concentran mas reclamos activos?",
                "items": top_barrios,
            },
            "resumen_gestion_sac": resumen_gestion_sac,
        }

    async def comparar_rangos_meses(
        self,
        periodo_a_desde: datetime,
        periodo_a_hasta: datetime,
        periodo_b_desde: datetime,
        periodo_b_hasta: datetime,
        categoria_id: int | None = None,
        barrio_id: int | None = None,
    ) -> dict[str, Any]:
        a_desde = self._asegurar_utc(periodo_a_desde)
        a_hasta = self._asegurar_utc(periodo_a_hasta)
        b_desde = self._asegurar_utc(periodo_b_desde)
        b_hasta = self._asegurar_utc(periodo_b_hasta)
        assert a_desde and a_hasta and b_desde and b_hasta

        todos = await self.uow.metricas.listar_resumen_reclamos_periodo(
            fecha_desde=min(a_desde, b_desde),
            fecha_hasta=max(a_hasta, b_hasta),
            categoria_id=categoria_id,
            barrio_id=barrio_id,
        )
        reclamos_a: list[dict[str, Any]] = []
        reclamos_b: list[dict[str, Any]] = []
        ids_sol_set: set[int] = set()
        for r in todos:
            dt = self._asegurar_utc(r["fecha_hora_contacto"])
            if dt is None:
                continue
            en_a = a_desde <= dt <= a_hasta
            en_b = b_desde <= dt <= b_hasta
            if en_a:
                reclamos_a.append(r)
            if en_b:
                reclamos_b.append(r)
            if (en_a or en_b) and r["estado_codigo"] == "solucionado":
                ids_sol_set.add(r["id"])

        cierres_map = await self.uow.metricas.listar_cierres_por_reclamos(list(ids_sol_set))
        res_a = self._calcular_agregados_periodo(reclamos_a, cierres_map)
        res_b = self._calcular_agregados_periodo(reclamos_b, cierres_map)

        return {
            "periodo_a": res_a,
            "periodo_b": res_b,
            "diferencias": {
                "variacion_total_pct": self._variacion_pct(res_b["total"], res_a["total"]),
                "variacion_solucionados_pct": self._variacion_pct(
                    res_b["solucionados"], res_a["solucionados"]
                ),
                "diferencia_tasa_resolucion_pts": round(
                    res_b["tasa_resolucion_pct"] - res_a["tasa_resolucion_pct"], 1
                ),
                "diferencia_sla_horas": round(
                    res_b["sla_promedio_horas"] - res_a["sla_promedio_horas"], 1
                ),
                "diferencia_reiterados": res_b["total_reiterados"] - res_a["total_reiterados"],
            },
        }

    async def obtener_puntos_mapa(
        self,
        codigo_estado: str | None = None,
        categoria_id: int | None = None,
    ) -> dict[str, Any]:
        servicio_cfg = ServicioConfiguracion(self.uow)
        base_op = await servicio_cfg.obtener_base_operativa()
        puntos = await self.uow.metricas.listar_puntos_mapa(
            codigo_estado=codigo_estado,
            categoria_id=categoria_id,
            limite=500,
        )

        return {
            "base_operativa": {
                "direccion": base_op.direccion,
                "latitud": base_op.latitud,
                "longitud": base_op.longitud,
            },
            "puntos": puntos,
        }

    def _calcular_agregados_periodo(
        self,
        reclamos: list[dict[str, Any]],
        cierres_por_reclamo: dict[int, datetime],
    ) -> dict[str, Any]:
        total = len(reclamos)
        pendientes = sum(1 for r in reclamos if r["estado_codigo"] == "pendiente")
        en_proceso = sum(1 for r in reclamos if r["estado_codigo"] == "en_proceso")
        en_revision = sum(1 for r in reclamos if r["estado_codigo"] == "en_revision")
        solucionados = sum(1 for r in reclamos if r["estado_codigo"] == "solucionado")
        urgencias_activas = sum(
            1
            for r in reclamos
            if r["requiere_respuesta_inmediata"]
            and r["estado_codigo"] in {"pendiente", "en_proceso"}
        )
        listos_para_sac = sum(
            1
            for r in reclamos
            if r["estado_codigo"] in {"solucionado", "en_revision"}
            and r["enviado_a_sac_en"] is None
        )
        enviados_sac = sum(1 for r in reclamos if r["enviado_a_sac_en"] is not None)
        universo_sac = enviados_sac + listos_para_sac
        pct_enviados_sac = round((enviados_sac / universo_sac) * 100.0, 1) if universo_sac > 0 else 0.0
        total_reiterados = sum(r["cantidad_reiterados"] for r in reclamos)
        tasa_resolucion = round((solucionados / total) * 100.0, 1) if total > 0 else 0.0
        sla_horas = self._calcular_sla_promedio_horas(reclamos, cierres_por_reclamo)

        return {
            "total": total,
            "pendientes": pendientes,
            "en_proceso": en_proceso,
            "en_revision": en_revision,
            "solucionados": solucionados,
            "urgencias_activas": urgencias_activas,
            "listos_para_sac": listos_para_sac,
            "enviados_sac": enviados_sac,
            "pct_enviados_sac": pct_enviados_sac,
            "total_reiterados": total_reiterados,
            "tasa_resolucion_pct": tasa_resolucion,
            "sla_promedio_horas": sla_horas,
        }

    @staticmethod
    def _calcular_sla_promedio_horas(
        reclamos: list[dict[str, Any]],
        cierres_por_reclamo: dict[int, datetime],
    ) -> float:
        demoras: list[float] = []
        for r in reclamos:
            if r["estado_codigo"] != "solucionado":
                continue
            fecha_cierre = cierres_por_reclamo.get(r["id"]) or r["actualizado_en"]
            inicio = r["fecha_hora_contacto"]
            if fecha_cierre.tzinfo is None:
                fecha_cierre = fecha_cierre.replace(tzinfo=timezone.utc)
            if inicio.tzinfo is None:
                inicio = inicio.replace(tzinfo=timezone.utc)
            horas = (fecha_cierre - inicio).total_seconds() / 3600.0
            if horas >= 0:
                demoras.append(horas)
        if not demoras:
            return 0.0
        return round(sum(demoras) / len(demoras), 1)

    @staticmethod
    def _construir_serie_mensual(
        reclamos: list[dict[str, Any]],
        meta_pct: int,
    ) -> list[dict[str, Any]]:
        agrupado: dict[str, dict[str, Any]] = {}
        for r in reclamos:
            dt = r["fecha_hora_contacto"]
            clave = f"{dt.year:04d}-{dt.month:02d}"
            if clave not in agrupado:
                agrupado[clave] = {
                    "periodo": clave,
                    "etiqueta": f"{NOMBRES_MESES_ES[dt.month]} {str(dt.year)[2:]}",
                    "total": 0,
                    "solucionados": 0,
                    "pendientes": 0,
                    "en_proceso": 0,
                }
            agrupado[clave]["total"] += 1
            cod = r["estado_codigo"]
            if cod == "solucionado":
                agrupado[clave]["solucionados"] += 1
            elif cod == "pendiente":
                agrupado[clave]["pendientes"] += 1
            elif cod == "en_proceso":
                agrupado[clave]["en_proceso"] += 1
            elif cod == "en_revision":
                agrupado[clave].setdefault("en_revision", 0)
                agrupado[clave]["en_revision"] += 1

        meses = [agrupado[k] for k in sorted(agrupado.keys())][-6:]
        max_total = max((m["total"] for m in meses), default=0)

        for m in meses:
            tasa = round((m["solucionados"] / m["total"]) * 100.0, 1) if m["total"] > 0 else 0.0
            m["tasa_resolucion_pct"] = tasa
            m["cumple_meta"] = tasa >= meta_pct
            m["es_mes_destacado"] = m["total"] == max_total and max_total > 0
        return meses

    @staticmethod
    def _construir_desglose_categorias(reclamos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        conteo: dict[str, int] = defaultdict(int)
        for r in reclamos:
            conteo[r["categoria_nombre"]] += 1
        ordenado = sorted(conteo.items(), key=lambda x: x[1], reverse=True)
        total = len(reclamos) or 1
        return [
            {
                "nombre": nombre,
                "cantidad": cant,
                "porcentaje": round((cant / total) * 100.0, 1),
                "es_principal": idx == 0,
            }
            for idx, (nombre, cant) in enumerate(ordenado)
        ]

    @staticmethod
    def _construir_top_barrios(reclamos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        activos_por_barrio: dict[str, int] = defaultdict(int)
        totales_por_barrio: dict[str, int] = defaultdict(int)
        for r in reclamos:
            nombre = r["barrio_nombre"] or "SIN BARRIO"
            totales_por_barrio[nombre] += 1
            if r["estado_codigo"] in {"pendiente", "en_proceso"}:
                activos_por_barrio[nombre] += 1

        ordenado = sorted(
            totales_por_barrio.items(),
            key=lambda x: (activos_por_barrio[x[0]], x[1]),
            reverse=True,
        )[:8]
        return [
            {
                "barrio": nombre,
                "activos": activos_por_barrio[nombre],
                "total": total,
                "es_critico": idx == 0 and activos_por_barrio[nombre] > 0,
            }
            for idx, (nombre, total) in enumerate(ordenado)
        ]

    @staticmethod
    def _construir_resumen_gestion_sac(
        actuales: list[dict[str, Any]],
        ultimos_enviados: list[dict[str, Any]],
    ) -> dict[str, Any]:
        por_barrio: dict[str, dict[str, Any]] = {}
        por_categoria: dict[str, dict[str, Any]] = {}

        for r in actuales:
            cod = r["estado_codigo"]
            enviado = r["enviado_a_sac_en"] is not None
            pendiente_sac = (cod in {"solucionado", "en_revision"}) and not enviado

            barrio = r["barrio_nombre"] or "SIN BARRIO"
            b = por_barrio.setdefault(
                barrio,
                {"barrio": barrio, "enviados_sac": 0, "pendientes_sac": 0, "en_revision": 0, "solucionados": 0},
            )
            cat = r["categoria_nombre"]
            c = por_categoria.setdefault(
                cat,
                {"categoria": cat, "enviados_sac": 0, "pendientes_sac": 0, "en_revision": 0, "solucionados": 0},
            )

            for bucket in (b, c):
                if enviado:
                    bucket["enviados_sac"] += 1
                if pendiente_sac:
                    bucket["pendientes_sac"] += 1
                if cod == "en_revision":
                    bucket["en_revision"] += 1
                if cod == "solucionado":
                    bucket["solucionados"] += 1

        avance_barrio = sorted(
            por_barrio.values(),
            key=lambda x: (x["enviados_sac"] + x["pendientes_sac"], x["solucionados"]),
            reverse=True,
        )[:8]
        avance_categoria = sorted(
            por_categoria.values(),
            key=lambda x: (x["enviados_sac"] + x["pendientes_sac"], x["solucionados"]),
            reverse=True,
        )[:6]

        return {
            "ultimos_enviados": ultimos_enviados,
            "avance_por_barrio": avance_barrio,
            "avance_por_categoria": avance_categoria,
        }

    @staticmethod
    def _generar_narrativa_ejecutiva(
        resumen_actual: dict[str, Any],
        resumen_anterior: dict[str, Any],
        serie_mensual: list[dict[str, Any]],
        top_barrios: list[dict[str, Any]],
        meta_pct: int,
    ) -> tuple[str, str]:
        if not serie_mensual:
            return (
                "Sin movimientos registrados en el historico reciente",
                "Importa un lote desde el SAC o carga un reclamo manual para comenzar a visualizar tendencias.",
            )

        mes_pico = max(serie_mensual, key=lambda m: m["total"])
        tasa = resumen_actual["tasa_resolucion_pct"]
        titulo = (
            f"Resolucion en {tasa}% ({'en meta' if tasa >= meta_pct else f'meta {meta_pct}%'}) · "
            f"Pico de demanda en {mes_pico['etiqueta']}"
        )
        barrio_foco = top_barrios[0]["barrio"] if top_barrios else "Sin zona critica"
        texto = (
            f"Se registraron {resumen_actual['total']} reclamos en el periodo "
            f"(vs. {resumen_anterior['total']} del periodo previo), con {resumen_actual['solucionados']} "
            f"solucionados y {resumen_actual['pendientes']} pendientes. "
            f"La mayor concentracion operativa actual se ubica en {barrio_foco}."
        )
        return titulo, texto

    @staticmethod
    def _variacion_pct(actual: int | float, anterior: int | float) -> float:
        if anterior == 0:
            return 100.0 if actual > 0 else 0.0
        return round(((actual - anterior) / anterior) * 100.0, 1)

    @staticmethod
    def _asegurar_utc(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
