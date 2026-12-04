from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.nucleo.base_datos import BaseORM


TIPO_JSON = JSON().with_variant(JSONB(), "postgresql")


def ahora_utc() -> datetime:
    """Retorna fecha y hora actual en UTC."""
    return datetime.now(timezone.utc)


class CategoriaProblema(BaseORM):
    """Catalogo normalizado de categorias de reclamos (ej. Maltrato animal, Razas Peligrosas)."""

    __tablename__ = "categorias_problema"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    peso_prioridad: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    guia_protocolo: Mapped[str] = mapped_column(Text, default="", nullable=False)
    esta_activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class Barrio(BaseORM):
    """Catalogo de barrios con centroide geografico para fallback de ruteo."""

    __tablename__ = "barrios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(140), nullable=False)
    nombre_normalizado: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    latitud_centroide: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitud_centroide: Mapped[float | None] = mapped_column(Float, nullable=True)
    esta_activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EstadoReclamo(BaseORM):
    """Catalogo cerrado de estados operativos del ciclo de vida del reclamo."""

    __tablename__ = "estados_reclamo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    nombre_visible: Mapped[str] = mapped_column(String(80), nullable=False)
    orden_visual: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    esta_activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LoteImportacionSAC(BaseORM):
    """Auditoria de cada importacion de archivo Excel/CSV proveniente del SAC."""

    __tablename__ = "lotes_importacion_sac"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre_archivo: Mapped[str] = mapped_column(String(255), nullable=False)
    total_filas: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cantidad_insertados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cantidad_actualizados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cantidad_errores: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    detalle_errores_json: Mapped[list[Any]] = mapped_column(
        TIPO_JSON, default=list, nullable=False
    )
    importado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class ConfiguracionSistema(BaseORM):
    """Parametros dinamicos del sistema (Base Operativa, metas, SLA, estado SaaS)."""

    __tablename__ = "configuraciones_sistema"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clave: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    valor_json: Mapped[dict[str, Any]] = mapped_column(TIPO_JSON, nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, nullable=False
    )
