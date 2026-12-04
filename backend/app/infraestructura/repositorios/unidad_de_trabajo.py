from types import TracebackType

from sqlalchemy.ext.asyncio import AsyncSession

from app.infraestructura.repositorios.repositorio_configuracion import (
    RepositorioDeConfiguracion,
)
from app.infraestructura.repositorios.repositorio_mensajeria import (
    RepositorioDeMensajeria,
)
from app.infraestructura.repositorios.repositorio_metricas import RepositorioDeMetricas
from app.infraestructura.repositorios.repositorio_reclamos import RepositorioDeReclamos
from app.infraestructura.repositorios.repositorio_rutas import RepositorioDeRutas
from app.infraestructura.repositorios.repositorio_visitas import RepositorioDeVisitas


class UnidadDeTrabajoSQLAlchemy:
    """Patron Unit of Work: garantiza atomicidad transaccional entre repositorios."""

    def __init__(self, sesion: AsyncSession) -> None:
        self.sesion = sesion
        self.reclamos = RepositorioDeReclamos(sesion)
        self.visitas = RepositorioDeVisitas(sesion)
        self.rutas = RepositorioDeRutas(sesion)
        self.metricas = RepositorioDeMetricas(sesion)
        self.configuracion = RepositorioDeConfiguracion(sesion)
        self.mensajeria = RepositorioDeMensajeria(sesion)

    async def __aenter__(self) -> "UnidadDeTrabajoSQLAlchemy":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            await self.revertir()

    async def confirmar(self) -> None:
        """Confirma atomicamente todos los cambios pendientes en la transaccion."""
        await self.sesion.commit()

    async def revertir(self) -> None:
        """Revierte la transaccion actual ante cualquier error de dominio o persistencia."""
        await self.sesion.rollback()
