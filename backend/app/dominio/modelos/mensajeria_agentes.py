from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.dominio.modelos.catalogos import TIPO_JSON, ahora_utc
from app.nucleo.base_datos import BaseORM


class SesionWhatsApp(BaseORM):
    """Estado conversacional persistente del jefe de equipo (HITL y contexto acotado)."""

    __tablename__ = "sesiones_whatsapp"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    identificador_telefono: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    canal: Mapped[str] = mapped_column(String(24), default="simulador", nullable=False)
    estado_cierre_activo: Mapped[str] = mapped_column(
        String(40), default="sin_cierre", nullable=False
    )
    reclamo_en_cierre_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("reclamos.id", ondelete="SET NULL"), nullable=True
    )
    visita_borrador_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("visitas_campo.id", ondelete="SET NULL"), nullable=True
    )
    ultimo_plan_ruta_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("planes_ruta.id", ondelete="SET NULL"), nullable=True
    )
    contexto_resumido_json: Mapped[dict[str, Any]] = mapped_column(
        TIPO_JSON, default=dict, nullable=False
    )
    ultima_actividad_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class MensajeWhatsApp(BaseORM):
    """Registro de mensajes entrantes y salientes entre WhatsApp y el Orquestador."""

    __tablename__ = "mensajes_whatsapp"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sesion_whatsapp_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sesiones_whatsapp.id", ondelete="CASCADE"), nullable=False
    )
    direccion: Mapped[str] = mapped_column(String(16), nullable=False)
    tipo_contenido: Mapped[str] = mapped_column(String(24), default="texto", nullable=False)
    contenido_texto: Mapped[str] = mapped_column(Text, default="", nullable=False)
    referencia_media: Mapped[str | None] = mapped_column(Text, nullable=True)
    agente_responsable: Mapped[str | None] = mapped_column(String(80), nullable=True)
    id_traza: Mapped[str | None] = mapped_column(String(64), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class TrazaEjecucionAgente(BaseORM):
    """Telemetria obligatoria de cada invocacion de agente (tokens, costo y latencia)."""

    __tablename__ = "trazas_ejecucion_agentes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_traza: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sesion_whatsapp_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sesiones_whatsapp.id", ondelete="SET NULL"), nullable=True
    )
    nombre_agente: Mapped[str] = mapped_column(String(80), nullable=False)
    modelo_ia: Mapped[str] = mapped_column(String(80), nullable=False)
    tokens_entrada: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_salida: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    costo_estimado_usd: Mapped[Decimal] = mapped_column(
        Numeric(10, 6), default=Decimal("0.000000"), nullable=False
    )
    latencia_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    herramientas_usadas: Mapped[list[Any]] = mapped_column(
        TIPO_JSON, default=list, nullable=False
    )
    estado: Mapped[str] = mapped_column(String(24), nullable=False)
    mensaje_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
