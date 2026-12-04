from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dominio.modelos.operacion_campo import PlanRuta


class RepositorioDeRutas:
    """Repositorio de planes de ruta y sus paradas ordenadas."""

    def __init__(self, sesion: AsyncSession) -> None:
        self.sesion = sesion

    async def crear_plan(self, plan: PlanRuta) -> PlanRuta:
        self.sesion.add(plan)
        await self.sesion.flush()
        return plan

    async def obtener_por_id(self, plan_ruta_id: int) -> PlanRuta | None:
        resultado = await self.sesion.execute(
            select(PlanRuta).where(PlanRuta.id == plan_ruta_id)
        )
        return resultado.scalar_one_or_none()

    async def obtener_ultimo_plan(self) -> PlanRuta | None:
        resultado = await self.sesion.execute(
            select(PlanRuta).order_by(PlanRuta.creado_en.desc()).limit(1)
        )
        return resultado.scalar_one_or_none()
