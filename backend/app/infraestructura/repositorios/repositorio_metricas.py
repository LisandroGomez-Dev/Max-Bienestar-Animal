from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dominio.modelos.catalogos import Barrio, CategoriaProblema, EstadoReclamo
from app.dominio.modelos.operacion_campo import VisitaCampo
from app.dominio.modelos.reclamo import HistorialEstadoReclamo, Reclamo


class RepositorioDeMetricas:
    """Repositorio CQRS de lectura analitica optimizada para el Dashboard Ejecutivo."""

    def __init__(self, sesion: AsyncSession) -> None:
        self.sesion = sesion

    async def listar_resumen_reclamos_periodo(
        self,
        fecha_desde: datetime | None = None,
        fecha_hasta: datetime | None = None,
        categoria_id: int | None = None,
        barrio_id: int | None = None,
        estado_sac: str | None = None,
    ) -> list[dict[str, Any]]:
        """Proyeccion ligera con JOIN directo sin disparar cargas lazy selectin."""
        consulta = (
            select(
                Reclamo.id,
                Reclamo.numero_contacto_sac,
                Reclamo.fecha_hora_contacto,
                Reclamo.actualizado_en,
                Reclamo.requiere_respuesta_inmediata,
                Reclamo.cantidad_reiterados,
                Reclamo.enviado_a_sac_en,
                Reclamo.forma_cierre_sac,
                EstadoReclamo.codigo.label("estado_codigo"),
                EstadoReclamo.nombre_visible.label("estado_nombre"),
                CategoriaProblema.nombre.label("categoria_nombre"),
                Barrio.nombre.label("barrio_nombre"),
            )
            .join(EstadoReclamo, EstadoReclamo.id == Reclamo.estado_reclamo_id)
            .join(CategoriaProblema, CategoriaProblema.id == Reclamo.categoria_problema_id)
            .outerjoin(Barrio, Barrio.id == Reclamo.barrio_id)
            .where(Reclamo.esta_activo.is_(True))
        )
        if fecha_desde is not None:
            consulta = consulta.where(Reclamo.fecha_hora_contacto >= fecha_desde)
        if fecha_hasta is not None:
            consulta = consulta.where(Reclamo.fecha_hora_contacto <= fecha_hasta)
        if categoria_id is not None:
            consulta = consulta.where(Reclamo.categoria_problema_id == categoria_id)
        if barrio_id is not None:
            consulta = consulta.where(Reclamo.barrio_id == barrio_id)
        if estado_sac == "enviados_sac":
            consulta = consulta.where(Reclamo.enviado_a_sac_en.is_not(None))
        elif estado_sac == "pendientes_sac":
            consulta = consulta.where(
                EstadoReclamo.codigo.in_(["solucionado", "en_revision"]),
                Reclamo.enviado_a_sac_en.is_(None),
            )

        resultado = await self.sesion.execute(
            consulta.order_by(Reclamo.fecha_hora_contacto.asc())
        )
        return [dict(fila) for fila in resultado.mappings().all()]

    async def listar_ultimos_enviados_sac(
        self,
        categoria_id: int | None = None,
        barrio_id: int | None = None,
        limite: int = 10,
    ) -> list[dict[str, Any]]:
        """Devuelve los ultimos reclamos enviados al SAC con su ultima descripcion formal."""
        consulta = (
            select(
                Reclamo.id,
                Reclamo.numero_contacto_sac,
                Reclamo.enviado_a_sac_en,
                Reclamo.forma_cierre_sac,
                EstadoReclamo.codigo.label("estado_codigo"),
                EstadoReclamo.nombre_visible.label("estado_nombre"),
                CategoriaProblema.nombre.label("categoria_nombre"),
                Barrio.nombre.label("barrio_nombre"),
            )
            .join(EstadoReclamo, EstadoReclamo.id == Reclamo.estado_reclamo_id)
            .join(CategoriaProblema, CategoriaProblema.id == Reclamo.categoria_problema_id)
            .outerjoin(Barrio, Barrio.id == Reclamo.barrio_id)
            .where(
                Reclamo.esta_activo.is_(True),
                Reclamo.enviado_a_sac_en.is_not(None),
            )
        )
        if categoria_id is not None:
            consulta = consulta.where(Reclamo.categoria_problema_id == categoria_id)
        if barrio_id is not None:
            consulta = consulta.where(Reclamo.barrio_id == barrio_id)

        filas = [
            dict(f)
            for f in (
                await self.sesion.execute(
                    consulta.order_by(Reclamo.enviado_a_sac_en.desc()).limit(limite)
                )
            )
            .mappings()
            .all()
        ]
        if not filas:
            return []

        ids = [f["id"] for f in filas]
        visitas_res = await self.sesion.execute(
            select(VisitaCampo.reclamo_id, VisitaCampo.descripcion_resolucion)
            .where(VisitaCampo.reclamo_id.in_(ids))
            .order_by(VisitaCampo.reclamo_id.asc(), VisitaCampo.creado_en.desc())
        )
        desc_por_reclamo: dict[int, str] = {}
        for rid, desc in visitas_res.all():
            if rid not in desc_por_reclamo and desc:
                desc_por_reclamo[rid] = desc

        salida: list[dict[str, Any]] = []
        for f in filas:
            enviado_dt = f["enviado_a_sac_en"]
            salida.append(
                {
                    "id": f["id"],
                    "numero_contacto_sac": f["numero_contacto_sac"],
                    "barrio_nombre": f["barrio_nombre"] or "Sin barrio",
                    "categoria_nombre": f["categoria_nombre"],
                    "estado_codigo": f["estado_codigo"],
                    "estado_nombre": f["estado_nombre"],
                    "enviado_a_sac_en": enviado_dt.isoformat() if enviado_dt else None,
                    "forma_cierre_sac": f["forma_cierre_sac"] or "Informado al SAC",
                    "descripcion_resolucion": desc_por_reclamo.get(f["id"], ""),
                }
            )
        return salida

    async def listar_cierres_por_reclamos(
        self,
        ids_reclamos: list[int],
    ) -> dict[int, datetime]:
        """Devuelve el timestamp de cierre por reclamo en una sola consulta de historial."""
        if not ids_reclamos:
            return {}
        resultado = await self.sesion.execute(
            select(
                HistorialEstadoReclamo.reclamo_id,
                HistorialEstadoReclamo.cambiado_en,
                HistorialEstadoReclamo.observacion,
            )
            .where(HistorialEstadoReclamo.reclamo_id.in_(ids_reclamos))
            .order_by(HistorialEstadoReclamo.cambiado_en.asc())
        )
        cierres: dict[int, datetime] = {}
        for reclamo_id, cambiado_en, observacion in resultado.all():
            if observacion and (
                "Cierre confirmado" in observacion or "solucionado" in observacion.lower()
            ):
                cierres[reclamo_id] = cambiado_en
        return cierres

    async def listar_puntos_mapa(
        self,
        codigo_estado: str | None = None,
        categoria_id: int | None = None,
        limite: int = 500,
    ) -> list[dict[str, Any]]:
        """Consulta ligera de puntos georreferenciados en un solo JOIN sin cargar visitas/evidencias."""
        consulta = (
            select(
                Reclamo.id,
                Reclamo.numero_contacto_sac,
                CategoriaProblema.nombre.label("categoria"),
                EstadoReclamo.codigo.label("estado_codigo"),
                EstadoReclamo.nombre_visible.label("estado_nombre"),
                Barrio.nombre.label("barrio"),
                Reclamo.calle,
                Reclamo.altura,
                Reclamo.latitud,
                Reclamo.longitud,
                Reclamo.precision_ubicacion,
                Reclamo.requiere_respuesta_inmediata,
            )
            .join(EstadoReclamo, EstadoReclamo.id == Reclamo.estado_reclamo_id)
            .join(CategoriaProblema, CategoriaProblema.id == Reclamo.categoria_problema_id)
            .outerjoin(Barrio, Barrio.id == Reclamo.barrio_id)
            .where(
                Reclamo.esta_activo.is_(True),
                Reclamo.latitud.is_not(None),
                Reclamo.longitud.is_not(None),
            )
        )
        if codigo_estado:
            consulta = consulta.where(EstadoReclamo.codigo == codigo_estado)
        if categoria_id is not None:
            consulta = consulta.where(Reclamo.categoria_problema_id == categoria_id)

        consulta = consulta.order_by(
            Reclamo.requiere_respuesta_inmediata.desc(),
            Reclamo.fecha_hora_contacto.desc(),
        ).limit(limite)

        resultado = await self.sesion.execute(consulta)
        return [
            {
                "id": fila["id"],
                "numero_contacto_sac": fila["numero_contacto_sac"],
                "categoria": fila["categoria"],
                "estado_codigo": fila["estado_codigo"],
                "estado_nombre": fila["estado_nombre"],
                "barrio": fila["barrio"] or "Sin barrio",
                "direccion": f"{fila['calle']} {fila['altura']}".strip(),
                "latitud": fila["latitud"],
                "longitud": fila["longitud"],
                "precision_ubicacion": fila["precision_ubicacion"],
                "requiere_respuesta_inmediata": fila["requiere_respuesta_inmediata"],
            }
            for fila in resultado.mappings().all()
        ]

    async def listar_reclamos_periodo(
        self,
        fecha_desde: datetime | None = None,
        fecha_hasta: datetime | None = None,
        categoria_id: int | None = None,
        barrio_id: int | None = None,
    ) -> list[Reclamo]:
        consulta = select(Reclamo).where(Reclamo.esta_activo.is_(True))
        if fecha_desde is not None:
            consulta = consulta.where(Reclamo.fecha_hora_contacto >= fecha_desde)
        if fecha_hasta is not None:
            consulta = consulta.where(Reclamo.fecha_hora_contacto <= fecha_hasta)
        if categoria_id is not None:
            consulta = consulta.where(Reclamo.categoria_problema_id == categoria_id)
        if barrio_id is not None:
            consulta = consulta.where(Reclamo.barrio_id == barrio_id)

        resultado = await self.sesion.execute(
            consulta.order_by(Reclamo.fecha_hora_contacto.asc())
        )
        return list(resultado.scalars().all())

    async def listar_historial_por_reclamos(
        self,
        ids_reclamos: list[int],
    ) -> list[HistorialEstadoReclamo]:
        if not ids_reclamos:
            return []
        resultado = await self.sesion.execute(
            select(HistorialEstadoReclamo)
            .where(HistorialEstadoReclamo.reclamo_id.in_(ids_reclamos))
            .order_by(HistorialEstadoReclamo.cambiado_en.asc())
        )
        return list(resultado.scalars().all())
