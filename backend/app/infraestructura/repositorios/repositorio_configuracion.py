from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dominio.modelos.catalogos import ConfiguracionSistema


class RepositorioDeConfiguracion:
    """Acceso a parametros configurables del sistema (Base Operativa, metas, SaaS)."""

    def __init__(self, sesion: AsyncSession) -> None:
        self.sesion = sesion

    async def obtener_por_clave(self, clave: str) -> ConfiguracionSistema | None:
        resultado = await self.sesion.execute(
            select(ConfiguracionSistema).where(ConfiguracionSistema.clave == clave)
        )
        return resultado.scalar_one_or_none()

    async def listar_todas(self) -> list[ConfiguracionSistema]:
        resultado = await self.sesion.execute(
            select(ConfiguracionSistema).order_by(ConfiguracionSistema.clave.asc())
        )
        return list(resultado.scalars().all())

    async def guardar_clave(
        self,
        clave: str,
        valor_json: dict[str, Any],
        descripcion: str = "",
    ) -> ConfiguracionSistema:
        existente = await self.obtener_por_clave(clave)
        if existente is not None:
            existente.valor_json = valor_json
            if descripcion:
                existente.descripcion = descripcion
            await self.sesion.flush()
            return existente

        nuevo = ConfiguracionSistema(
            clave=clave,
            valor_json=valor_json,
            descripcion=descripcion,
        )
        self.sesion.add(nuevo)
        await self.sesion.flush()
        return nuevo
