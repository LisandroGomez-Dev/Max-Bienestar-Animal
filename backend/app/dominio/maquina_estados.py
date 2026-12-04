from enum import StrEnum

from app.nucleo.excepciones import ErrorEstadoInvalido, ErrorValidacionCierre


class CodigoEstadoReclamo(StrEnum):
    """Estados operativos validos de un reclamo en el sistema."""

    PENDIENTE = "pendiente"
    EN_PROCESO = "en_proceso"
    EN_REVISION = "en_revision"
    SOLUCIONADO = "solucionado"


class EstadoCierreWhatsApp(StrEnum):
    """Estados de la maquina HITL para cierre de visitas desde WhatsApp."""

    SIN_CIERRE = "sin_cierre"
    RECOLECTANDO_EVIDENCIA = "recolectando_evidencia"
    PREGUNTANDO_FOTOS = "preguntando_fotos"
    ESPERANDO_CONFIRMACION_JEFE = "esperando_confirmacion_jefe"
    CORRIGIENDO_DESCRIPCION = "corrigiendo_descripcion"


class MaquinaDeEstadosReclamo:
    """Patron Maquina de Estados: valida transiciones del ciclo de vida del reclamo."""

    TRANSICIONES_PERMITIDAS: dict[str, set[str]] = {
        CodigoEstadoReclamo.PENDIENTE: {
            CodigoEstadoReclamo.EN_PROCESO,
            CodigoEstadoReclamo.EN_REVISION,
        },
        CodigoEstadoReclamo.EN_PROCESO: {
            CodigoEstadoReclamo.PENDIENTE,
            CodigoEstadoReclamo.EN_REVISION,
            CodigoEstadoReclamo.SOLUCIONADO,
        },
        CodigoEstadoReclamo.EN_REVISION: {
            CodigoEstadoReclamo.PENDIENTE,
            CodigoEstadoReclamo.EN_PROCESO,
            CodigoEstadoReclamo.SOLUCIONADO,
        },
        CodigoEstadoReclamo.SOLUCIONADO: {
            # Un reclamo solucionado puede reabrirse ante reiteracion oficial o revision
            CodigoEstadoReclamo.EN_PROCESO,
            CodigoEstadoReclamo.EN_REVISION,
        },
    }

    @classmethod
    def validar_transicion(cls, estado_actual: str, estado_destino: str) -> None:
        """Verifica que la transicion solicitada este permitida."""
        if estado_actual == estado_destino:
            return
        permitidos = cls.TRANSICIONES_PERMITIDAS.get(estado_actual, set())
        if estado_destino not in permitidos:
            raise ErrorEstadoInvalido(
                f"Transicion no permitida de '{estado_actual}' a '{estado_destino}'."
            )


class MaquinaDeEstadosCierreWhatsApp:
    """Garantiza por codigo la descripcion obligatoria y el gate humano (HITL) antes de cerrar."""

    LONGITUD_MINIMA_DESCRIPCION = 10

    @classmethod
    def validar_descripcion_obligatoria(cls, descripcion_resolucion: str | None) -> str:
        """Valida que exista una descripcion semantica suficiente (fotos son opcionales)."""
        texto = (descripcion_resolucion or "").strip()
        if len(texto) < cls.LONGITUD_MINIMA_DESCRIPCION:
            raise ErrorValidacionCierre(
                "Para cerrar el caso es obligatoria una descripcion clara de lo observado y realizado "
                f"(minimo {cls.LONGITUD_MINIMA_DESCRIPCION} caracteres). Las fotos son opcionales."
            )
        return texto

    @classmethod
    def validar_puede_solicitar_confirmacion(
        cls,
        estado_cierre_actual: str,
        descripcion_resolucion: str | None,
    ) -> str:
        """Comprueba que haya descripcion valida antes de pasar a espera de confirmacion HITL."""
        if estado_cierre_actual not in {
            EstadoCierreWhatsApp.SIN_CIERRE,
            EstadoCierreWhatsApp.RECOLECTANDO_EVIDENCIA,
            EstadoCierreWhatsApp.PREGUNTANDO_FOTOS,
            EstadoCierreWhatsApp.ESPERANDO_CONFIRMACION_JEFE,
            EstadoCierreWhatsApp.CORRIGIENDO_DESCRIPCION,
        }:
            raise ErrorEstadoInvalido(
                f"Estado de cierre invalido para generar plan de entrega: {estado_cierre_actual}."
            )
        return cls.validar_descripcion_obligatoria(descripcion_resolucion)

    @classmethod
    def validar_confirmacion_definitiva(
        cls,
        estado_cierre_actual: str,
        descripcion_resolucion: str | None,
        confirmado_explicitamente: bool,
    ) -> str:
        """Bloquea cualquier cierre definitivo sin borrador previo ni confirmacion del jefe."""
        if estado_cierre_actual != EstadoCierreWhatsApp.ESPERANDO_CONFIRMACION_JEFE:
            raise ErrorEstadoInvalido(
                "No se puede dar por solucionado sin haber presentado primero el Plan de Entrega para confirmacion del jefe."
            )
        if not confirmado_explicitamente:
            raise ErrorValidacionCierre(
                "Se requiere la confirmacion explicita del jefe de equipo para marcar el caso como solucionado."
            )
        return cls.validar_descripcion_obligatoria(descripcion_resolucion)
