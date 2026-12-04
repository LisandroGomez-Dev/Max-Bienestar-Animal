import time
from typing import Any

_CACHE: dict[str, tuple[Any, float]] = {}


def obtener_cache(clave: str) -> Any | None:
    """Devuelve el valor cacheado si existe y no vencio su TTL."""
    entrada = _CACHE.get(clave)
    if entrada is None:
        return None
    valor, expira_en = entrada
    if time.monotonic() >= expira_en:
        _CACHE.pop(clave, None)
        return None
    return valor


def guardar_cache(clave: str, valor: Any, ttl_segundos: float = 60.0) -> None:
    """Guarda un valor en memoria con expiracion basada en reloj monotonico."""
    if clave not in _CACHE and len(_CACHE) >= 256:
        clave_antigua = next(iter(_CACHE))
        _CACHE.pop(clave_antigua, None)
    _CACHE[clave] = (valor, time.monotonic() + max(ttl_segundos, 0.0))


def invalidar_cache(*claves: str) -> None:
    """Elimina claves puntuales tras mutaciones de escritura."""
    for clave in claves:
        _CACHE.pop(clave, None)


def invalidar_prefijo_cache(*prefijos: str) -> None:
    """Elimina todas las claves cuyo nombre comienza con alguno de los prefijos dados."""
    for clave in [k for k in _CACHE if any(k.startswith(p) for p in prefijos)]:
        _CACHE.pop(clave, None)


def limpiar_cache_total() -> None:
    """Vacia completamente la cache en memoria (util para pruebas aisladas)."""
    _CACHE.clear()
