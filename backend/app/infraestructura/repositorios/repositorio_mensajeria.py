from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dominio.modelos.mensajeria_agentes import (
    MensajeWhatsApp,
    SesionWhatsApp,
    TrazaEjecucionAgente,
)


class RepositorioDeMensajeria:
    """Repositorio de sesiones WhatsApp, mensajes y trazas de ejecucion de agentes."""

    def __init__(self, sesion: AsyncSession) -> None:
        self.sesion = sesion

    async def obtener_sesion_por_telefono(
        self,
        identificador_telefono: str,
    ) -> SesionWhatsApp | None:
        """Consulta una sesion existente en modo estrictamente de solo lectura."""
        tel = identificador_telefono.strip()
        resultado = await self.sesion.execute(
            select(SesionWhatsApp).where(SesionWhatsApp.identificador_telefono == tel)
        )
        return resultado.scalar_one_or_none()

    async def obtener_o_crear_sesion(
        self,
        identificador_telefono: str,
        canal: str = "simulador",
    ) -> SesionWhatsApp:
        tel = identificador_telefono.strip()
        resultado = await self.sesion.execute(
            select(SesionWhatsApp).where(SesionWhatsApp.identificador_telefono == tel)
        )
        existente = resultado.scalar_one_or_none()
        if existente is not None:
            existente.ultima_actividad_en = datetime.now(timezone.utc)
            await self.sesion.flush()
            return existente

        nueva = SesionWhatsApp(
            identificador_telefono=tel,
            canal=canal,
            estado_cierre_activo="sin_cierre",
        )
        self.sesion.add(nueva)
        await self.sesion.flush()
        return nueva

    async def registrar_mensaje(
        self,
        sesion_whatsapp_id: int,
        direccion: str,
        tipo_contenido: str,
        contenido_texto: str,
        referencia_media: str | None = None,
        agente_responsable: str | None = None,
        id_traza: str | None = None,
    ) -> MensajeWhatsApp:
        msg = MensajeWhatsApp(
            sesion_whatsapp_id=sesion_whatsapp_id,
            direccion=direccion,
            tipo_contenido=tipo_contenido,
            contenido_texto=contenido_texto,
            referencia_media=referencia_media,
            agente_responsable=agente_responsable,
            id_traza=id_traza,
        )
        self.sesion.add(msg)
        await self.sesion.flush()
        return msg

    async def registrar_traza(
        self,
        id_traza: str,
        sesion_whatsapp_id: int | None,
        nombre_agente: str,
        modelo_ia: str,
        tokens_entrada: int,
        tokens_salida: int,
        costo_estimado_usd: float,
        latencia_ms: int,
        herramientas_usadas: list[str],
        estado: str,
        mensaje_error: str | None = None,
    ) -> TrazaEjecucionAgente:
        traza = TrazaEjecucionAgente(
            id_traza=id_traza,
            sesion_whatsapp_id=sesion_whatsapp_id,
            nombre_agente=nombre_agente,
            modelo_ia=modelo_ia,
            tokens_entrada=tokens_entrada,
            tokens_salida=tokens_salida,
            costo_estimado_usd=Decimal(f"{costo_estimado_usd:.6f}"),
            latencia_ms=latencia_ms,
            herramientas_usadas=herramientas_usadas,
            estado=estado,
            mensaje_error=mensaje_error,
        )
        self.sesion.add(traza)
        await self.sesion.flush()
        return traza

    async def listar_mensajes_sesion(
        self,
        sesion_whatsapp_id: int,
        limite: int = 50,
    ) -> list[MensajeWhatsApp]:
        resultado = await self.sesion.execute(
            select(MensajeWhatsApp)
            .where(MensajeWhatsApp.sesion_whatsapp_id == sesion_whatsapp_id)
            .order_by(MensajeWhatsApp.creado_en.desc(), MensajeWhatsApp.id.desc())
            .limit(limite)
        )
        return list(reversed(list(resultado.scalars().all())))

    async def listar_trazas_sesion(
        self,
        sesion_whatsapp_id: int,
        limite: int = 30,
    ) -> list[TrazaEjecucionAgente]:
        resultado = await self.sesion.execute(
            select(TrazaEjecucionAgente)
            .where(TrazaEjecucionAgente.sesion_whatsapp_id == sesion_whatsapp_id)
            .order_by(TrazaEjecucionAgente.creado_en.desc(), TrazaEjecucionAgente.id.desc())
            .limit(limite)
        )
        return list(resultado.scalars().all())

    async def obtener_resumen_consumo(self, sesion_whatsapp_id: int) -> dict[str, Any]:
        resultado = await self.sesion.execute(
            select(
                func.count(TrazaEjecucionAgente.id),
                func.coalesce(func.sum(TrazaEjecucionAgente.tokens_entrada), 0),
                func.coalesce(func.sum(TrazaEjecucionAgente.tokens_salida), 0),
                func.coalesce(func.sum(TrazaEjecucionAgente.costo_estimado_usd), 0),
            ).where(TrazaEjecucionAgente.sesion_whatsapp_id == sesion_whatsapp_id)
        )
        fila = resultado.one()
        return {
            "total_ejecuciones": int(fila[0] or 0),
            "tokens_entrada_total": int(fila[1] or 0),
            "tokens_salida_total": int(fila[2] or 0),
            "costo_estimado_total_usd": float(fila[3] or 0.0),
        }

    async def reiniciar_sesion(self, identificador_telefono: str) -> None:
        tel = identificador_telefono.strip()
        resultado = await self.sesion.execute(
            select(SesionWhatsApp).where(SesionWhatsApp.identificador_telefono == tel)
        )
        sesion_wa = resultado.scalar_one_or_none()
        if sesion_wa is None:
            return
        await self.sesion.execute(
            delete(MensajeWhatsApp).where(MensajeWhatsApp.sesion_whatsapp_id == sesion_wa.id)
        )
        await self.sesion.execute(
            delete(TrazaEjecucionAgente).where(
                TrazaEjecucionAgente.sesion_whatsapp_id == sesion_wa.id
            )
        )
        sesion_wa.estado_cierre_activo = "sin_cierre"
        sesion_wa.reclamo_en_cierre_id = None
        sesion_wa.visita_borrador_id = None
        sesion_wa.ultimo_plan_ruta_id = None
        sesion_wa.contexto_resumido_json = {}
        await self.sesion.flush()
