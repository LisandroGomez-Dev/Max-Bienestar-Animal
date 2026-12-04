from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.dominio.modelos.catalogos import ahora_utc
from app.nucleo.base_datos import BaseORM

if TYPE_CHECKING:
    from app.dominio.modelos.reclamo import Reclamo


class PlanRuta(BaseORM):
    """Plan diario de recorrido calculado desde la Base Operativa o GPS del jefe."""

    __tablename__ = "planes_ruta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha_planificada: Mapped[date] = mapped_column(
        Date, default=lambda: ahora_utc().date(), nullable=False
    )
    origen_direccion: Mapped[str] = mapped_column(String(255), nullable=False)
    origen_latitud: Mapped[float] = mapped_column(Float, nullable=False)
    origen_longitud: Mapped[float] = mapped_column(Float, nullable=False)
    distancia_total_estimada_km: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), default=Decimal("0.00"), nullable=False
    )
    estrategia_utilizada: Mapped[str] = mapped_column(
        String(100), default="vecino_mas_cercano_2opt", nullable=False
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )

    paradas: Mapped[list["ParadaRuta"]] = relationship(
        back_populates="plan_ruta",
        lazy="selectin",
        order_by="ParadaRuta.orden_parada.asc()",
        cascade="all, delete-orphan",
    )


class ParadaRuta(BaseORM):
    """Parada ordenada dentro de un PlanRuta vinculada a un Reclamo."""

    __tablename__ = "paradas_ruta"
    __table_args__ = (
        UniqueConstraint("plan_ruta_id", "reclamo_id", name="uq_parada_plan_reclamo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_ruta_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("planes_ruta.id", ondelete="CASCADE"), nullable=False
    )
    reclamo_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reclamos.id", ondelete="CASCADE"), nullable=False
    )
    orden_parada: Mapped[int] = mapped_column(Integer, nullable=False)
    distancia_desde_anterior_km: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), default=Decimal("0.00"), nullable=False
    )
    puntaje_prioridad: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), default=Decimal("0.00"), nullable=False
    )
    aceptada_por_jefe: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )

    plan_ruta: Mapped[PlanRuta] = relationship(back_populates="paradas")
    reclamo: Mapped["Reclamo"] = relationship(lazy="selectin")


class VisitaCampo(BaseORM):
    """Visita de verificacion y resolucion ejecutada por el equipo en campo."""

    __tablename__ = "visitas_campo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reclamo_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reclamos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_ruta_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("planes_ruta.id", ondelete="SET NULL"), nullable=True
    )
    iniciada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    finalizada_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    descripcion_resolucion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    resumen_plan_entrega: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confirmado_por_jefe_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    mensaje_confirmacion_jefe: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado_visita: Mapped[str] = mapped_column(
        String(32), default="en_curso", nullable=False
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, nullable=False
    )

    reclamo: Mapped["Reclamo"] = relationship(back_populates="visitas_campo")
    evidencias: Mapped[list["EvidenciaVisita"]] = relationship(
        back_populates="visita_campo",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class EvidenciaVisita(BaseORM):
    """Evidencia multimedia opcional (fotos, audios, actas) adjunta a una visita."""

    __tablename__ = "evidencias_visita"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    visita_campo_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("visitas_campo.id", ondelete="CASCADE"), nullable=False
    )
    tipo_medio: Mapped[str] = mapped_column(String(24), default="imagen", nullable=False)
    ruta_almacenamiento: Mapped[str] = mapped_column(Text, nullable=False)
    nombre_archivo_original: Mapped[str] = mapped_column(String(255), nullable=False)
    tamano_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    resumen_ia_opcional: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )

    visita_campo: Mapped[VisitaCampo] = relationship(back_populates="evidencias")
