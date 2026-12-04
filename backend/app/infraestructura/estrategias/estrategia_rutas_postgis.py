import math
from urllib.parse import quote

from app.dominio.puertos.puerto_rutas import (
    EstrategiaOptimizacionRuta,
    ParadaCalculada,
    PuntoGeograficoOrigen,
    ReclamoCandidatoRuta,
    ResultadoOptimizacionRuta,
)


RADIO_TIERRA_KM = 6371.0


def calcular_distancia_haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Calcula distancia geodesica en kilometros entre dos coordenadas WGS84 (0 tokens)."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return RADIO_TIERRA_KM * c


def calcular_puntaje_prioridad(
    candidato: ReclamoCandidatoRuta,
    distancia_desde_origen_km: float,
) -> float:
    """Pondera urgencia, categoria, reiterados, antiguedad y cercania al punto de partida."""
    puntaje = float(candidato.peso_prioridad_categoria * 3.0)
    if candidato.requiere_respuesta_inmediata:
        puntaje += 50.0
    puntaje += min(candidato.cantidad_reiterados * 8.0, 32.0)
    puntaje += min(max(candidato.horas_antiguedad, 0.0) / 6.0, 20.0)
    # Penalizacion suave por distancia para balancear urgencia con proximidad geografica
    puntaje -= distancia_desde_origen_km * 1.5
    return round(puntaje, 2)


def construir_enlace_google_maps(latitud: float, longitud: float) -> str:
    """Construye enlace directo de navegacion en Google Maps."""
    return f"https://www.google.com/maps/search/?api=1&query={latitud:.6f},{longitud:.6f}"


def construir_enlace_ruta_completa_google_maps(
    origen_lat: float,
    origen_lon: float,
    destinos: list[tuple[float, float]],
) -> str:
    """Construye un enlace unico de Google Maps con origen, waypoints y destino final."""
    if not destinos:
        return ""
    origin = f"{origen_lat:.6f},{origen_lon:.6f}"
    dest = f"{destinos[-1][0]:.6f},{destinos[-1][1]:.6f}"
    if len(destinos) == 1:
        return (
            f"https://www.google.com/maps/dir/?api=1"
            f"&origin={origin}&destination={dest}&travelmode=driving"
        )
    waypoints = "|".join(f"{lat:.6f},{lon:.6f}" for lat, lon in destinos[:-1])
    return (
        f"https://www.google.com/maps/dir/?api=1"
        f"&origin={origin}&destination={dest}"
        f"&waypoints={quote(waypoints, safe=',')}&travelmode=driving"
    )


