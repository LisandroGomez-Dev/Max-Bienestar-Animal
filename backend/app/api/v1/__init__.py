from fastapi import APIRouter

from app.api.v1 import acceso, configuracion, metricas, reclamos, rutas, salud, whatsapp

enrutador_v1 = APIRouter(prefix="/api/v1")
enrutador_v1.include_router(salud.router, tags=["Salud"])
enrutador_v1.include_router(acceso.router, prefix="/acceso", tags=["Acceso"])
enrutador_v1.include_router(configuracion.router, prefix="/configuracion", tags=["Configuracion"])
enrutador_v1.include_router(reclamos.router, prefix="/reclamos", tags=["Reclamos"])
enrutador_v1.include_router(rutas.router, prefix="/rutas", tags=["Rutas"])
enrutador_v1.include_router(metricas.router, prefix="/metricas", tags=["Metricas"])
enrutador_v1.include_router(whatsapp.router, prefix="/whatsapp", tags=["WhatsApp"])
