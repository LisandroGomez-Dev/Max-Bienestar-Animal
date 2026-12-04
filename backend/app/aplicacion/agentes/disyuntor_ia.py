import time
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import TypeVar

T = TypeVar("T")


class EstadoDisyuntor(StrEnum):
    """Estados del Circuit Breaker para llamadas a proveedores de IA."""

    CERRADO = "cerrado"
    ABIERTO = "abierto"
    SEMI_ABIERTO = "semi_abierto"


class DisyuntorProveedorIA:
    """Patron Circuit Breaker: protege al equipo en campo ante caidas o timeouts de Gemini."""

    def __init__(
        self,
        umbral_fallos: int = 3,
        tiempo_enfriamiento_segundos: float = 60.0,
    ) -> None:
        self.umbral_fallos = umbral_fallos
        self.tiempo_enfriamiento_segundos = tiempo_enfriamiento_segundos
        self.estado: EstadoDisyuntor = EstadoDisyuntor.CERRADO
        self.fallos_consecutivos: int = 0
        self.ultimo_fallo_ts: float = 0.0

    def permite_ejecucion(self) -> bool:
        """Indica si el disyuntor permite intentar una llamada al proveedor IA."""
        if self.estado == EstadoDisyuntor.CERRADO:
            return True
        if self.estado == EstadoDisyuntor.ABIERTO:
            transcurrido = time.monotonic() - self.ultimo_fallo_ts
            if transcurrido >= self.tiempo_enfriamiento_segundos:
                self.estado = EstadoDisyuntor.SEMI_ABIERTO
                return True
            return False
        return True

    def registrar_exito(self) -> None:
        self.fallos_consecutivos = 0
        self.estado = EstadoDisyuntor.CERRADO

    def registrar_fallo(self) -> None:
        self.fallos_consecutivos += 1
        self.ultimo_fallo_ts = time.monotonic()
        if self.fallos_consecutivos >= self.umbral_fallos:
            self.estado = EstadoDisyuntor.ABIERTO

    async def ejecutar_con_respaldo(
        self,
        operacion: Callable[[], Awaitable[T]],
    ) -> tuple[T | None, bool, str | None]:
        """Ejecuta la llamada IA si el disyuntor lo permite; caso contrario activa respaldo."""
        if not self.permite_ejecucion():
            return (
                None,
                True,
                "Disyuntor abierto por fallos previos del proveedor IA; ejecutando respaldo deterministico.",
            )
        try:
            resultado = await operacion()
            self.registrar_exito()
            return resultado, False, None
        except Exception as exc:
            self.registrar_fallo()
            return None, True, str(exc)
