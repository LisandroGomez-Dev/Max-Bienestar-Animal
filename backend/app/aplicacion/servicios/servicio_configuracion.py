from typing import Any

from app.dominio.puertos.puerto_rutas import PuntoGeograficoOrigen
from app.infraestructura.repositorios.unidad_de_trabajo import UnidadDeTrabajoSQLAlchemy
from app.nucleo.cache_memoria import (
    guardar_cache,
    invalidar_cache,
    invalidar_prefijo_cache,
    obtener_cache,
)


BASE_OPERATIVA_POR_DEFECTO: dict[str, Any] = {
    "direccion": "Base Operativa Bienestar Animal - Corrientes Capital",
    "latitud": -27.46921,
    "longitud": -58.83063,
}


class ServicioConfiguracion:
    """Gestiona parametros operativos configurables y el estado SaaS del servicio."""

    def __init__(self, uow: UnidadDeTrabajoSQLAlchemy) -> None:
        self.uow = uow

    async def obtener_base_operativa(self) -> PuntoGeograficoOrigen:
        en_cache = obtener_cache("base_operativa_ubicacion")
        if en_cache is not None:
            return en_cache
        registro = await self.uow.configuracion.obtener_por_clave("base_operativa_ubicacion")
        datos = registro.valor_json if registro and isinstance(registro.valor_json, dict) else BASE_OPERATIVA_POR_DEFECTO
        origen = PuntoGeograficoOrigen(
            direccion=str(datos.get("direccion") or BASE_OPERATIVA_POR_DEFECTO["direccion"]),
            latitud=float(datos.get("latitud") if datos.get("latitud") is not None else BASE_OPERATIVA_POR_DEFECTO["latitud"]),
            longitud=float(datos.get("longitud") if datos.get("longitud") is not None else BASE_OPERATIVA_POR_DEFECTO["longitud"]),
        )
        guardar_cache("base_operativa_ubicacion", origen, ttl_segundos=60.0)
        return origen

    async def actualizar_base_operativa(
        self,
        direccion: str,
        latitud: float,
        longitud: float,
    ) -> PuntoGeograficoOrigen:
        async with self.uow:
            await self.uow.configuracion.guardar_clave(
                clave="base_operativa_ubicacion",
                valor_json={
                    "direccion": direccion.strip(),
                    "latitud": float(latitud),
                    "longitud": float(longitud),
                },
                descripcion="Punto de partida configurable por el equipo para el calculo diario de rutas",
            )
            await self.uow.confirmar()
        invalidar_cache("base_operativa_ubicacion")
        invalidar_prefijo_cache("metricas:")
        return await self.obtener_base_operativa()

    async def obtener_meta_resolucion_pct(self) -> int:
        en_cache = obtener_cache("meta_resolucion_mensual_pct")
        if en_cache is not None:
            return int(en_cache)
        registro = await self.uow.configuracion.obtener_por_clave("meta_resolucion_mensual_pct")
        meta = int(registro.valor_json.get("valor", 80)) if registro and isinstance(registro.valor_json, dict) else 80
        guardar_cache("meta_resolucion_mensual_pct", meta, ttl_segundos=60.0)
        return meta

    async def obtener_sla_inmediato_horas(self) -> int:
        registro = await self.uow.configuracion.obtener_por_clave("sla_respuesta_inmediata_horas")
        if registro and isinstance(registro.valor_json, dict):
            return int(registro.valor_json.get("valor", 24))
        return 24

    async def obtener_estado_suscripcion(self) -> dict[str, Any]:
        registro = await self.uow.configuracion.obtener_por_clave("estado_suscripcion_servicio")
        if registro and isinstance(registro.valor_json, dict):
            return dict(registro.valor_json)
        return {"estado": "activo", "motivo": "Servicio operativo habilitado"}

    async def actualizar_estado_suscripcion(
        self,
        estado: str,
        motivo: str,
    ) -> dict[str, Any]:
        estado_limpio = estado.strip().lower()
        if estado_limpio not in {"activo", "suspendido"}:
            raise ValueError("El estado de suscripcion debe ser 'activo' o 'suspendido'.")
        payload = {"estado": estado_limpio, "motivo": motivo.strip()}
        async with self.uow:
            await self.uow.configuracion.guardar_clave(
                clave="estado_suscripcion_servicio",
                valor_json=payload,
                descripcion="Interruptor de gobernanza SaaS administrado por el proveedor del servicio",
            )
            await self.uow.confirmar()
        invalidar_cache("estado_suscripcion_servicio")
        return payload
