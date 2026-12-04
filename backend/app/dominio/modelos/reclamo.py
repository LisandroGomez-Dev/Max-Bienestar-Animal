from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.dominio.modelos.catalogos import (
    Barrio,
    CategoriaProblema,
    EstadoReclamo,
    ahora_utc,
)
from app.nucleo.base_datos import BaseORM

if TYPE_CHECKING:
    from app.dominio.modelos.operacion_campo import VisitaCampo


class Reclamo(BaseORM):
    """Entidad central del sistema que representa cada reclamo ciudadano gestionado."""

    __tablename__ = "reclamos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    numero_contacto_sac: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    tipo_contacto: Mapped[str] = mapped_column(String(60), default="Reclamo", nullable=False)
    codigo_gestor_asignado: Mapped[str] = mapped_column(
        String(32), default="320", nullable=False
    )
    lote_importacion_sac_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("lotes_importacion_sac.id", ondelete="SET NULL"), nullable=True
    )

    fecha_hora_contacto: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    fecha_hora_asignacion_sac: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    fecha_hora_visualizado_sac: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    categoria_problema_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categorias_problema.id", ondelete="RESTRICT"), nullable=False
    )
    descripcion_ciudadano: Mapped[str] = mapped_column(Text, default="", nullable=False)

    barrio_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("barrios.id", ondelete="SET NULL"), nullable=True
    )
    calle: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    altura: Mapped[str] = mapped_column(String(40), default="S/N", nullable=False)
    datos_adicionales_ubicacion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    telefono_extraido: Mapped[str | None] = mapped_column(String(40), nullable=True)

    latitud: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitud: Mapped[float | None] = mapped_column(Float, nullable=True)
    precision_ubicacion: Mapped[str] = mapped_column(
        String(32), default="sin_ubicacion", nullable=False
    )

    requiere_respuesta_inmediata: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    cantidad_reiterados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fecha_ultimo_reiterado: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    estado_reclamo_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("estados_reclamo.id", ondelete="RESTRICT"), nullable=False
    )
    enviado_a_sac_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    forma_cierre_sac: Mapped[str | None] = mapped_column(String(120), nullable=True)

    esta_activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, nullable=False
    )

    categoria_problema: Mapped[CategoriaProblema] = relationship(lazy="selectin")
    barrio: Mapped[Barrio | None] = relationship(lazy="selectin")
    estado_reclamo: Mapped[EstadoReclamo] = relationship(lazy="selectin")
    visitas_campo: Mapped[list["VisitaCampo"]] = relationship(
        back_populates="reclamo",
        lazy="selectin",
        order_by="VisitaCampo.creado_en.desc()",
    )


class HistorialEstadoReclamo(BaseORM):
    """Bitacora inmutable de transiciones de estado para auditoria y calculo de SLA."""

    __tablename__ = "historial_estados_reclamo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reclamo_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reclamos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    estado_anterior_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("estados_reclamo.id", ondelete="RESTRICT"), nullable=True
    )
    estado_nuevo_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("estados_reclamo.id", ondelete="RESTRICT"), nullable=False
    )
    origen_cambio: Mapped[str] = mapped_column(String(32), nullable=False)
    observacion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cambiado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
