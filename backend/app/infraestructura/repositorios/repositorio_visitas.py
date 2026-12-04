from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dominio.modelos.operacion_campo import EvidenciaVisita, VisitaCampo


class RepositorioDeVisitas:
    """Repositorio transaccional para Visitas de Campo y Evidencias opcionales."""

    def __init__(self, sesion: AsyncSession) -> None:
        self.sesion = sesion

    async def obtener_por_id(self, visita_id: int) -> VisitaCampo | None:
        resultado = await self.sesion.execute(
            select(VisitaCampo).where(VisitaCampo.id == visita_id)
        )
        return resultado.scalar_one_or_none()

    async def obtener_visita_activa_de_reclamo(self, reclamo_id: int) -> VisitaCampo | None:
        resultado = await self.sesion.execute(
            select(VisitaCampo)
            .where(
                VisitaCampo.reclamo_id == reclamo_id,
                VisitaCampo.estado_visita.in_(["en_curso", "borrador_cierre"]),
            )
            .order_by(VisitaCampo.creado_en.desc())
            .limit(1)
        )
        return resultado.scalar_one_or_none()

    async def crear_visita(self, visita: VisitaCampo) -> VisitaCampo:
        self.sesion.add(visita)
        await self.sesion.flush()
        return visita

    async def adjuntar_evidencia(self, evidencia: EvidenciaVisita) -> EvidenciaVisita:
        self.sesion.add(evidencia)
        await self.sesion.flush()
        return evidencia
