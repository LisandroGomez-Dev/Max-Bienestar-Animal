from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class PuntoGeograficoOrigen:
    """Punto de partida para el calculo de la ruta (Base Operativa o GPS en vivo)."""

    direccion: str
    latitud: float
    longitud: float


@dataclass(frozen=True)
class ReclamoCandidatoRuta:
    """Datos minimos requeridos para priorizar y secuenciar una parada."""

    reclamo_id: int
    numero_contacto_sac: str
    categoria_nombre: str
    peso_prioridad_categoria: int
    barrio_nombre: str
    calle: str
    altura: str
    latitud: float | None
    longitud: float | None
    precision_ubicacion: str
    requiere_respuesta_inmediata: bool
    cantidad_reiterados: int
    horas_antiguedad: float


@dataclass(frozen=True)
class ParadaCalculada:
    """Parada optimizada con su orden, distancia incremental y enlace a mapa."""

    reclamo_id: int
    numero_contacto_sac: str
    orden_parada: int
    distancia_desde_anterior_km: float
    puntaje_prioridad: float
    enlace_google_maps: str


@dataclass(frozen=True)
class ResultadoOptimizacionRuta:
    """Salida deterministica del algoritmo de ruteo."""

    origen: PuntoGeograficoOrigen
    paradas: list[ParadaCalculada]
    reclamos_sin_coordenadas: list[str]
    distancia_total_km: float
    estrategia_utilizada: str


class EstrategiaOptimizacionRuta(ABC):
    """Patron Estrategia para intercambiar algoritmos de calculo de rutas."""

    @abstractmethod
    def calcular_ruta(
        self,
        origen: PuntoGeograficoOrigen,
        candidatos: list[ReclamoCandidatoRuta],
        maximo_paradas: int = 8,
        modo_cercania_estricta: bool = False,
    ) -> ResultadoOptimizacionRuta:
        """Selecciona y ordena las paradas optimas sin consumir tokens de IA."""
