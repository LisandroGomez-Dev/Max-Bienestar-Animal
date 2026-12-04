import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

from app.dominio.puertos.puerto_importacion import ReclamoNormalizadoSAC


PATRON_COORDENADAS = re.compile(
    r"(-?\d{1,2}\.\d{3,})\s*[,;\s]+\s*(-?\d{1,3}\.\d{3,})"
)
PATRON_TELEFONO = re.compile(
    r"(?:tel[eé]fono[:\s]*)?(\+?54\s*9?\s*3\d{2,3}[\s-]?\d{6,7}|\b379\d{7}\b|\b\d{10,13}\b)",
    re.IGNORECASE,
)


def normalizar_texto_clave(texto: str | None) -> str:
    """Elimina tildes, espacios redundantes y convierte a minusculas para matching."""
    limpio = " ".join((texto or "").strip().split())
    sin_tildes = "".join(
        c
        for c in unicodedata.normalize("NFD", limpio)
        if unicodedata.category(c) != "Mn"
    )
    return sin_tildes.lower()


def extraer_coordenadas_texto(texto: str | None) -> tuple[float | None, float | None]:
    """Extrae latitud y longitud validas desde texto libre como Datos adicionales del SAC."""
    if not texto:
        return None, None
    coincidencia = PATRON_COORDENADAS.search(texto)
    if not coincidencia:
        return None, None
    try:
        lat = float(coincidencia.group(1))
        lng = float(coincidencia.group(2))
    except ValueError:
        return None, None

    if -90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0:
        return lat, lng
    return None, None


def extraer_telefono_texto(texto: str | None) -> str | None:
    """Extrae el primer numero de telefono valido presente en notas adicionales."""
    if not texto:
        return None
    # Quitar coordenadas antes de buscar telefono para no confundir decimales largos
    sin_coords = PATRON_COORDENADAS.sub(" ", texto)
    coincidencia = PATRON_TELEFONO.search(sin_coords)
    if not coincidencia:
        return None
    digitos = re.sub(r"\D", "", coincidencia.group(1))
    if 8 <= len(digitos) <= 15:
        return digitos
    return None