class EstrategiaVecinoMasCercanoDosOpt(EstrategiaOptimizacionRuta):
    """Estrategia deterministica: seleccion espacial por corredor y Open TSP exacto (Held-Karp)."""

    NOMBRE_ESTRATEGIA = "corredor_tsp_exacto_held_karp"
    LIMITE_HELD_KARP = 12

    def calcular_ruta(
        self,
        origen: PuntoGeograficoOrigen,
        candidatos: list[ReclamoCandidatoRuta],
        maximo_paradas: int = 8,
        modo_cercania_estricta: bool = False,
    ) -> ResultadoOptimizacionRuta:
        con_coords: list[tuple[ReclamoCandidatoRuta, float]] = []
        sin_coords: list[str] = []

        for c in candidatos:
            if c.latitud is None or c.longitud is None:
                sin_coords.append(c.numero_contacto_sac)
                continue
            dist_origen = calcular_distancia_haversine_km(
                origen.latitud, origen.longitud, c.latitud, c.longitud
            )
            puntaje = calcular_puntaje_prioridad(c, dist_origen)
            con_coords.append((c, puntaje))

        if not con_coords:
            return ResultadoOptimizacionRuta(
                origen=origen,
                paradas=[],
                reclamos_sin_coordenadas=sin_coords,
                distancia_total_km=0.0,
                estrategia_utilizada=self.NOMBRE_ESTRATEGIA,
            )

        # 1. Seleccion espacial rigurosa hasta maximo_paradas sin saltear casos cercanos en el corredor
        seleccionados = self._seleccionar_por_corredor_espacial(
            origen=origen,
            con_coords=con_coords,
            maximo_paradas=maximo_paradas,
            modo_cercania_estricta=modo_cercania_estricta,
        )

        # 2. Ordenamiento optimo Open TSP (Camino Hamiltoniano minimo desde origen fijo)
        if len(seleccionados) <= self.LIMITE_HELD_KARP:
            ruta_ordenada = self._optimizar_tsp_abierto_held_karp(origen, seleccionados)
        else:
            ruta_ordenada = self._ordenar_greedy_y_dos_opt(origen, seleccionados)

        # 3. Armar paradas finales con distancias incrementales
        paradas_finales: list[ParadaCalculada] = []
        distancia_total = 0.0
        lat_prev, lon_prev = origen.latitud, origen.longitud

        for orden, (reclamo, puntaje) in enumerate(ruta_ordenada, start=1):
            assert reclamo.latitud is not None and reclamo.longitud is not None
            tramo = calcular_distancia_haversine_km(
                lat_prev, lon_prev, reclamo.latitud, reclamo.longitud
            )
            tramo_redondeado = round(tramo, 2)
            distancia_total += tramo
            paradas_finales.append(
                ParadaCalculada(
                    reclamo_id=reclamo.reclamo_id,
                    numero_contacto_sac=reclamo.numero_contacto_sac,
                    orden_parada=orden,
                    distancia_desde_anterior_km=tramo_redondeado,
                    puntaje_prioridad=puntaje,
                    enlace_google_maps=construir_enlace_google_maps(
                        reclamo.latitud, reclamo.longitud
                    ),
                )
            )
            lat_prev, lon_prev = reclamo.latitud, reclamo.longitud

        return ResultadoOptimizacionRuta(
            origen=origen,
            paradas=paradas_finales,
            reclamos_sin_coordenadas=sin_coords,
            distancia_total_km=round(distancia_total, 2),
            estrategia_utilizada=self.NOMBRE_ESTRATEGIA,
        )

    @staticmethod
    def _seleccionar_por_corredor_espacial(
        origen: PuntoGeograficoOrigen,
        con_coords: list[tuple[ReclamoCandidatoRuta, float]],
        maximo_paradas: int,
        modo_cercania_estricta: bool,
    ) -> list[tuple[ReclamoCandidatoRuta, float]]:
        if len(con_coords) <= maximo_paradas:
            return list(con_coords)

        pendientes = list(con_coords)
        seleccionados: list[tuple[ReclamoCandidatoRuta, float]] = []
        lat_actual, lon_actual = origen.latitud, origen.longitud

        while pendientes and len(seleccionados) < maximo_paradas:
            mejor_idx = 0
            mejor_costo = float("inf")
            for idx, (cand, _puntaje) in enumerate(pendientes):
                assert cand.latitud is not None and cand.longitud is not None
                dist = calcular_distancia_haversine_km(
                    lat_actual, lon_actual, cand.latitud, cand.longitud
                )
                if modo_cercania_estricta:
                    costo = dist - (0.15 if cand.requiere_respuesta_inmediata else 0.0)
                else:
                    costo = (
                        dist
                        - (4.0 if cand.requiere_respuesta_inmediata else 0.0)
                        - min(cand.cantidad_reiterados * 0.4, 1.2)
                        - (cand.peso_prioridad_categoria * 0.05)
                    )
                if costo < mejor_costo:
                    mejor_costo = costo
                    mejor_idx = idx

            elegido = pendientes.pop(mejor_idx)
            seleccionados.append(elegido)
            assert elegido[0].latitud is not None and elegido[0].longitud is not None
            lat_actual = elegido[0].latitud
            lon_actual = elegido[0].longitud

        return seleccionados

    @staticmethod
    def _optimizar_tsp_abierto_held_karp(
        origen: PuntoGeograficoOrigen,
        seleccionados: list[tuple[ReclamoCandidatoRuta, float]],
    ) -> list[tuple[ReclamoCandidatoRuta, float]]:
        k = len(seleccionados)
        if k <= 1:
            return list(seleccionados)

        coords = [
            (item[0].latitud or 0.0, item[0].longitud or 0.0) for item in seleccionados
        ]
        dist_origen = [
            calcular_distancia_haversine_km(origen.latitud, origen.longitud, lat, lon)
            for lat, lon in coords
        ]
        dist_entre = [
            [
                calcular_distancia_haversine_km(
                    coords[i][0], coords[i][1], coords[j][0], coords[j][1]
                )
                for j in range(k)
            ]
            for i in range(k)
        ]

        inf = float("inf")
        total_masks = 1 << k
        dp = [[inf] * k for _ in range(total_masks)]
        padre = [[-1] * k for _ in range(total_masks)]

        for i in range(k):
            dp[1 << i][i] = dist_origen[i]

        for mask in range(1, total_masks):
            for ultimo in range(k):
                if not (mask & (1 << ultimo)):
                    continue
                costo_actual = dp[mask][ultimo]
                if costo_actual == inf:
                    continue
                faltantes = (total_masks - 1) ^ mask
                sub = faltantes
                while sub:
                    lsb = sub & -sub
                    siguiente = lsb.bit_length() - 1
                    sub ^= lsb
                    nueva_mask = mask | lsb
                    nuevo_costo = costo_actual + dist_entre[ultimo][siguiente]
                    if nuevo_costo < dp[nueva_mask][siguiente]:
                        dp[nueva_mask][siguiente] = nuevo_costo
                        padre[nueva_mask][siguiente] = ultimo

        mask_completo = total_masks - 1
        ultimo_optimo = min(range(k), key=lambda i: dp[mask_completo][i])

        orden_indices: list[int] = []
        mask_cursor = mask_completo
        nodo_cursor = ultimo_optimo
        while nodo_cursor != -1:
            orden_indices.append(nodo_cursor)
            prev = padre[mask_cursor][nodo_cursor]
            mask_cursor ^= 1 << nodo_cursor
            nodo_cursor = prev

        orden_indices.reverse()
        return [seleccionados[i] for i in orden_indices]

    def _ordenar_greedy_y_dos_opt(
        self,
        origen: PuntoGeograficoOrigen,
        seleccionados: list[tuple[ReclamoCandidatoRuta, float]],
    ) -> list[tuple[ReclamoCandidatoRuta, float]]:
        pendientes = list(seleccionados)
        ruta_ordenada: list[tuple[ReclamoCandidatoRuta, float]] = []
        lat_actual, lon_actual = origen.latitud, origen.longitud

        while pendientes:
            indice_mas_cercano = min(
                range(len(pendientes)),
                key=lambda idx: calcular_distancia_haversine_km(
                    lat_actual,
                    lon_actual,
                    pendientes[idx][0].latitud or 0.0,
                    pendientes[idx][0].longitud or 0.0,
                ),
            )
            elegido = pendientes.pop(indice_mas_cercano)
            ruta_ordenada.append(elegido)
            lat_actual = elegido[0].latitud or lat_actual
            lon_actual = elegido[0].longitud or lon_actual

        return self._optimizar_dos_opt(origen, ruta_ordenada)

    def _optimizar_dos_opt(
        self,
        origen: PuntoGeograficoOrigen,
        ruta: list[tuple[ReclamoCandidatoRuta, float]],
    ) -> list[tuple[ReclamoCandidatoRuta, float]]:
        if len(ruta) < 3:
            return ruta

        mejor = list(ruta)
        mejor_distancia = self._longitud_ruta(origen, mejor)
        mejoro = True

        while mejoro:
            mejoro = False
            for i in range(len(mejor) - 1):
                for j in range(i + 1, len(mejor)):
                    candidata = mejor[:i] + list(reversed(mejor[i : j + 1])) + mejor[j + 1 :]
                    distancia_candidata = self._longitud_ruta(origen, candidata)
                    if distancia_candidata + 1e-6 < mejor_distancia:
                        mejor = candidata
                        mejor_distancia = distancia_candidata
                        mejoro = True
        return mejor

    @staticmethod
    def _longitud_ruta(
        origen: PuntoGeograficoOrigen,
        ruta: list[tuple[ReclamoCandidatoRuta, float]],
    ) -> float:
        total = 0.0
        lat_prev, lon_prev = origen.latitud, origen.longitud
        for reclamo, _ in ruta:
            assert reclamo.latitud is not None and reclamo.longitud is not None
            total += calcular_distancia_haversine_km(
                lat_prev, lon_prev, reclamo.latitud, reclamo.longitud
            )
            lat_prev, lon_prev = reclamo.latitud, reclamo.longitud
        return total
