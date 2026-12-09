from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select

from app.aplicacion.servicios.servicio_configuracion import ServicioConfiguracion
from app.dominio.maquina_estados import CodigoEstadoReclamo, MaquinaDeEstadosReclamo
from app.dominio.modelos.catalogos import EstadoReclamo
from app.dominio.modelos.operacion_campo import ParadaRuta, PlanRuta, VisitaCampo
from app.dominio.modelos.reclamo import Reclamo
from app.dominio.puertos.puerto_rutas import (
    EstrategiaOptimizacionRuta,
    PuntoGeograficoOrigen,
    ReclamoCandidatoRuta,
)
from app.infraestructura.estrategias.estrategia_rutas_postgis import (
    EstrategiaVecinoMasCercanoDosOpt,
    calcular_distancia_haversine_km,
    construir_enlace_google_maps,
)
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.nucleo.cache_memoria import invalidar_prefijo_cache
from app.nucleo.excepciones import ErrorRecursoNoEncontrado


class ServicioRutas:
    """Orquesta la generacion deterministica de rutas desde Base Operativa o GPS en vivo."""

    def __init__(
        self,
        uow: UnidadDeTrabajoSQLAlchemy,
        estrategia_ruta: EstrategiaOptimizacionRuta | None = None,
    ) -> None:
        self.uow = uow
        self.estrategia_ruta = estrategia_ruta or EstrategiaVecinoMasCercanoDosOpt()

    async def generar_plan_ruta_diario(
        self,
        maximo_paradas: int = 8,
        origen_latitud: float | None = None,
        origen_longitud: float | None = None,
        origen_direccion: str | None = None,
        incluir_en_proceso: bool = False,
        barrio_id: int | None = None,
        categoria_id: int | None = None,
        solo_urgentes: bool = False,
        modo_cercania_estricta: bool | None = None,
    ) -> tuple[PlanRuta, list[str]]:
        servicio_cfg = ServicioConfiguracion(self.uow)
        if origen_latitud is not None and origen_longitud is not None:
            origen = PuntoGeograficoOrigen(
                direccion=origen_direccion or "Ubicacion actual compartida por el jefe",
                latitud=float(origen_latitud),
                longitud=float(origen_longitud),
            )
        else:
            origen = await servicio_cfg.obtener_base_operativa()

        reclamos = await self.uow.reclamos.listar_candidatos_para_ruta(
            incluir_en_proceso=incluir_en_proceso,
            barrio_id=barrio_id,
            categoria_id=categoria_id,
            solo_urgentes=solo_urgentes,
        )
        ahora = datetime.now(timezone.utc)
        candidatos: list[ReclamoCandidatoRuta] = []

        for r in reclamos:
            fecha_ref = r.fecha_hora_contacto
            if fecha_ref.tzinfo is None:
                fecha_ref = fecha_ref.replace(tzinfo=timezone.utc)
            horas_antiguedad = max(0.0, (ahora - fecha_ref).total_seconds() / 3600.0)
            candidatos.append(
                ReclamoCandidatoRuta(
                    reclamo_id=r.id,
                    numero_contacto_sac=r.numero_contacto_sac,
                    categoria_nombre=r.categoria_problema.nombre,
                    peso_prioridad_categoria=r.categoria_problema.peso_prioridad,
                    barrio_nombre=r.barrio.nombre if r.barrio else "SIN BARRIO",
                    calle=r.calle,
                    altura=r.altura,
                    latitud=r.latitud,
                    longitud=r.longitud,
                    precision_ubicacion=r.precision_ubicacion,
                    requiere_respuesta_inmediata=r.requiere_respuesta_inmediata,
                    cantidad_reiterados=r.cantidad_reiterados,
                    horas_antiguedad=horas_antiguedad,
                )
            )

        cercania_estricta = (
            modo_cercania_estricta if modo_cercania_estricta is not None else (barrio_id is not None)
        )
        resultado = self.estrategia_ruta.calcular_ruta(
            origen=origen,
            candidatos=candidatos,
            maximo_paradas=maximo_paradas,
            modo_cercania_estricta=cercania_estricta,
        )

        async with self.uow:
            plan = PlanRuta(
                fecha_planificada=ahora.date(),
                origen_direccion=resultado.origen.direccion,
                origen_latitud=resultado.origen.latitud,
                origen_longitud=resultado.origen.longitud,
                distancia_total_estimada_km=Decimal(str(resultado.distancia_total_km)),
                estrategia_utilizada=resultado.estrategia_utilizada,
            )
            for parada in resultado.paradas:
                plan.paradas.append(
                    ParadaRuta(
                        reclamo_id=parada.reclamo_id,
                        orden_parada=parada.orden_parada,
                        distancia_desde_anterior_km=Decimal(
                            str(parada.distancia_desde_anterior_km)
                        ),
                        puntaje_prioridad=Decimal(str(parada.puntaje_prioridad)),
                        aceptada_por_jefe=False,
                    )
                )
            await self.uow.rutas.crear_plan(plan)
            await self.uow.confirmar()
            await self.uow.sesion.refresh(plan)
            return plan, resultado.reclamos_sin_coordenadas

    async def obtener_resumen_pendientes_ruta(self) -> dict[str, int]:
        reclamos = await self.uow.reclamos.listar_candidatos_para_ruta()
        barrios = {r.barrio_id for r in reclamos if r.barrio_id is not None}
        categorias = {r.categoria_problema_id for r in reclamos}
        urgentes = [r for r in reclamos if r.requiere_respuesta_inmediata]
        barrios_urg = {r.barrio_id for r in urgentes if r.barrio_id is not None}
        categorias_urg = {r.categoria_problema_id for r in urgentes}
        return {
            "total_pendientes": len(reclamos),
            "total_urgentes": len(urgentes),
            "cantidad_barrios": len(barrios),
            "cantidad_categorias": len(categorias),
            "cantidad_barrios_urgentes": len(barrios_urg),
            "cantidad_categorias_urgentes": len(categorias_urg),
        }

    @staticmethod
    def _calcular_puntaje_barrio_5_factores(
        total_casos: int,
        urgentes: int,
        sla_en_riesgo: int,
        reiterados_altos: int,
        distancia_km: float,
    ) -> float:
        """Puntaje operativo unificado de 5 factores para recomendar zona diaria y selector de barrios."""
        return round(
            (min(total_casos, 8) * 3.0)
            + (urgentes * 5.0)
            + (sla_en_riesgo * 2.5)
            + (reiterados_altos * 1.5)
            - (distancia_km * 0.6),
            2,
        )

    async def analizar_barrios_para_ruta(
        self,
        categoria_id: int | None = None,
        solo_urgentes: bool = False,
        origen_latitud: float | None = None,
        origen_longitud: float | None = None,
    ) -> list[dict[str, Any]]:
        if origen_latitud is not None and origen_longitud is not None:
            orig_lat, orig_lng = float(origen_latitud), float(origen_longitud)
        else:
            base = await ServicioConfiguracion(self.uow).obtener_base_operativa()
            orig_lat, orig_lng = base.latitud, base.longitud

        reclamos = await self.uow.reclamos.listar_candidatos_para_ruta(
            categoria_id=categoria_id,
            solo_urgentes=solo_urgentes,
        )
        ahora = datetime.now(timezone.utc)
        agrupado: dict[int, dict[str, Any]] = {}
        for r in reclamos:
            if r.barrio_id is None or r.barrio is None:
                continue
            fecha_ref = r.fecha_hora_contacto
            if fecha_ref.tzinfo is None:
                fecha_ref = fecha_ref.replace(tzinfo=timezone.utc)
            horas_antiguedad = max(0.0, (ahora - fecha_ref).total_seconds() / 3600.0)

            item = agrupado.get(r.barrio_id)
            if item is None:
                item = {
                    "barrio_id": r.barrio_id,
                    "barrio_nombre": r.barrio.nombre,
                    "total_casos": 0,
                    "urgentes": 0,
                    "con_coordenadas": 0,
                    "sla_en_riesgo": 0,
                    "reiterados_altos": 0,
                    "_coords": [],
                }
                agrupado[r.barrio_id] = item
            item["total_casos"] += 1
            if r.requiere_respuesta_inmediata:
                item["urgentes"] += 1
                if horas_antiguedad >= 18.0:
                    item["sla_en_riesgo"] += 1
            if r.cantidad_reiterados >= 2:
                item["reiterados_altos"] += 1
            if r.latitud is not None and r.longitud is not None:
                item["con_coordenadas"] += 1
                item["_coords"].append((r.latitud, r.longitud))

        salida: list[dict[str, Any]] = []
        for item in agrupado.values():
            coords = item.pop("_coords")
            sla_riesgo = item.pop("sla_en_riesgo")
            reit_altos = item.pop("reiterados_altos")
            if coords:
                lat_prom = sum(c[0] for c in coords) / len(coords)
                lng_prom = sum(c[1] for c in coords) / len(coords)
                dist_base = round(
                    calcular_distancia_haversine_km(orig_lat, orig_lng, lat_prom, lng_prom),
                    2,
                )
            else:
                dist_base = 99.9
            item["distancia_desde_base_km"] = dist_base
            item["puntaje_operativo"] = self._calcular_puntaje_barrio_5_factores(
                total_casos=item["total_casos"],
                urgentes=item["urgentes"],
                sla_en_riesgo=sla_riesgo,
                reiterados_altos=reit_altos,
                distancia_km=dist_base,
            )
            item["recomendado"] = False
            salida.append(item)

        if categoria_id is None and not solo_urgentes:
            salida.sort(
                key=lambda b: (
                    -b["puntaje_operativo"],
                    -b["urgentes"],
                    -b["total_casos"],
                    b["distancia_desde_base_km"],
                    b["barrio_nombre"],
                )
            )
        elif solo_urgentes:
            salida.sort(
                key=lambda b: (
                    -b["urgentes"],
                    -b["total_casos"],
                    b["distancia_desde_base_km"],
                    b["barrio_nombre"],
                )
            )
        else:
            salida.sort(
                key=lambda b: (
                    -b["total_casos"],
                    -b["urgentes"],
                    b["distancia_desde_base_km"],
                    b["barrio_nombre"],
                )
            )
        if salida:
            salida[0]["recomendado"] = True
        return salida

    async def analizar_categorias_para_ruta(
        self,
        solo_urgentes: bool = False,
        barrio_id: int | None = None,
    ) -> list[dict[str, Any]]:
        reclamos = await self.uow.reclamos.listar_candidatos_para_ruta(
            solo_urgentes=solo_urgentes,
            barrio_id=barrio_id,
        )
        agrupado: dict[int, dict[str, Any]] = {}
        for r in reclamos:
            cat = r.categoria_problema
            item = agrupado.get(cat.id)
            if item is None:
                item = {
                    "categoria_id": cat.id,
                    "categoria_nombre": cat.nombre,
                    "total_casos": 0,
                    "urgentes": 0,
                    "_barrios": {},
                }
                agrupado[cat.id] = item
            item["total_casos"] += 1
            if r.requiere_respuesta_inmediata:
                item["urgentes"] += 1
            if r.barrio_id is not None and r.barrio is not None:
                b_entry = item["_barrios"].get(r.barrio_id)
                if b_entry is None:
                    b_entry = {
                        "barrio_id": r.barrio_id,
                        "barrio_nombre": r.barrio.nombre,
                        "total": 0,
                        "urgentes": 0,
                    }
                    item["_barrios"][r.barrio_id] = b_entry
                b_entry["total"] += 1
                if r.requiere_respuesta_inmediata:
                    b_entry["urgentes"] += 1

        salida: list[dict[str, Any]] = []
        for item in agrupado.values():
            barrios_map = item.pop("_barrios")
            barrios_ord = sorted(
                barrios_map.values(),
                key=lambda b: (-b["total"], -b["urgentes"], b["barrio_nombre"]),
            )
            item["cantidad_barrios"] = len(barrios_ord)
            item["barrio_top_id"] = barrios_ord[0]["barrio_id"] if barrios_ord else None
            item["barrio_top_nombre"] = barrios_ord[0]["barrio_nombre"] if barrios_ord else None
            item["barrio_top_casos"] = barrios_ord[0]["total"] if barrios_ord else 0
            item["recomendado"] = False
            salida.append(item)

        salida.sort(
            key=lambda c: (
                -c["total_casos"],
                -c["urgentes"],
                c["categoria_nombre"],
            )
        )
        if salida:
            salida[0]["recomendado"] = True
        return salida

    async def obtener_casos_ingresados_hoy(self) -> dict[str, Any]:
        """Devuelve los reclamos ingresados hoy (UTC-3) y el total actual en revision."""
        tz_ar = timezone(timedelta(hours=-3))
        inicio_ar = datetime.now(tz_ar).replace(hour=0, minute=0, second=0, microsecond=0)
        inicio_utc = inicio_ar.astimezone(timezone.utc)

        res_hoy = await self.uow.sesion.execute(
            select(Reclamo)
            .join(EstadoReclamo, Reclamo.estado_reclamo_id == EstadoReclamo.id)
            .where(
                Reclamo.esta_activo.is_(True),
                or_(
                    Reclamo.fecha_hora_contacto >= inicio_utc,
                    Reclamo.creado_en >= inicio_utc,
                ),
                EstadoReclamo.codigo.in_(
                    [
                        CodigoEstadoReclamo.PENDIENTE,
                        CodigoEstadoReclamo.EN_PROCESO,
                    ]
                ),
            )
            .order_by(
                Reclamo.requiere_respuesta_inmediata.desc(),
                Reclamo.fecha_hora_contacto.desc(),
            )
            .limit(30)
        )
        filas_hoy = list(res_hoy.scalars().all())
        _, total_en_revision = await self.uow.reclamos.listar_reclamos(
            codigo_estado=CodigoEstadoReclamo.EN_REVISION,
            limite=1,
        )
        casos_hoy = [
            {
                "id": r.id,
                "numero_contacto_sac": r.numero_contacto_sac,
                "categoria_nombre": r.categoria_problema.nombre,
                "barrio_id": r.barrio_id,
                "barrio_nombre": r.barrio.nombre if r.barrio else "Sin barrio",
                "estado_codigo": r.estado_reclamo.codigo,
                "urgente": r.requiere_respuesta_inmediata,
            }
            for r in filas_hoy
        ]
        return {
            "total_hoy": len(casos_hoy),
            "casos_hoy": casos_hoy,
            "total_en_revision": total_en_revision,
        }

    async def obtener_panorama_operativo_max(self) -> dict[str, Any]:
        """Resumen en vivo de pendientes, concentracion por barrio/categoria y urgencias para Max."""
        base = await ServicioConfiguracion(self.uow).obtener_base_operativa()
        reclamos = await self.uow.reclamos.listar_candidatos_para_ruta()
        _, total_en_proceso = await self.uow.reclamos.listar_reclamos(
            codigo_estado=CodigoEstadoReclamo.EN_PROCESO,
            limite=1,
        )
        info_hoy = await self.obtener_casos_ingresados_hoy()

        por_barrio: dict[int, dict[str, Any]] = {}
        por_categoria: dict[int, dict[str, Any]] = {}
        urgencias = 0

        for r in reclamos:
            if r.requiere_respuesta_inmediata:
                urgencias += 1
            cat = r.categoria_problema
            barrio_nombre = r.barrio.nombre if r.barrio else None

            cat_entry = por_categoria.get(cat.id)
            if cat_entry is None:
                cat_entry = {
                    "categoria_id": cat.id,
                    "categoria_nombre": cat.nombre,
                    "total_casos": 0,
                    "urgentes": 0,
                    "_barrios": {},
                }
                por_categoria[cat.id] = cat_entry
            cat_entry["total_casos"] += 1
            if r.requiere_respuesta_inmediata:
                cat_entry["urgentes"] += 1

            if r.barrio_id is not None and barrio_nombre:
                b_cat = cat_entry["_barrios"].get(r.barrio_id)
                if b_cat is None:
                    b_cat = {
                        "barrio_id": r.barrio_id,
                        "barrio_nombre": barrio_nombre,
                        "total": 0,
                        "urgentes": 0,
                    }
                    cat_entry["_barrios"][r.barrio_id] = b_cat
                b_cat["total"] += 1
                if r.requiere_respuesta_inmediata:
                    b_cat["urgentes"] += 1

                b_entry = por_barrio.get(r.barrio_id)
                if b_entry is None:
                    b_entry = {
                        "barrio_id": r.barrio_id,
                        "barrio_nombre": barrio_nombre,
                        "total_casos": 0,
                        "urgentes": 0,
                        "_coords": [],
                        "_cats": {},
                    }
                    por_barrio[r.barrio_id] = b_entry
                b_entry["total_casos"] += 1
                if r.requiere_respuesta_inmediata:
                    b_entry["urgentes"] += 1
                if r.latitud is not None and r.longitud is not None:
                    b_entry["_coords"].append((r.latitud, r.longitud))

                c_barrio = b_entry["_cats"].get(cat.id)
                if c_barrio is None:
                    c_barrio = {
                        "categoria_id": cat.id,
                        "categoria_nombre": cat.nombre,
                        "total": 0,
                        "urgentes": 0,
                    }
                    b_entry["_cats"][cat.id] = c_barrio
                c_barrio["total"] += 1
                if r.requiere_respuesta_inmediata:
                    c_barrio["urgentes"] += 1

        barrios_lista: list[dict[str, Any]] = []
        for b in por_barrio.values():
            coords = b.pop("_coords")
            cats_map = b.pop("_cats")
            if coords:
                lat_p = sum(c[0] for c in coords) / len(coords)
                lng_p = sum(c[1] for c in coords) / len(coords)
                dist_km = round(
                    calcular_distancia_haversine_km(base.latitud, base.longitud, lat_p, lng_p),
                    2,
                )
            else:
                dist_km = 99.9
            cats_ord = sorted(
                cats_map.values(),
                key=lambda x: (-x["total"], -x["urgentes"], x["categoria_nombre"]),
            )
            cats_urg_ord = sorted(
                (c for c in cats_map.values() if c["urgentes"] > 0),
                key=lambda x: (-x["urgentes"], -x["total"], x["categoria_nombre"]),
            )
            cats_txt = ", ".join(
                f"{x['categoria_nombre']} ({x['total']})" for x in cats_ord[:3]
            )
            barrios_lista.append(
                {
                    "barrio_id": b["barrio_id"],
                    "barrio_nombre": b["barrio_nombre"],
                    "total_casos": b["total_casos"],
                    "urgentes": b["urgentes"],
                    "distancia_km": dist_km,
                    "categoria_top_nombre": cats_ord[0]["categoria_nombre"] if cats_ord else None,
                    "categoria_top_casos": cats_ord[0]["total"] if cats_ord else 0,
                    "categorias_detalle_txt": cats_txt,
                    "categoria_top_urg_id": cats_urg_ord[0]["categoria_id"] if cats_urg_ord else None,
                    "categoria_top_urg_nombre": (
                        cats_urg_ord[0]["categoria_nombre"] if cats_urg_ord else None
                    ),
                    "categoria_top_urg_casos": cats_urg_ord[0]["urgentes"] if cats_urg_ord else 0,
                }
            )

        barrios_top = sorted(
            barrios_lista,
            key=lambda b: (-b["total_casos"], -b["urgentes"], b["distancia_km"], b["barrio_nombre"]),
        )[:8]
        urgencias_por_barrio = sorted(
            (b for b in barrios_lista if b["urgentes"] > 0),
            key=lambda b: (-b["urgentes"], -b["total_casos"], b["distancia_km"], b["barrio_nombre"]),
        )[:8]

        categorias_lista: list[dict[str, Any]] = []
        for c in por_categoria.values():
            barrios_map = c.pop("_barrios")
            b_ord = sorted(
                barrios_map.values(),
                key=lambda x: (-x["total"], -x["urgentes"], x["barrio_nombre"]),
            )
            b_urg_ord = sorted(
                (b for b in barrios_map.values() if b["urgentes"] > 0),
                key=lambda x: (-x["urgentes"], -x["total"], x["barrio_nombre"]),
            )
            categorias_lista.append(
                {
                    "categoria_id": c["categoria_id"],
                    "categoria_nombre": c["categoria_nombre"],
                    "total_casos": c["total_casos"],
                    "urgentes": c["urgentes"],
                    "barrios_detalle": b_ord,
                    "barrio_top_id": b_ord[0]["barrio_id"] if b_ord else None,
                    "barrio_top_nombre": b_ord[0]["barrio_nombre"] if b_ord else None,
                    "barrio_top_casos": b_ord[0]["total"] if b_ord else 0,
                    "barrio_top_urgentes": b_ord[0]["urgentes"] if b_ord else 0,
                    "barrio_top_urg_id": b_urg_ord[0]["barrio_id"] if b_urg_ord else None,
                    "barrio_top_urg_nombre": b_urg_ord[0]["barrio_nombre"] if b_urg_ord else None,
                    "barrio_top_urg_casos": b_urg_ord[0]["urgentes"] if b_urg_ord else 0,
                }
            )

        categorias_top = sorted(
            categorias_lista,
            key=lambda c: (-c["total_casos"], -c["urgentes"], c["categoria_nombre"]),
        )
        urgencias_por_categoria = sorted(
            (c for c in categorias_lista if c["urgentes"] > 0),
            key=lambda c: (-c["urgentes"], -c["total_casos"], c["categoria_nombre"]),
        )

        lineas_ctx = [
            f"Pendientes totales: {len(reclamos)} | Urgentes: {urgencias} | En proceso ahora: {total_en_proceso} | En revision: {info_hoy['total_en_revision']} | Ingresados hoy: {info_hoy['total_hoy']} | Base: {base.direccion}",
        ]
        if info_hoy["casos_hoy"]:
            resumen_hoy = ", ".join(
                f"{c['numero_contacto_sac']} ({c['categoria_nombre']} - {c['barrio_nombre']}{' [URG]' if c['urgente'] else ''})"
                for c in info_hoy["casos_hoy"][:10]
            )
            extra_hoy = f" (+{info_hoy['total_hoy'] - 10} mas)" if info_hoy["total_hoy"] > 10 else ""
            lineas_ctx.append(f"Detalle casos ingresados hoy ({info_hoy['total_hoy']}): {resumen_hoy}{extra_hoy}")
        if barrios_top:
            resumen_barrios = "; ".join(
                f"{b['barrio_nombre']}: {b['total_casos']} casos ({b['urgentes']} urg, {b['distancia_km']} km, foco: {b['categorias_detalle_txt']})"
                for b in barrios_top[:8]
            )
            lineas_ctx.append(f"Top barrios por cantidad: {resumen_barrios}")
        if categorias_top:
            partes_cats = []
            for c in categorias_top:
                detalle_b = ", ".join(
                    f"{bd['barrio_nombre']} ({bd['total']})"
                    for bd in (c.get("barrios_detalle") or [])[:5]
                )
                partes_cats.append(
                    f"{c['categoria_nombre']}: {c['total_casos']} casos ({c['urgentes']} urg) -> barrios: {detalle_b}"
                )
            lineas_ctx.append(f"Categorias y barrios donde se concentran: {'; '.join(partes_cats)}")
        if urgencias_por_categoria:
            resumen_urg_cat = "; ".join(
                f"{c['categoria_nombre']}: {c['urgentes']} urgentes (foco en {c['barrio_top_urg_nombre']} con {c['barrio_top_urg_casos']})"
                for c in urgencias_por_categoria[:4]
            )
            lineas_ctx.append(f"Urgencias por categoria: {resumen_urg_cat}")
        if urgencias_por_barrio:
            resumen_urg_bar = "; ".join(
                f"{b['barrio_nombre']}: {b['urgentes']} urgentes (mayor foco: {b['categoria_top_urg_nombre']} con {b['categoria_top_urg_casos']})"
                for b in urgencias_por_barrio[:4]
            )
            lineas_ctx.append(f"Urgencias por barrio: {resumen_urg_bar}")

        return {
            "total_pendientes": len(reclamos),
            "total_urgentes": urgencias,
            "total_en_proceso": total_en_proceso,
            "total_en_revision": info_hoy["total_en_revision"],
            "total_hoy": info_hoy["total_hoy"],
            "casos_hoy": info_hoy["casos_hoy"],
            "base_direccion": base.direccion,
            "barrios_top": barrios_top,
            "categorias_top": categorias_top,
            "urgencias_por_categoria": urgencias_por_categoria,
            "urgencias_por_barrio": urgencias_por_barrio,
            "texto_contexto_ia": "\n".join(lineas_ctx),
        }

    async def calcular_recomendacion_diaria(self) -> dict[str, Any] | None:
        """Calcula la mejor recomendacion diaria evaluando urgencias, densidad, SLA, reiterados y distancia."""
        base = await ServicioConfiguracion(self.uow).obtener_base_operativa()
        reclamos = await self.uow.reclamos.listar_candidatos_para_ruta()
        _, total_en_proceso = await self.uow.reclamos.listar_reclamos(
            codigo_estado=CodigoEstadoReclamo.EN_PROCESO,
            limite=1,
        )
        ahora = datetime.now(timezone.utc)

        agrupado: dict[int, dict[str, Any]] = {}
        for r in reclamos:
            if r.barrio_id is None or r.barrio is None:
                continue
            if r.latitud is None or r.longitud is None:
                continue
            fecha_ref = r.fecha_hora_contacto
            if fecha_ref.tzinfo is None:
                fecha_ref = fecha_ref.replace(tzinfo=timezone.utc)
            horas_antiguedad = max(0.0, (ahora - fecha_ref).total_seconds() / 3600.0)

            entry = agrupado.get(r.barrio_id)
            if entry is None:
                entry = {
                    "barrio_id": r.barrio_id,
                    "barrio_nombre": r.barrio.nombre,
                    "total_casos": 0,
                    "urgentes": 0,
                    "sla_en_riesgo": 0,
                    "reiterados_altos": 0,
                    "_coords": [],
                    "_cats": {},
                }
                agrupado[r.barrio_id] = entry

            entry["total_casos"] += 1
            if r.requiere_respuesta_inmediata:
                entry["urgentes"] += 1
                if horas_antiguedad >= 18.0:
                    entry["sla_en_riesgo"] += 1
            if r.cantidad_reiterados >= 2:
                entry["reiterados_altos"] += 1
            entry["_coords"].append((r.latitud, r.longitud))
            cat_nom = r.categoria_problema.nombre
            entry["_cats"][cat_nom] = entry["_cats"].get(cat_nom, 0) + 1

        if not agrupado:
            return None

        candidatos_barrio: list[dict[str, Any]] = []
        for entry in agrupado.values():
            coords = entry.pop("_coords")
            cats = entry.pop("_cats")
            lat_p = sum(c[0] for c in coords) / len(coords)
            lng_p = sum(c[1] for c in coords) / len(coords)
            dist_km = round(
                calcular_distancia_haversine_km(base.latitud, base.longitud, lat_p, lng_p),
                2,
            )
            cat_dom = max(cats.items(), key=lambda item: (item[1], item[0]))[0]
            score = self._calcular_puntaje_barrio_5_factores(
                total_casos=entry["total_casos"],
                urgentes=entry["urgentes"],
                sla_en_riesgo=entry["sla_en_riesgo"],
                reiterados_altos=entry["reiterados_altos"],
                distancia_km=dist_km,
            )
            candidatos_barrio.append(
                {
                    **entry,
                    "distancia_km": dist_km,
                    "categoria_dominante": cat_dom,
                    "puntaje": round(score, 2),
                }
            )

        candidatos_barrio.sort(
            key=lambda b: (
                -b["puntaje"],
                -b["urgentes"],
                -b["total_casos"],
                b["distancia_km"],
                b["barrio_nombre"],
            )
        )
        mejor = candidatos_barrio[0]
        paradas_cubribles = min(mejor["total_casos"], 8)
        partes_motivo = [
            f"Concentra {mejor['total_casos']} pendientes ({mejor['urgentes']} urgentes) a {mejor['distancia_km']} km"
        ]
        if mejor["sla_en_riesgo"] > 0:
            partes_motivo.append(f"{mejor['sla_en_riesgo']} urgente(s) en riesgo de SLA")
        if mejor["reiterados_altos"] > 0:
            partes_motivo.append(f"{mejor['reiterados_altos']} con alta reiteración")
        partes_motivo.append(f"cubre {paradas_cubribles} paradas seguidas en la misma zona")
        motivo_corto = ", ".join(partes_motivo) + "."

        # Alerta temprana de SLA 24h en otros barrios fuera de la zona ganadora
        urgencias_sla_externas: list[dict[str, Any]] = []
        for r in reclamos:
            if not r.requiere_respuesta_inmediata:
                continue
            if r.barrio_id == mejor["barrio_id"]:
                continue
            fecha_ref = r.fecha_hora_contacto
            if fecha_ref.tzinfo is None:
                fecha_ref = fecha_ref.replace(tzinfo=timezone.utc)
            horas_antig = max(0.0, (ahora - fecha_ref).total_seconds() / 3600.0)
            if horas_antig >= 18.0:
                urgencias_sla_externas.append(
                    {
                        "reclamo_id": r.id,
                        "numero_contacto_sac": r.numero_contacto_sac,
                        "barrio_nombre": r.barrio.nombre if r.barrio else "Sin barrio",
                        "categoria_nombre": r.categoria_problema.nombre,
                        "horas_antiguedad": int(round(horas_antig)),
                    }
                )
        urgencias_sla_externas.sort(key=lambda a: -a["horas_antiguedad"])

        return {
            "barrio_id": mejor["barrio_id"],
            "barrio_nombre": mejor["barrio_nombre"],
            "total_casos": mejor["total_casos"],
            "urgentes": mejor["urgentes"],
            "sla_en_riesgo": mejor["sla_en_riesgo"],
            "reiterados_altos": mejor["reiterados_altos"],
            "distancia_km": mejor["distancia_km"],
            "categoria_dominante": mejor["categoria_dominante"],
            "total_en_proceso": total_en_proceso,
            "motivo_corto": motivo_corto,
            "comando_directo": f"barrio: {mejor['barrio_nombre']}",
            "alertas_sla_externas": urgencias_sla_externas[:3],
        }

    async def buscar_en_proceso_cercanos(
        self,
        puntos_referencia: list[tuple[float, float]],
        radio_km: float = 0.5,
        maximo: int = 3,
    ) -> list[dict[str, Any]]:
        """Detecta casos en_proceso cercanos a la ruta o GPS del jefe (<= 500 m)."""
        if not puntos_referencia:
            return []
        en_proceso, _ = await self.uow.reclamos.listar_reclamos(
            codigo_estado=CodigoEstadoReclamo.EN_PROCESO,
            limite=50,
        )
        cercanos: list[dict[str, Any]] = []
        for r in en_proceso:
            if r.latitud is None or r.longitud is None:
                continue
            dist_min = min(
                calcular_distancia_haversine_km(lat_ref, lng_ref, r.latitud, r.longitud)
                for lat_ref, lng_ref in puntos_referencia
            )
            if dist_min <= radio_km:
                cercanos.append(
                    {
                        "reclamo_id": r.id,
                        "numero_contacto_sac": r.numero_contacto_sac,
                        "categoria_nombre": r.categoria_problema.nombre,
                        "barrio_nombre": r.barrio.nombre if r.barrio else "Sin barrio",
                        "direccion": f"{r.calle} {r.altura}".strip(),
                        "distancia_km": round(dist_min, 2),
                    }
                )
        cercanos.sort(key=lambda item: (item["distancia_km"], item["reclamo_id"]))
        return cercanos[:maximo]

    async def obtener_siguiente_parada_cercana(
        self,
        latitud: float | None,
        longitud: float | None,
        excluir_reclamo_id: int,
        barrio_preferido_id: int | None = None,
        plan_ruta_id: int | None = None,
        casos_prioritarios_ids: list[int] | None = None,
    ) -> dict[str, Any] | None:
        """Prioriza paradas abiertas de la ruta activa/casos tomados y luego cercanos del mapa."""
        estados_abiertos = {
            CodigoEstadoReclamo.PENDIENTE,
            CodigoEstadoReclamo.EN_PROCESO,
        }
        candidatos_ruta: list[Any] = []
        ids_vistos: set[int] = set()

        if plan_ruta_id is not None:
            plan = await self.uow.rutas.obtener_por_id(plan_ruta_id)
            if plan is not None:
                for parada in sorted(plan.paradas, key=lambda p: p.orden_parada):
                    rec = parada.reclamo
                    if (
                        rec is not None
                        and rec.esta_activo
                        and rec.id != excluir_reclamo_id
                        and rec.estado_reclamo.codigo in estados_abiertos
                        and rec.id not in ids_vistos
                    ):
                        candidatos_ruta.append(rec)
                        ids_vistos.add(rec.id)

        for rid in casos_prioritarios_ids or []:
            if rid == excluir_reclamo_id or rid in ids_vistos:
                continue
            rec = await self.uow.reclamos.obtener_por_id(int(rid))
            if (
                rec is not None
                and rec.esta_activo
                and rec.estado_reclamo.codigo in estados_abiertos
            ):
                candidatos_ruta.append(rec)
                ids_vistos.add(rec.id)

        es_de_ruta_activa = bool(candidatos_ruta)
        if candidatos_ruta:
            filtrados = candidatos_ruta
        else:
            candidatos = await self.uow.reclamos.listar_candidatos_para_ruta()
            filtrados = [c for c in candidatos if c.id != excluir_reclamo_id]

        if not filtrados:
            return None

        mejor = None
        mejor_dist = 0.0
        if es_de_ruta_activa:
            if latitud is not None and longitud is not None:
                con_coords_ruta: list[tuple[float, int, Any]] = []
                for idx, r in enumerate(filtrados):
                    if r.latitud is None or r.longitud is None:
                        continue
                    d_km = calcular_distancia_haversine_km(latitud, longitud, r.latitud, r.longitud)
                    con_coords_ruta.append((d_km, idx, r))
                if con_coords_ruta:
                    con_coords_ruta.sort(key=lambda item: (item[0], item[1]))
                    d_real, _, r_win = con_coords_ruta[0]
                    mejor = r_win
                    mejor_dist = round(d_real, 2)
            if mejor is None:
                mejor = filtrados[0]
        else:
            if latitud is not None and longitud is not None:
                con_coords: list[tuple[float, float, Any]] = []
                for r in filtrados:
                    if r.latitud is None or r.longitud is None:
                        continue
                    d_km = calcular_distancia_haversine_km(latitud, longitud, r.latitud, r.longitud)
                    costo = d_km - (0.35 if r.requiere_respuesta_inmediata and d_km < 1.0 else 0.0)
                    con_coords.append((costo, d_km, r))
                if con_coords:
                    con_coords.sort(key=lambda item: (item[0], item[1], item[2].id))
                    _, d_real, r_win = con_coords[0]
                    mejor = r_win
                    mejor_dist = round(d_real, 2)

            if mejor is None and barrio_preferido_id is not None:
                del_barrio = [r for r in filtrados if r.barrio_id == barrio_preferido_id]
                if del_barrio:
                    del_barrio.sort(
                        key=lambda r: (not r.requiere_respuesta_inmediata, -r.cantidad_reiterados, r.id)
                    )
                    mejor = del_barrio[0]

        if mejor is None:
            return None

        mapa = (
            construir_enlace_google_maps(mejor.latitud, mejor.longitud)
            if mejor.latitud is not None and mejor.longitud is not None
            else None
        )
        return {
            "reclamo_id": mejor.id,
            "numero_contacto_sac": mejor.numero_contacto_sac,
            "categoria_nombre": mejor.categoria_problema.nombre,
            "barrio_nombre": mejor.barrio.nombre if mejor.barrio else "Sin barrio",
            "direccion": f"{mejor.calle} {mejor.altura}".strip(),
            "distancia_km": mejor_dist,
            "requiere_respuesta_inmediata": mejor.requiere_respuesta_inmediata,
            "enlace_google_maps": mapa,
            "es_de_ruta_activa": es_de_ruta_activa,
        }

    async def obtener_parte_jornada_hoy(self) -> dict[str, int]:
        """Genera contadores reales de cierres del dia (UTC-3), pendientes SAC, en proceso y urgentes."""
        tz_ar = timezone(timedelta(hours=-3))
        inicio_ar = datetime.now(tz_ar).replace(hour=0, minute=0, second=0, microsecond=0)
        inicio_utc = inicio_ar.astimezone(timezone.utc)

        cerrados_hoy = int(
            (
                await self.uow.sesion.execute(
                    select(func.count(VisitaCampo.id))
                    .join(Reclamo, VisitaCampo.reclamo_id == Reclamo.id)
                    .join(EstadoReclamo, Reclamo.estado_reclamo_id == EstadoReclamo.id)
                    .where(
                        VisitaCampo.estado_visita == "confirmada",
                        VisitaCampo.confirmado_por_jefe_en >= inicio_utc,
                        EstadoReclamo.codigo == CodigoEstadoReclamo.SOLUCIONADO,
                    )
                )
            ).scalar_one()
            or 0
        )
        en_proceso_actuales = int(
            (
                await self.uow.sesion.execute(
                    select(func.count(Reclamo.id))
                    .join(EstadoReclamo, Reclamo.estado_reclamo_id == EstadoReclamo.id)
                    .where(EstadoReclamo.codigo == CodigoEstadoReclamo.EN_PROCESO)
                )
            ).scalar_one()
            or 0
        )
        pendientes_envio_sac = int(
            (
                await self.uow.sesion.execute(
                    select(func.count(Reclamo.id))
                    .join(EstadoReclamo, Reclamo.estado_reclamo_id == EstadoReclamo.id)
                    .where(
                        EstadoReclamo.codigo.in_(
                            [CodigoEstadoReclamo.SOLUCIONADO, CodigoEstadoReclamo.EN_REVISION]
                        ),
                        Reclamo.enviado_a_sac_en.is_(None),
                    )
                )
            ).scalar_one()
            or 0
        )
        urgentes_restantes = int(
            (
                await self.uow.sesion.execute(
                    select(func.count(Reclamo.id))
                    .join(EstadoReclamo, Reclamo.estado_reclamo_id == EstadoReclamo.id)
                    .where(
                        EstadoReclamo.codigo == CodigoEstadoReclamo.PENDIENTE,
                        Reclamo.requiere_respuesta_inmediata.is_(True),
                    )
                )
            ).scalar_one()
            or 0
        )
        return {
            "cerrados_hoy": cerrados_hoy,
            "en_proceso_actuales": en_proceso_actuales,
            "pendientes_envio_sac": pendientes_envio_sac,
            "urgentes_restantes": urgentes_restantes,
        }

    async def tomar_casos_de_ruta(
        self,
        plan_ruta_id: int,
        numeros_orden_o_sac: list[str],
        origen_cambio: str = "agente_whatsapp",
    ) -> list[int]:
        """Marca las paradas elegidas por el jefe y pasa los reclamos a 'en_proceso'."""
        async with self.uow:
            plan = await self.uow.rutas.obtener_por_id(plan_ruta_id)
            if plan is None:
                raise ErrorRecursoNoEncontrado(f"Plan de ruta #{plan_ruta_id} no encontrado.")

            estado_en_proceso = await self.uow.reclamos.obtener_estado_por_codigo(
                CodigoEstadoReclamo.EN_PROCESO
            )
            if estado_en_proceso is None:
                raise ErrorRecursoNoEncontrado("Estado 'en_proceso' no encontrado.")

            claves = {str(x).strip() for x in numeros_orden_o_sac if str(x).strip()}
            ids_actualizados: list[int] = []

            for parada in plan.paradas:
                coincide_orden = str(parada.orden_parada) in claves
                coincide_sac = parada.reclamo.numero_contacto_sac in claves
                if not (coincide_orden or coincide_sac):
                    continue

                parada.aceptada_por_jefe = True
                reclamo = parada.reclamo
                if reclamo.estado_reclamo.codigo != CodigoEstadoReclamo.EN_PROCESO:
                    MaquinaDeEstadosReclamo.validar_transicion(
                        reclamo.estado_reclamo.codigo,
                        CodigoEstadoReclamo.EN_PROCESO,
                    )
                    estado_ant_id = reclamo.estado_reclamo_id
                    reclamo.estado_reclamo_id = estado_en_proceso.id
                    await self.uow.reclamos.registrar_historial_estado(
                        reclamo_id=reclamo.id,
                        estado_anterior_id=estado_ant_id,
                        estado_nuevo_id=estado_en_proceso.id,
                        origen_cambio=origen_cambio,
                        observacion=f"Caso tomado por el jefe desde plan de ruta #{plan.id}.",
                    )

                visita_activa = await self.uow.visitas.obtener_visita_activa_de_reclamo(
                    reclamo.id
                )
                if visita_activa is None:
                    await self.uow.visitas.crear_visita(
                        VisitaCampo(
                            reclamo_id=reclamo.id,
                            plan_ruta_id=plan.id,
                            estado_visita="en_curso",
                        )
                    )
                ids_actualizados.append(reclamo.id)

            await self.uow.confirmar()
            invalidar_prefijo_cache("metricas:", "reclamos:")
            return ids_actualizados
