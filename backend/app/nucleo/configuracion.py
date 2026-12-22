import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


RUTA_RAIZ_REPO = Path(__file__).resolve().parents[3]


class ConfiguracionAplicacion(BaseSettings):
    """Configuracion tipada centralizada cargada desde variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=str(RUTA_RAIZ_REPO / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    nombre_aplicacion: str = "Bienestar Animal Agente API"
    version_api: str = "0.1.0"
    entorno: str = "desarrollo"

    database_url: str = (
        f"sqlite+aiosqlite:///{(RUTA_RAIZ_REPO / 'backend' / 'datos_locales' / 'bienestar_animal_demo.db').as_posix()}"
    )

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "evidencias-visitas"

    gemini_api_key: str = ""
    gemini_model_flash: str = "gemini-3.5-flash-lite"

    whatsapp_provider: str = "simulador"
    meta_whatsapp_access_token: str = ""
    meta_whatsapp_phone_number_id: str = ""
    meta_whatsapp_verify_token: str = ""
    meta_whatsapp_app_secret: str = ""
    whatsapp_numeros_autorizados: str = ""

    app_team_access_key: str = "demo-bienestar-2026"
    saas_admin_master_key: str = "admin-saas-dev-cambiar"
    cors_origins: str = "http://localhost:3000"

    ruta_almacenamiento_local: str = str(
        RUTA_RAIZ_REPO / "backend" / "datos_locales" / "evidencias"
    )

    @property
    def origenes_cors_lista(self) -> List[str]:
        """Devuelve la lista limpia de origenes CORS permitidos (con paridad localhost/127.0.0.1)."""
        origenes: List[str] = []
        for origen in (o.strip() for o in self.cors_origins.split(",") if o.strip()):
            if origen not in origenes:
                origenes.append(origen)
            if origen.startswith("http://localhost:"):
                equivalente = origen.replace("http://localhost:", "http://127.0.0.1:", 1)
                if equivalente not in origenes:
                    origenes.append(equivalente)
            elif origen.startswith("http://127.0.0.1:"):
                equivalente = origen.replace("http://127.0.0.1:", "http://localhost:", 1)
                if equivalente not in origenes:
                    origenes.append(equivalente)
        return origenes

    @staticmethod
    def _normalizar_telefono_clave(telefono: str) -> str:
        """Normaliza numeros argentinos/internacionales a digitos comparables (sin +54/9/15/0)."""
        digitos = "".join(c for c in (telefono or "") if c.isdigit())
        if not digitos:
            return ""
        if digitos.startswith("549") and len(digitos) == 13:
            return digitos[3:]
        if digitos.startswith("54") and len(digitos) == 14:
            resto = digitos[2:]
            if resto.startswith("1115"):
                return "11" + resto[4:]
            if len(resto) == 12 and resto[3:5] == "15":
                return resto[:3] + resto[5:]
        if digitos.startswith("54") and len(digitos) == 12:
            return digitos[2:]
        if digitos.startswith("0") and len(digitos) == 11:
            return digitos[1:]
        return digitos

    def telefono_whatsapp_autorizado(self, telefono: str) -> bool:
        """Valida si el numero entrante esta en WHATSAPP_NUMEROS_AUTORIZADOS (si se configuro)."""
        crudo = (self.whatsapp_numeros_autorizados or "").strip()
        if not crudo:
            return True
        permitidos = {
            self._normalizar_telefono_clave(item)
            for item in crudo.split(",")
            if item.strip()
        }
        permitidos.discard("")
        if not permitidos:
            return True
        clave = self._normalizar_telefono_clave(telefono)
        return bool(clave and clave in permitidos)

    @property
    def es_postgresql(self) -> bool:
        """Indica si la cadena de conexion apunta a PostgreSQL/Supabase/Aiven."""
        return self.database_url.startswith(("postgresql", "postgres://"))

    @property
    def es_produccion(self) -> bool:
        """Indica si la aplicacion corre en entorno productivo (ENTORNO o APP_ENV)."""
        valor_env = os.getenv("APP_ENV", "").strip().lower()
        valor_entorno = (self.entorno or "").strip().lower()
        efectivo = valor_entorno if valor_entorno != "desarrollo" else (valor_env or valor_entorno)
        return efectivo in {"produccion", "production", "prod"}

    def validar_seguridad_produccion(self) -> None:
        """Falla de forma segura si en produccion permanecen claves por defecto o debiles."""
        if not self.es_produccion:
            return
        clave_equipo = (self.app_team_access_key or "").strip()
        if (
            not clave_equipo
            or len(clave_equipo) < 8
            or clave_equipo == "demo-bienestar-2026"
            or clave_equipo.startswith("reemplazar_")
        ):
            raise ValueError(
                "APP_TEAM_ACCESS_KEY invalida para produccion (debe tener >= 8 caracteres y no usar la clave demo)."
            )
        clave_saas = (self.saas_admin_master_key or "").strip()
        if (
            not clave_saas
            or len(clave_saas) < 12
            or clave_saas == "admin-saas-dev-cambiar"
            or clave_saas.startswith("reemplazar_")
        ):
            raise ValueError(
                "SAAS_ADMIN_MASTER_KEY invalida para produccion (debe tener >= 12 caracteres y no usar el valor por defecto)."
            )


@lru_cache
def obtener_configuracion() -> ConfiguracionAplicacion:
    """Retorna la instancia cacheada de configuracion de la aplicacion."""
    return ConfiguracionAplicacion()
