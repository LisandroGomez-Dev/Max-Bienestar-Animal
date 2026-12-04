from app.infraestructura.traductor_sac import (
    TraductorDatosSAC,
    extraer_coordenadas_texto,
    extraer_telefono_texto,
    normalizar_texto_clave,
)


def test_extraer_coordenadas_y_telefono_casos_reales_sac() -> None:
    nota_galvan = "-27.485053612048947, -58.8516106558240 teléfono: 5493794115076"
    lat, lng = extraer_coordenadas_texto(nota_galvan)
    tel = extraer_telefono_texto(nota_galvan)

    assert lat is not None and abs(lat - (-27.4850536)) < 1e-5
    assert lng is not None and abs(lng - (-58.8516106)) < 1e-5
    assert tel == "5493794115076"

    nota_montana = "calle 518 y Roberto Giusti del Barrio Dr. Montaña -27.5188889, -58.7901135"
    lat_m, lng_m = extraer_coordenadas_texto(nota_montana)
    assert lat_m is not None and abs(lat_m - (-27.5188889)) < 1e-5
    assert lng_m is not None and abs(lng_m - (-58.7901135)) < 1e-5
    assert extraer_telefono_texto(nota_montana) is None


def test_normalizar_fila_cruda_con_telefono_sin_coordenadas() -> None:
    fila = {
        "Nro. Cto.": "625.650",
        "Descr. tipo contacto": "Reclamo",
        "Fecha hora contacto": "30/11/2026 09:06:12",
        "Descripción": "Maltrato animal",
        "Descr. adicional": "Perro mordedor robusto color oscuro mestizo",
        "Barrio": "Lomas",
        "Calle": "MIGUEL SUSSINI",
        "Altura": "S/N",
        "Datos adicionales": "SRA MARIA ROMERO 3795328687. pablo sexto y sussini barrio lomas.",
        "Rta. Inmediata": "SI",
        "Cant.": 2,
    }

    norm = TraductorDatosSAC.normalizar_fila_cruda(fila)
    assert norm.numero_contacto_sac == "625.650"
    assert norm.barrio_nombre == "LOMAS"
    assert norm.telefono_extraido == "3795328687"
    assert norm.latitud is None
    assert norm.precision_ubicacion == "sin_ubicacion"
    assert norm.requiere_respuesta_inmediata is True
    assert norm.cantidad_reiterados == 2
    assert normalizar_texto_clave("DR. MONTAÑA") == "dr. montana"
