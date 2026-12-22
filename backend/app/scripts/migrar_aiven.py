"""Script CLI para aplicar el esquema PostgreSQL + PostGIS consolidado en Aiven.io.

Uso:
    python -m app.scripts.migrar_aiven --url "postgres://avnadmin:...@...aivencloud.com:.../defaultdb?sslmode=require" --cargar-demo
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.nucleo.base_datos import crear_motor_async
from app.nucleo.configuracion import RUTA_RAIZ_REPO, obtener_configuracion
from app.scripts.cargar_datos_demo import cargar_dataset_demo_realista

RUTA_SQL_AIVEN = (
    RUTA_RAIZ_REPO / "supabase" / "migrations" / "aiven_postgres_esquema_completo.sql"
)


def _resumir_destino_seguro(url: str) -> str:
    """Devuelve esquema/host/puerto/base sin exponer credenciales."""
    partes = urlsplit(url)
    host = partes.hostname or "(desconocido)"
    puerto = f":{partes.port}" if partes.port else ""
    base = partes.path or ""
    return f"{partes.scheme}://{host}{puerto}{base}"


async def ejecutar_migracion_aiven(
    url_base_datos: str,
    cargar_demo: bool = False,
    ruta_sql: Path = RUTA_SQL_AIVEN,
) -> list[str]:
    """Aplica el SQL consolidado sobre PostgreSQL estandar y opcionalmente carga datos demo."""
    if not url_base_datos.startswith(("postgresql", "postgres://")):
        raise ValueError(
            "La URL proporcionada no corresponde a PostgreSQL (debe iniciar con postgres:// o postgresql://)."
        )
    if not ruta_sql.exists():
        raise FileNotFoundError(f"No se encontro el archivo SQL en: {ruta_sql}")

    sql_script = ruta_sql.read_text(encoding="utf-8")
    motor = crear_motor_async(url_base_datos)
    try:
        print(f"Conectando a {_resumir_destino_seguro(url_base_datos)} ...")
        async with motor.connect() as conexion:
            raw = await conexion.get_raw_connection()
            driver_conn = raw.driver_connection
            if driver_conn is None:
                raise RuntimeError("No se pudo obtener la conexion nativa asyncpg.")
            await driver_conn.execute(sql_script)

        async with motor.connect() as conexion:
            resultado = await conexion.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public' ORDER BY table_name"
                )
            )
            tablas = [fila[0] for fila in resultado.fetchall()]

        print(f"Esquema aplicado correctamente. Tablas en public ({len(tablas)}):")
        for nombre in tablas:
            print(f"  - {nombre}")

        if cargar_demo:
            fabrica = async_sessionmaker(
                bind=motor,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )
            async with fabrica() as sesion:
                cantidad = await cargar_dataset_demo_realista(sesion)
            print(f"Datos demo cargados correctamente. Registros creados: {cantidad}")

        return tablas
    finally:
        await motor.dispose()


def _parsear_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aplica el esquema consolidado PostgreSQL + PostGIS (Aiven.io)."
    )
    parser.add_argument(
        "--url",
        dest="url",
        default=None,
        help="Service URI de PostgreSQL (si se omite, usa DATABASE_URL).",
    )
    parser.add_argument(
        "--cargar-demo",
        action="store_true",
        help="Carga el dataset demo realista despues de crear el esquema.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parsear_argumentos(argv)
    url = args.url or os.getenv("DATABASE_URL") or obtener_configuracion().database_url
    try:
        asyncio.run(ejecutar_migracion_aiven(url, cargar_demo=args.cargar_demo))
        return 0
    except Exception as exc:
        print(f"Error al migrar base de datos: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
