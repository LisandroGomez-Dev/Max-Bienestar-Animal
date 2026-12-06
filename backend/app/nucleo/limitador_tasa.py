import logging
from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import Request

logger_seguridad = logging.getLogger("bienestar.seguridad")


def obtener_ip_cliente(request: Request) -> str:
    """Obtiene la IP real del cliente respetando X-Forwarded-For sin confiar en cadenas malformadas."""
    xff = request.headers.get("X-Forwarded-For")
    if xff:
        primer_salto = xff.split(",", 1)[0].strip()
        if primer_salto:
            return primer_salto[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "desconocido"


def enmascarar_telefono(telefono: str | None) -> str:
    """Enmascara telefonos para evitar filtrar PII en logs operativos."""
    limpio = (telefono or "").strip()
    if len(limpio) <= 4:
        return "***"
    return f"***{limpio[-4:]}"


class LimitadorTasaMemoria:
    """Limitador de tasa por ventana deslizante en memoria para endpoints criticos."""

    def __init__(self) -> None:
        self._eventos: dict[str, deque[float]] = defaultdict(deque)
        self._candado = Lock()

    def verificar_y_registrar(
        self,
        clave: str,
        max_intentos: int,
        ventana_segundos: int,
    ) -> tuple[bool, int]:
        """Registra un intento y retorna (permitido, retry_after_segundos)."""
        ahora = monotonic()
        limite_inferior = ahora - ventana_segundos
        with self._candado:
            cola = self._eventos[clave]
            while cola and cola[0] <= limite_inferior:
                cola.popleft()
            if len(cola) >= max_intentos:
                retry_after = max(1, int(cola[0] + ventana_segundos - ahora) + 1)
                return False, retry_after
            cola.append(ahora)
            return True, 0

    def limpiar(self) -> None:
        """Limpia los contadores en memoria (uso en pruebas automatizadas)."""
        with self._candado:
            self._eventos.clear()


limitador_tasa = LimitadorTasaMemoria()