def parsear_fecha_sac(valor: Any) -> datetime | None:
    """Convierte fechas de formato argentino SAC (DD/MM/YYYY HH:MM:SS) o ISO a UTC."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            return valor.replace(tzinfo=timezone.utc)
        return valor.astimezone(timezone.utc)

    texto = str(valor).strip()
    if not texto:
        return None

    formatos = (
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    )
    for fmt in formatos:
        try:
            dt = datetime.strptime(texto, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    try:
        dt_iso = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        if dt_iso.tzinfo is None:
            return dt_iso.replace(tzinfo=timezone.utc)
        return dt_iso.astimezone(timezone.utc)
    except ValueError:
        return None


def parsear_booleano_sac(valor: Any) -> bool:
    """Interpreta flags booleanos o iconos textuales de Respuesta Inmediata."""
    if isinstance(valor, bool):
        return valor
    texto = normalizar_texto_clave(str(valor or ""))
    return texto in {"1", "true", "si", "s", "urgente", "inmediata", "alta", "x"}


class TraductorDatosSAC:
    """Capa Anticorrupcion (DDD): limpia y normaliza registros crudos del SAC."""

    MAPA_ALIAS_COLUMNAS: dict[str, str] = {
        "nro. cto.": "numero_contacto_sac",
        "nro cto": "numero_contacto_sac",
        "nro_cto": "numero_contacto_sac",
        "numero_contacto": "numero_contacto_sac",
        "numero_contacto_sac": "numero_contacto_sac",
        "descr. tipo contacto": "tipo_contacto",
        "tipo contacto": "tipo_contacto",
        "tipo_contacto": "tipo_contacto",
        "fecha hora contacto": "fecha_hora_contacto",
        "fecha_hora_contacto": "fecha_hora_contacto",
        "descripcion": "categoria_nombre",
        "problema": "categoria_nombre",
        "categoria": "categoria_nombre",
        "descr. adicional": "descripcion_ciudadano",
        "descripcion adicional": "descripcion_ciudadano",
        "descripcion_ciudadano": "descripcion_ciudadano",
        "barrio": "barrio_nombre",
        "calle": "calle",
        "altura": "altura",
        "datos adicionales": "datos_adicionales_ubicacion",
        "datos_adicionales_ubicacion": "datos_adicionales_ubicacion",
        "fecha hora asignacion": "fecha_hora_asignacion_sac",
        "fecha_hora_asignacion_sac": "fecha_hora_asignacion_sac",
        "visualizado": "fecha_hora_visualizado_sac",
        "fecha_hora_visualizado_sac": "fecha_hora_visualizado_sac",
        "reiterados fecha": "fecha_ultimo_reiterado",
        "fecha reiterados": "fecha_ultimo_reiterado",
        "cant.": "cantidad_reiterados",
        "cant": "cantidad_reiterados",
        "cantidad_reiterados": "cantidad_reiterados",
        "gestor asignado": "codigo_gestor_asignado",
        "codigo_gestor_asignado": "codigo_gestor_asignado",
        "rta. inmediata": "requiere_respuesta_inmediata",
        "rta inmediata": "requiere_respuesta_inmediata",
        "respuesta inmediata": "requiere_respuesta_inmediata",
        "requiere_respuesta_inmediata": "requiere_respuesta_inmediata",
        "latitud": "latitud",
        "longitud": "longitud",
    }

    @classmethod
    def normalizar_fila_cruda(cls, fila_cruda: dict[str, Any]) -> ReclamoNormalizadoSAC:
        """Transforma un diccionario proveniente del SAC en una entidad limpia de dominio."""
        canonica: dict[str, Any] = {}
        for clave_orig, valor in fila_cruda.items():
            clave_norm = normalizar_texto_clave(str(clave_orig))
            campo_destino = cls.MAPA_ALIAS_COLUMNAS.get(clave_norm, clave_norm)
            canonica[campo_destino] = valor

        numero_contacto = str(canonica.get("numero_contacto_sac") or "").strip()
        if not numero_contacto:
            raise ValueError("La fila no contiene 'Nro. Cto.' / 'numero_contacto_sac'.")

        datos_adicionales = str(canonica.get("datos_adicionales_ubicacion") or "").strip()
        descripcion_ciudadano = str(canonica.get("descripcion_ciudadano") or "").strip()

        lat = _parsear_float(canonica.get("latitud"))
        lng = _parsear_float(canonica.get("longitud"))
        precision = "sin_ubicacion"

        if lat is not None and lng is not None:
            precision = "exacta_sac"
        else:
            lat_extraida, lng_extraida = extraer_coordenadas_texto(datos_adicionales)
            if lat_extraida is None or lng_extraida is None:
                lat_extraida, lng_extraida = extraer_coordenadas_texto(descripcion_ciudadano)
            if lat_extraida is not None and lng_extraida is not None:
                lat, lng = lat_extraida, lng_extraida
                precision = "exacta_sac"

        telefono = (
            extraer_telefono_texto(datos_adicionales)
            or extraer_telefono_texto(descripcion_ciudadano)
        )

        fecha_contacto = parsear_fecha_sac(canonica.get("fecha_hora_contacto")) or datetime.now(
            timezone.utc
        )

        try:
            cantidad_reiterados = max(0, int(float(canonica.get("cantidad_reiterados") or 0)))
        except (TypeError, ValueError):
            cantidad_reiterados = 0

        categoria_nombre = str(canonica.get("categoria_nombre") or "Maltrato animal").strip()
        barrio_nombre = str(canonica.get("barrio_nombre") or "").strip().upper()
        calle = str(canonica.get("calle") or "").strip()
        altura = str(canonica.get("altura") or "S/N").strip() or "S/N"

        return ReclamoNormalizadoSAC(
            numero_contacto_sac=numero_contacto,
            tipo_contacto=str(canonica.get("tipo_contacto") or "Reclamo").strip() or "Reclamo",
            codigo_gestor_asignado=str(canonica.get("codigo_gestor_asignado") or "320").strip()
            or "320",
            fecha_hora_contacto=fecha_contacto,
            fecha_hora_asignacion_sac=parsear_fecha_sac(
                canonica.get("fecha_hora_asignacion_sac")
            ),
            fecha_hora_visualizado_sac=parsear_fecha_sac(
                canonica.get("fecha_hora_visualizado_sac")
            ),
            categoria_nombre=categoria_nombre or "Maltrato animal",
            descripcion_ciudadano=descripcion_ciudadano,
            barrio_nombre=barrio_nombre,
            calle=calle,
            altura=altura,
            datos_adicionales_ubicacion=datos_adicionales,
            telefono_extraido=telefono,
            latitud=lat,
            longitud=lng,
            precision_ubicacion=precision,
            requiere_respuesta_inmediata=parsear_booleano_sac(
                canonica.get("requiere_respuesta_inmediata")
            ),
            cantidad_reiterados=cantidad_reiterados,
            fecha_ultimo_reiterado=parsear_fecha_sac(canonica.get("fecha_ultimo_reiterado")),
        )


def _parsear_float(valor: Any) -> float | None:
    if valor is None or valor == "":
        return None
    try:
        return float(str(valor).replace(",", ".").strip())
    except ValueError:
        return None
