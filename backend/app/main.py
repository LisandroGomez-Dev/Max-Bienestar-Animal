import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import enrutador_v1
from app.infraestructura.repositorios.repositorio_configuracion import (
    RepositorioDeConfiguracion,
)
from app.nucleo.base_datos import inicializar_esquema_local, obtener_motor_y_fabrica
from app.nucleo.cache_memoria import guardar_cache
from app.nucleo.configuracion import obtener_configuracion
from app.nucleo.excepciones import ErrorDominio
from app.scripts.cargar_datos_demo import inicializar_catalogos_base


@asynccontextmanager
async def ciclo_vida_aplicacion(app: FastAPI):
    """Inicializa esquema local si usa SQLite de desarrollo y asegura catalogos base."""
    config = obtener_configuracion()
    config.validar_seguridad_produccion()
    motor, fabrica = obtener_motor_y_fabrica()
    if not config.es_postgresql:
        await inicializar_esquema_local(motor)
    async with fabrica() as sesion:
        await inicializar_catalogos_base(sesion)
        registro = await RepositorioDeConfiguracion(sesion).obtener_por_clave(
            "estado_suscripcion_servicio"
        )
        if registro and isinstance(registro.valor_json, dict):
            guardar_cache(
                "estado_suscripcion_servicio",
                {
                    "estado": str(registro.valor_json.get("estado", "activo")).lower(),
                    "motivo": str(
                        registro.valor_json.get(
                            "motivo",
                            "Suscripcion suspendida por el proveedor del servicio.",
                        )
                    ),
                },
                ttl_segundos=30.0,
            )
    yield
    await motor.dispose()


def crear_aplicacion() -> FastAPI:
    """Fabrica principal de la aplicacion FastAPI."""
    config = obtener_configuracion()
    app = FastAPI(
        title=config.nombre_aplicacion,
        version=config.version_api,
        lifespan=ciclo_vida_aplicacion,
        docs_url=None if config.es_produccion else "/docs",
        redoc_url=None if config.es_produccion else "/redoc",
        openapi_url=None if config.es_produccion else "/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.origenes_cors_lista,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Clave-Equipo",
            "X-Clave-Maestra-SaaS",
            "X-Correlation-ID",
        ],
    )
    app.add_middleware(GZipMiddleware, minimum_size=500)

    @app.middleware("http")
    async def agregar_id_correlacion(request: Request, call_next):
        id_correlacion = request.headers.get("X-Correlation-ID") or str(uuid4())
        respuesta = await call_next(request)
        respuesta.headers["X-Correlation-ID"] = id_correlacion
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("X-Frame-Options", "DENY")
        respuesta.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        respuesta.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(self), geolocation=(self)"
        )
        ruta = request.url.path
        if ruta.startswith("/api/v1/acceso") or ruta.startswith(
            "/api/v1/configuracion/saas"
        ):
            respuesta.headers.setdefault("Cache-Control", "no-store")
        return respuesta

    def _construir_headers_respuesta_error(request: Request) -> dict[str, str]:
        id_correlacion = request.headers.get("X-Correlation-ID") or str(uuid4())
        headers: dict[str, str] = {"X-Correlation-ID": id_correlacion}
        origin = request.headers.get("origin")
        if origin and origin in config.origenes_cors_lista:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Credentials"] = "true"
            headers["Vary"] = "Origin"
        return headers

    @app.exception_handler(ErrorDominio)
    async def manejar_error_dominio(request: Request, exc: ErrorDominio) -> JSONResponse:
        return JSONResponse(
            status_code=exc.estado_http,
            content={"codigo": exc.codigo, "detalle": exc.mensaje},
            headers=_construir_headers_respuesta_error(request),
        )

    @app.exception_handler(Exception)
    async def manejar_error_inesperado(request: Request, exc: Exception) -> JSONResponse:
        logging.exception(
            "Error interno no controlado en %s %s",
            request.method,
            request.url.path,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content={
                "codigo": "error_interno",
                "detalle": "Ocurrió un error interno al procesar la solicitud. Intentá nuevamente.",
            },
            headers=_construir_headers_respuesta_error(request),
        )

    app.include_router(enrutador_v1)
    return app


app = crear_aplicacion()
