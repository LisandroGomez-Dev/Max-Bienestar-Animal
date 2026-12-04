class ErrorDominio(Exception):
    """Excepcion base para errores de reglas de negocio."""

    def __init__(self, mensaje: str, codigo: str = "error_dominio", estado_http: int = 400) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo
        self.estado_http = estado_http


class ErrorRecursoNoEncontrado(ErrorDominio):
    """Se lanza cuando una entidad solicitada no existe."""

    def __init__(self, mensaje: str = "Recurso no encontrado") -> None:
        super().__init__(mensaje=mensaje, codigo="recurso_no_encontrado", estado_http=404)


class ErrorEstadoInvalido(ErrorDominio):
    """Se lanza ante una transicion prohibida en la maquina de estados."""

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje=mensaje, codigo="transicion_estado_invalida", estado_http=409)


class ErrorValidacionCierre(ErrorDominio):
    """Se lanza cuando faltan requisitos obligatorios para cerrar una visita."""

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje=mensaje, codigo="validacion_cierre_incompleta", estado_http=422)


class ErrorConflictoDatos(ErrorDominio):
    """Se lanza cuando existe un conflicto de unicidad o datos invalidos."""

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje=mensaje, codigo="conflicto_datos", estado_http=409)


class ErrorAutenticacion(ErrorDominio):
    """Se lanza cuando fallan credenciales de acceso de equipo o administracion SaaS."""

    def __init__(self, mensaje: str = "Credenciales de acceso invalidas") -> None:
        super().__init__(mensaje=mensaje, codigo="no_autorizado", estado_http=401)


class ErrorServicioSuspendido(ErrorDominio):
    """Se lanza cuando la suscripcion SaaS esta suspendida por el proveedor."""

    def __init__(
        self,
        mensaje: str = "El servicio se encuentra temporalmente suspendido. Contacte al administrador.",
    ) -> None:
        super().__init__(mensaje=mensaje, codigo="servicio_suspendido", estado_http=402)


class ErrorProveedorIANoDisponible(ErrorDominio):
    """Se lanza cuando Gemini Flash no esta configurado, falla o supera el timeout."""

    def __init__(
        self,
        mensaje: str = "El proveedor de IA no esta disponible en este momento.",
    ) -> None:
        super().__init__(mensaje=mensaje, codigo="proveedor_ia_no_disponible", estado_http=503)
