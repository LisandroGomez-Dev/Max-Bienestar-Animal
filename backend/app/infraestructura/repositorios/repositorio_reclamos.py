from datetime import datetime
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.dominio.modelos.catalogos import (
    Barrio,
    CategoriaProblema,
    EstadoReclamo,
    LoteImportacionSAC,
)
from app.dominio.modelos.reclamo import HistorialEstadoReclamo, Reclamo
from app.infraestructura.traductor_sac import normalizar_texto_clave
from app.nucleo.cache_memoria import invalidar_cache


class RepositorioDeReclamos:
    """Repositorio de lectura y escritura transaccional para Reclamos y sus catalogos."""

    def __init__(self, sesion: AsyncSession) -> None:
        self.sesion = sesion

    async def obtener_por_id(self, reclamo_id: int) -> Reclamo | None:
        resultado = await self.sesion.execute(
            select(Reclamo).where(Reclamo.id == reclamo_id, Reclamo.esta_activo.is_(True))
        )
        return resultado.scalar_one_or_none()

    async def obtener_por_numero_sac(self, numero_contacto_sac: str) -> Reclamo | None:
        resultado = await self.sesion.execute(
            select(Reclamo).where(Reclamo.numero_contacto_sac == numero_contacto_sac.strip())
        )
        return resultado.scalar_one_or_none()

    async def obtener_estado_por_codigo(self, codigo: str) -> EstadoReclamo | None:
        resultado = await self.sesion.execute(
            select(EstadoReclamo).where(EstadoReclamo.codigo == codigo)
        )
        return resultado.scalar_one_or_none()

    async def listar_estados(self) -> list[EstadoReclamo]:
        resultado = await self.sesion.execute(
            select(EstadoReclamo)
            .where(EstadoReclamo.esta_activo.is_(True))
            .order_by(EstadoReclamo.orden_visual.asc())
        )
        return list(resultado.scalars().all())

    async def listar_categorias(self) -> list[CategoriaProblema]:
        resultado = await self.sesion.execute(
            select(CategoriaProblema)
            .where(CategoriaProblema.esta_activo.is_(True))
            .order_by(CategoriaProblema.peso_prioridad.desc(), CategoriaProblema.nombre.asc())
        )
        return list(resultado.scalars().all())

    async def listar_barrios(self) -> list[Barrio]:
        resultado = await self.sesion.execute(
            select(Barrio)
            .where(Barrio.esta_activo.is_(True))
            .order_by(Barrio.nombre.asc())
        )
        return list(resultado.scalars().all())

    async def obtener_o_crear_categoria(self, nombre_categoria: str) -> CategoriaProblema:
        nombre_limpio = (nombre_categoria or "Maltrato animal").strip()
        slug = normalizar_texto_clave(nombre_limpio).replace(" ", "-")
        resultado = await self.sesion.execute(
            select(CategoriaProblema).where(
                or_(
                    CategoriaProblema.slug == slug,
                    func.lower(CategoriaProblema.nombre) == nombre_limpio.lower(),
                )
            )
        )
        existente = resultado.scalar_one_or_none()
        if existente is not None:
            return existente

        nueva = CategoriaProblema(
            nombre=nombre_limpio,
            slug=slug,
            peso_prioridad=7 if "peligros" in slug else 5,
            guia_protocolo="Constatar situacion reportada, verificar bienestar y labrar acta correspondiente.",
        )
        self.sesion.add(nueva)
        await self.sesion.flush()
        invalidar_cache("catalogos_operativos")
        return nueva

    async def obtener_o_crear_barrio(self, nombre_barrio: str | None) -> Barrio | None:
        limpio = " ".join((nombre_barrio or "").strip().split())
        if not limpio:
            return None
        normalizado = normalizar_texto_clave(limpio)
        resultado = await self.sesion.execute(
            select(Barrio).where(Barrio.nombre_normalizado == normalizado)
        )
        existente = resultado.scalar_one_or_none()
        if existente is not None:
            return existente

        nuevo = Barrio(
            nombre=limpio.upper(),
            nombre_normalizado=normalizado,
        )
        self.sesion.add(nuevo)
        await self.sesion.flush()
        invalidar_cache("catalogos_operativos")
        return nuevo

    async def listar_reclamos(
        self,
        codigo_estado: str | None = None,
        categoria_id: int | None = None,
        barrio_id: int | None = None,
        solo_urgentes: bool = False,
        pendientes_envio_sac: bool = False,
        enviados_a_sac: bool = False,
        busqueda: str | None = None,
        limite: int = 100,
        desplazamiento: int = 0,
    ) -> tuple[list[Reclamo], int]:
        consulta = select(Reclamo).where(Reclamo.esta_activo.is_(True))
        consulta_conteo = select(func.count(Reclamo.id)).where(Reclamo.esta_activo.is_(True))

        if codigo_estado:
            filtro_estado = Reclamo.estado_reclamo.has(EstadoReclamo.codigo == codigo_estado)
            consulta = consulta.where(filtro_estado)
            consulta_conteo = consulta_conteo.where(filtro_estado)

        if categoria_id is not None:
            consulta = consulta.where(Reclamo.categoria_problema_id == categoria_id)
            consulta_conteo = consulta_conteo.where(Reclamo.categoria_problema_id == categoria_id)

        if barrio_id is not None:
            consulta = consulta.where(Reclamo.barrio_id == barrio_id)
            consulta_conteo = consulta_conteo.where(Reclamo.barrio_id == barrio_id)

        if solo_urgentes:
            consulta = consulta.where(Reclamo.requiere_respuesta_inmediata.is_(True))
            consulta_conteo = consulta_conteo.where(Reclamo.requiere_respuesta_inmediata.is_(True))

        if pendientes_envio_sac:
            filtro_listo_sac = Reclamo.estado_reclamo.has(
                EstadoReclamo.codigo.in_(["solucionado", "en_revision"])
            )
            consulta = consulta.where(
                filtro_listo_sac,
                Reclamo.enviado_a_sac_en.is_(None),
            )
            consulta_conteo = consulta_conteo.where(
                filtro_listo_sac,
                Reclamo.enviado_a_sac_en.is_(None),
            )

        if enviados_a_sac:
            consulta = consulta.where(Reclamo.enviado_a_sac_en.is_not(None))
            consulta_conteo = consulta_conteo.where(Reclamo.enviado_a_sac_en.is_not(None))

        if busqueda and busqueda.strip():
            patron = f"%{busqueda.strip()}%"
            filtro_texto = or_(
                Reclamo.numero_contacto_sac.ilike(patron),
                Reclamo.calle.ilike(patron),
                Reclamo.descripcion_ciudadano.ilike(patron),
                Reclamo.datos_adicionales_ubicacion.ilike(patron),
            )
            consulta = consulta.where(filtro_texto)
            consulta_conteo = consulta_conteo.where(filtro_texto)

        orden_consulta = (
            (Reclamo.enviado_a_sac_en.desc(),)
            if enviados_a_sac
            else (
                (Reclamo.actualizado_en.desc(),)
                if pendientes_envio_sac
                else (
                    Reclamo.requiere_respuesta_inmediata.desc(),
                    Reclamo.fecha_hora_contacto.desc(),
                )
            )
        )

        consulta = (
            consulta.options(
                joinedload(Reclamo.categoria_problema),
                joinedload(Reclamo.barrio),
                joinedload(Reclamo.estado_reclamo),
            )
            .order_by(*orden_consulta)
            .offset(desplazamiento)
            .limit(limite)
        )
        filas = list((await self.sesion.execute(consulta)).unique().scalars().all())
        if desplazamiento == 0 and len(filas) < limite:
            return filas, len(filas)
        total = int((await self.sesion.execute(consulta_conteo)).scalar_one() or 0)
        return filas, total

    async def listar_candidatos_para_ruta(
        self,
        incluir_en_proceso: bool = False,
        barrio_id: int | None = None,
        categoria_id: int | None = None,
        solo_urgentes: bool = False,
    ) -> list[Reclamo]:
        codigos = ["pendiente", "en_proceso"] if incluir_en_proceso else ["pendiente"]
        resultado_estados = await self.sesion.execute(
            select(EstadoReclamo.id).where(EstadoReclamo.codigo.in_(codigos))
        )
        ids_estados = [row[0] for row in resultado_estados.all()]
        if not ids_estados:
            return []

        filtros = [
            Reclamo.esta_activo.is_(True),
            Reclamo.estado_reclamo_id.in_(ids_estados),
        ]
        if barrio_id is not None:
            filtros.append(Reclamo.barrio_id == barrio_id)
        if categoria_id is not None:
            filtros.append(Reclamo.categoria_problema_id == categoria_id)
        if solo_urgentes:
            filtros.append(Reclamo.requiere_respuesta_inmediata.is_(True))

        resultado = await self.sesion.execute(
            select(Reclamo)
            .where(*filtros)
            .order_by(
                Reclamo.requiere_respuesta_inmediata.desc(),
                Reclamo.fecha_hora_contacto.asc(),
            )
        )
        return list(resultado.scalars().all())

    async def crear_reclamo(self, reclamo: Reclamo) -> Reclamo:
        self.sesion.add(reclamo)
        await self.sesion.flush()
        return reclamo

    async def registrar_lote_importacion(
        self,
        lote: LoteImportacionSAC,
    ) -> LoteImportacionSAC:
        self.sesion.add(lote)
        await self.sesion.flush()
        return lote

    async def registrar_historial_estado(
        self,
        reclamo_id: int,
        estado_anterior_id: int | None,
        estado_nuevo_id: int,
        origen_cambio: str,
        observacion: str = "",
        cambiado_en: datetime | None = None,
    ) -> HistorialEstadoReclamo:
        registro = HistorialEstadoReclamo(
            reclamo_id=reclamo_id,
            estado_anterior_id=estado_anterior_id,
            estado_nuevo_id=estado_nuevo_id,
            origen_cambio=origen_cambio,
            observacion=observacion,
            **({"cambiado_en": cambiado_en} if cambiado_en is not None else {}),
        )
        self.sesion.add(registro)
        await self.sesion.flush()
        return registro

    async def obtener_historial_reclamo(
        self, reclamo_id: int
    ) -> Sequence[HistorialEstadoReclamo]:
        resultado = await self.sesion.execute(
            select(HistorialEstadoReclamo)
            .where(HistorialEstadoReclamo.reclamo_id == reclamo_id)
            .order_by(HistorialEstadoReclamo.cambiado_en.desc())
        )
        return resultado.scalars().all()
