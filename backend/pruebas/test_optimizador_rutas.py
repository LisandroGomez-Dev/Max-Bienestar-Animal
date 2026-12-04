from app.dominio.puertos.puerto_rutas import (
    PuntoGeograficoOrigen,
    ReclamoCandidatoRuta,
)
from app.infraestructura.estrategias.estrategia_rutas_postgis import (
    EstrategiaVecinoMasCercanoDosOpt,
)


def test_optimizador_prioriza_urgencias_y_genera_links_google_maps() -> None:
    origen = PuntoGeograficoOrigen(
        direccion="Base Operativa Centro",
        latitud=-27.46921,
        longitud=-58.83063,
    )
    candidatos = [
        ReclamoCandidatoRuta(
            reclamo_id=1,
            numero_contacto_sac="625.100",
            categoria_nombre="Maltrato animal",
            peso_prioridad_categoria=6,
            barrio_nombre="LOMAS",
            calle="Sussini",
            altura="100",
            latitud=-27.47920,
            longitud=-58.78640,
            precision_ubicacion="centroide_barrio",
            requiere_respuesta_inmediata=False,
            cantidad_reiterados=0,
            horas_antiguedad=10.0,
        ),
        ReclamoCandidatoRuta(
            reclamo_id=2,
            numero_contacto_sac="625.619",
            categoria_nombre="Razas Peligrosas",
            peso_prioridad_categoria=10,
            barrio_nombre="DR. MONTAÑA",
            calle="Calle 518",
            altura="S/N",
            latitud=-27.51889,
            longitud=-58.79011,
            precision_ubicacion="exacta_sac",
            requiere_respuesta_inmediata=True,
            cantidad_reiterados=2,
            horas_antiguedad=30.0,
        ),
        ReclamoCandidatoRuta(
            reclamo_id=3,
            numero_contacto_sac="623.419",
            categoria_nombre="Maltrato animal",
            peso_prioridad_categoria=8,
            barrio_nombre="GALVAN",
            calle="Pago Largo",
            altura="2576",
            latitud=-27.48505,
            longitud=-58.85161,
            precision_ubicacion="exacta_sac",
            requiere_respuesta_inmediata=True,
            cantidad_reiterados=0,
            horas_antiguedad=24.0,
        ),
        ReclamoCandidatoRuta(
            reclamo_id=4,
            numero_contacto_sac="625.999",
            categoria_nombre="Abandono de animales",
            peso_prioridad_categoria=5,
            barrio_nombre="",
            calle="Sin calle",
            altura="S/N",
            latitud=None,
            longitud=None,
            precision_ubicacion="sin_ubicacion",
            requiere_respuesta_inmediata=False,
            cantidad_reiterados=0,
            horas_antiguedad=2.0,
        ),
    ]

    estrategia = EstrategiaVecinoMasCercanoDosOpt()
    resultado = estrategia.calcular_ruta(origen=origen, candidatos=candidatos, maximo_paradas=2)

    assert len(resultado.paradas) == 2
    assert resultado.reclamos_sin_coordenadas == ["625.999"]
    numeros_seleccionados = {p.numero_contacto_sac for p in resultado.paradas}
    assert numeros_seleccionados == {"625.619", "623.419"}
    assert resultado.distancia_total_km > 0
    assert all(p.enlace_google_maps.startswith("https://www.google.com/maps") for p in resultado.paradas)


def test_optimizador_corredor_no_saltea_vecinos_y_held_karp_supera_greedy() -> None:
    origen = PuntoGeograficoOrigen(
        direccion="Base Centro",
        latitud=-27.47000,
        longitud=-58.83000,
    )
    # Grupo cercano al origen (en un mismo barrio) vs un caso muy lejos al otro extremo
    candidatos = [
        ReclamoCandidatoRuta(
            reclamo_id=10,
            numero_contacto_sac="626.010",
            categoria_nombre="Maltrato animal",
            peso_prioridad_categoria=6,
            barrio_nombre="CENTRO",
            calle="Junin",
            altura="100",
            latitud=-27.47100,
            longitud=-58.82800,
            precision_ubicacion="exacta_sac",
            requiere_respuesta_inmediata=False,
            cantidad_reiterados=0,
            horas_antiguedad=5.0,
        ),
        ReclamoCandidatoRuta(
            reclamo_id=11,
            numero_contacto_sac="626.011",
            categoria_nombre="Maltrato animal",
            peso_prioridad_categoria=6,
            barrio_nombre="CENTRO",
            calle="Junin",
            altura="200",
            latitud=-27.47200,
            longitud=-58.82600,
            precision_ubicacion="exacta_sac",
            requiere_respuesta_inmediata=False,
            cantidad_reiterados=0,
            horas_antiguedad=4.0,
        ),
        ReclamoCandidatoRuta(
            reclamo_id=12,
            numero_contacto_sac="626.012",
            categoria_nombre="Maltrato animal",
            peso_prioridad_categoria=6,
            barrio_nombre="CENTRO",
            calle="Junin",
            altura="300",
            latitud=-27.47300,
            longitud=-58.82400,
            precision_ubicacion="exacta_sac",
            requiere_respuesta_inmediata=False,
            cantidad_reiterados=0,
            horas_antiguedad=3.0,
        ),
        ReclamoCandidatoRuta(
            reclamo_id=99,
            numero_contacto_sac="626.099",
            categoria_nombre="Maltrato animal",
            peso_prioridad_categoria=8,
            barrio_nombre="PERIFERIA LEJANA",
            calle="Ruta 12",
            altura="S/N",
            latitud=-27.58000,
            longitud=-58.71000,
            precision_ubicacion="exacta_sac",
            requiere_respuesta_inmediata=True,
            cantidad_reiterados=3,
            horas_antiguedad=120.0,
        ),
    ]

    estrategia = EstrategiaVecinoMasCercanoDosOpt()
    resultado_barrio = estrategia.calcular_ruta(
        origen=origen,
        candidatos=candidatos,
        maximo_paradas=3,
        modo_cercania_estricta=True,
    )
    assert [p.numero_contacto_sac for p in resultado_barrio.paradas] == [
        "626.010",
        "626.011",
        "626.012",
    ]
    assert resultado_barrio.estrategia_utilizada == "corredor_tsp_exacto_held_karp"
    assert resultado_barrio.distancia_total_km < 1.5

    # Tambien verificar en ruta general que no saltea vecinos cercanos por un lejano fuera de corredor
    resultado_general = estrategia.calcular_ruta(
        origen=origen,
        candidatos=candidatos,
        maximo_paradas=3,
        modo_cercania_estricta=False,
    )
    assert "626.099" not in {p.numero_contacto_sac for p in resultado_general.paradas}
