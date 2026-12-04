import csv
import io
from typing import Any

from openpyxl import load_workbook

from app.dominio.puertos.puerto_importacion import (
    EstrategiaImportacionReclamos,
    ReclamoNormalizadoSAC,
)
from app.infraestructura.traductor_sac import TraductorDatosSAC


class EstrategiaImportacionExcelSAC(EstrategiaImportacionReclamos):
    """Lee archivos Excel (.xlsx) o CSV exportados del SAC y los limpia con TraductorDatosSAC."""

    def parsear_archivo(
        self,
        contenido_bytes: bytes,
        nombre_archivo: str,
    ) -> tuple[list[ReclamoNormalizadoSAC], list[dict[str, str]]]:
        nombre_lower = nombre_archivo.lower()
        if nombre_lower.endswith(".csv"):
            filas_crudas = self._leer_csv(contenido_bytes)
        elif nombre_lower.endswith((".xlsx", ".xlsm")):
            filas_crudas = self._leer_excel(contenido_bytes)
        else:
            raise ValueError("Formato no soportado. Subi un archivo .xlsx o .csv exportado del SAC.")

        normalizados: list[ReclamoNormalizadoSAC] = []
        errores: list[dict[str, str]] = []

        for indice, fila in enumerate(filas_crudas, start=2):
            if not any(v is not None and str(v).strip() != "" for v in fila.values()):
                continue
            try:
                normalizados.append(TraductorDatosSAC.normalizar_fila_cruda(fila))
            except Exception as exc:
                errores.append({"fila": str(indice), "error": str(exc)})

        return normalizados, errores

    @staticmethod
    def _leer_excel(contenido_bytes: bytes) -> list[dict[str, Any]]:
        libro = load_workbook(io.BytesIO(contenido_bytes), read_only=True, data_only=True)
        hoja = libro.active
        filas = list(hoja.iter_rows(values_only=True))
        if not filas:
            return []

        # Detectar fila de encabezados (en exportaciones del SAC puede haber titulo arriba)
        indice_header = 0
        for idx, row in enumerate(filas[:10]):
            celdas = [str(c or "").strip().lower() for c in row]
            if any("nro" in c or "contacto" in c or "barrio" in c for c in celdas):
                indice_header = idx
                break

        encabezados = [str(c or f"col_{i}").strip() for i, c in enumerate(filas[indice_header])]
        resultado: list[dict[str, Any]] = []
        for row in filas[indice_header + 1 :]:
            registro = {
                encabezados[i]: row[i] if i < len(row) else None
                for i in range(len(encabezados))
            }
            resultado.append(registro)
        return resultado

    @staticmethod
    def _leer_csv(contenido_bytes: bytes) -> list[dict[str, Any]]:
        texto = contenido_bytes.decode("utf-8-sig", errors="replace")
        muestra = texto[:2048]
        delimitador = ";" if muestra.count(";") > muestra.count(",") else ","
        lector = csv.DictReader(io.StringIO(texto), delimiter=delimitador)
        return [dict(fila) for fila in lector]
