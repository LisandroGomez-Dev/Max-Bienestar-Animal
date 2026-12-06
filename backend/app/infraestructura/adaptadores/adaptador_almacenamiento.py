import io
from pathlib import Path
from uuid import uuid4

import httpx
from PIL import Image

from app.dominio.puertos.puerto_almacenamiento import (
    PuertoAlmacenamientoEvidencias,
    ResultadoAlmacenamiento,
)
from app.nucleo.configuracion import obtener_configuracion

EXTENSIONES_POR_MIME = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/webm": ".webm",
    "audio/wav": ".wav",
    "application/pdf": ".pdf",
}


def _extension_segura_desde_mime(mime_type: str) -> str:
    """Devuelve una extension segura a partir de una lista blanca de MIME types."""
    base = (mime_type or "").split(";", 1)[0].strip().lower()
    return EXTENSIONES_POR_MIME.get(base, ".bin")


def optimizar_imagen_bytes(contenido_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    """Redimensiona y comprime imagenes a maximo 1280px JPEG para ahorrar storage y tokens."""
    if not mime_type.startswith("image/"):
        return contenido_bytes, mime_type

    try:
        imagen = Image.open(io.BytesIO(contenido_bytes))
        if imagen.mode in ("RGBA", "P"):
            imagen = imagen.convert("RGB")
        imagen.thumbnail((1280, 1280))
        salida = io.BytesIO()
        imagen.save(salida, format="JPEG", quality=82, optimize=True)
        return salida.getvalue(), "image/jpeg"
    except Exception:
        return contenido_bytes, mime_type


class AdaptadorAlmacenamientoLocalDemo(PuertoAlmacenamientoEvidencias):
    """Almacenamiento local seguro para demo y pruebas automatizadas."""

    def __init__(self, directorio_base: str | None = None) -> None:
        config = obtener_configuracion()
        self.directorio_base = Path(directorio_base or config.ruta_almacenamiento_local)
        self.directorio_base.mkdir(parents=True, exist_ok=True)

    async def guardar_evidencia(
        self,
        reclamo_id: int,
        visita_id: int,
        contenido_bytes: bytes,
        nombre_original: str,
        mime_type: str,
    ) -> ResultadoAlmacenamiento:
        bytes_finales, mime_final = optimizar_imagen_bytes(contenido_bytes, mime_type)
        extension = _extension_segura_desde_mime(mime_final)
        nombre_seguro = f"{uuid4().hex}{extension}"
        ruta_relativa = f"reclamo_{reclamo_id}/visita_{visita_id}/{nombre_seguro}"
        destino = self.directorio_base / ruta_relativa
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(bytes_finales)

        return ResultadoAlmacenamiento(
            ruta_almacenamiento=ruta_relativa,
            tamano_bytes=len(bytes_finales),
            nombre_archivo=nombre_original,
        )

    async def obtener_url_acceso_temporal(
        self,
        ruta_almacenamiento: str,
        expiracion_segundos: int = 3600,
    ) -> str:
        return f"/api/v1/reclamos/evidencias/archivo?ruta={ruta_almacenamiento}"


class AdaptadorAlmacenamientoSupabase(PuertoAlmacenamientoEvidencias):
    """Almacenamiento privado en Supabase Storage usando service_role en servidor y URLs firmadas."""

    def __init__(self) -> None:
        config = obtener_configuracion()
        self.supabase_url = config.supabase_url.rstrip("/")
        self.service_role_key = config.supabase_service_role_key
        self.bucket = config.supabase_storage_bucket

    async def guardar_evidencia(
        self,
        reclamo_id: int,
        visita_id: int,
        contenido_bytes: bytes,
        nombre_original: str,
        mime_type: str,
    ) -> ResultadoAlmacenamiento:
        bytes_finales, mime_final = optimizar_imagen_bytes(contenido_bytes, mime_type)
        extension = _extension_segura_desde_mime(mime_final)
        ruta_relativa = f"reclamo_{reclamo_id}/visita_{visita_id}/{uuid4().hex}{extension}"

        url_subida = f"{self.supabase_url}/storage/v1/object/{self.bucket}/{ruta_relativa}"
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
            "Content-Type": mime_final,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=20.0) as cliente:
            resp = await cliente.post(url_subida, content=bytes_finales, headers=headers)
            resp.raise_for_status()

        return ResultadoAlmacenamiento(
            ruta_almacenamiento=ruta_relativa,
            tamano_bytes=len(bytes_finales),
            nombre_archivo=nombre_original,
        )

    async def obtener_url_acceso_temporal(
        self,
        ruta_almacenamiento: str,
        expiracion_segundos: int = 3600,
    ) -> str:
        url_firma = f"{self.supabase_url}/storage/v1/object/sign/{self.bucket}/{ruta_almacenamiento}"
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            resp = await cliente.post(
                url_firma, json={"expiresIn": expiracion_segundos}, headers=headers
            )
            resp.raise_for_status()
            data = resp.json()
            signed_path = data.get("signedURL", "")
            return f"{self.supabase_url}/storage/v1{signed_path}"

    async def descargar_evidencia_bytes(self, ruta_almacenamiento: str) -> tuple[bytes, str] | None:
        """Descarga bytes y content-type de una evidencia privada usando service_role."""
        ruta_limpia = ruta_almacenamiento.lstrip("/")
        url_descarga = f"{self.supabase_url}/storage/v1/object/{self.bucket}/{ruta_limpia}"
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        async with httpx.AsyncClient(timeout=20.0) as cliente:
            resp = await cliente.get(url_descarga, headers=headers)
            if resp.status_code in (400, 404):
                return None
            resp.raise_for_status()
            mime = resp.headers.get("content-type", "application/octet-stream")
            return resp.content, mime


def crear_adaptador_almacenamiento() -> PuertoAlmacenamientoEvidencias:
    """Fabrica que selecciona Supabase Storage si hay credenciales o Local Demo en desarrollo."""
    config = obtener_configuracion()
    if (
        config.supabase_url
        and config.supabase_service_role_key
        and not config.supabase_service_role_key.startswith("reemplazar_")
    ):
        return AdaptadorAlmacenamientoSupabase()
    return AdaptadorAlmacenamientoLocalDemo()
