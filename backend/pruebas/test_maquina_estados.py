import pytest

from app.dominio.maquina_estados import (
    CodigoEstadoReclamo,
    EstadoCierreWhatsApp,
    MaquinaDeEstadosCierreWhatsApp,
    MaquinaDeEstadosReclamo,
)
from app.nucleo.excepciones import ErrorEstadoInvalido, ErrorValidacionCierre


def test_transiciones_validas_e_invalidas_reclamo() -> None:
    MaquinaDeEstadosReclamo.validar_transicion(
        CodigoEstadoReclamo.PENDIENTE, CodigoEstadoReclamo.EN_PROCESO
    )
    MaquinaDeEstadosReclamo.validar_transicion(
        CodigoEstadoReclamo.PENDIENTE, CodigoEstadoReclamo.EN_REVISION
    )
    MaquinaDeEstadosReclamo.validar_transicion(
        CodigoEstadoReclamo.EN_PROCESO, CodigoEstadoReclamo.SOLUCIONADO
    )
    MaquinaDeEstadosReclamo.validar_transicion(
        CodigoEstadoReclamo.EN_REVISION, CodigoEstadoReclamo.PENDIENTE
    )

    codigos = {e.value for e in CodigoEstadoReclamo}
    assert codigos == {"pendiente", "en_proceso", "en_revision", "solucionado"}

    with pytest.raises(ErrorEstadoInvalido):
        MaquinaDeEstadosReclamo.validar_transicion(
            CodigoEstadoReclamo.PENDIENTE, CodigoEstadoReclamo.SOLUCIONADO
        )


def test_cierre_exige_descripcion_obligatoria_y_confirmacion_hitl() -> None:
    # Rechazar descripcion vacia o muy corta
    with pytest.raises(ErrorValidacionCierre):
        MaquinaDeEstadosCierreWhatsApp.validar_puede_solicitar_confirmacion(
            EstadoCierreWhatsApp.SIN_CIERRE, "ok"
        )

    # Descripcion valida sin fotos permitida
    desc = MaquinaDeEstadosCierreWhatsApp.validar_puede_solicitar_confirmacion(
        EstadoCierreWhatsApp.RECOLECTANDO_EVIDENCIA,
        "Se constato animal en buen estado con agua y sombra, se notifico al responsable.",
    )
    assert len(desc) >= 10

    # No permite confirmar sin esperar confirmacion del jefe
    with pytest.raises(ErrorEstadoInvalido):
        MaquinaDeEstadosCierreWhatsApp.validar_confirmacion_definitiva(
            EstadoCierreWhatsApp.RECOLECTANDO_EVIDENCIA, desc, True
        )

    # No permite confirmar si el jefe no confirmo explicitamente
    with pytest.raises(ErrorValidacionCierre):
        MaquinaDeEstadosCierreWhatsApp.validar_confirmacion_definitiva(
            EstadoCierreWhatsApp.ESPERANDO_CONFIRMACION_JEFE, desc, False
        )

    # Confirmacion valida
    ok = MaquinaDeEstadosCierreWhatsApp.validar_confirmacion_definitiva(
        EstadoCierreWhatsApp.ESPERANDO_CONFIRMACION_JEFE, desc, True
    )
    assert ok == desc


def test_migracion_sql_sincronizada_con_estados_cierre_whatsapp() -> None:
    from pathlib import Path

    ruta_sql = (
        Path(__file__).resolve().parents[2]
        / "supabase"
        / "migrations"
        / "0002_actualizar_estados_cierre_whatsapp.sql"
    )
    contenido = ruta_sql.read_text(encoding="utf-8")
    for estado in EstadoCierreWhatsApp:
        assert f"'{estado.value}'" in contenido
