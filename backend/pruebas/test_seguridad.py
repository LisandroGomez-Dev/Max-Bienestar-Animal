import hashlib
import hmac
import json
import time
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.infraestructura.adaptadores.adaptador_almacenamiento import (
    AdaptadorAlmacenamientoLocalDemo,
)
from app.infraestructura.adaptadores.adaptador_whatsapp_meta_cloud import (
    AdaptadorWhatsAppMetaCloud,
    _variante_argentina_whatsapp,
)
from app.nucleo.configuracion import ConfiguracionAplicacion, obtener_configuracion


@pytest.mark.asyncio
async def test_cabeceras_seguridad_y_cache_no_store_en_acceso(cliente_api: AsyncClient) -> None:
    cfg = obtener_configuracion()
    resp = await cliente_api.post(
        "/api/v1/acceso/verificar",
        json={"clave_acceso": cfg.app_team_access_key},
    )
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("cache-control") == "no-store"


@pytest.mark.asyncio
async def test_rate_limit_acceso_equipo_retorna_429(cliente_api: AsyncClient) -> None:
    for _ in range(10):
        r = await cliente_api.post(
            "/api/v1/acceso/verificar",
            json={"clave_acceso": "clave-incorrecta"},
        )
        assert r.status_code == 401

    bloqueado = await cliente_api.post(
        "/api/v1/acceso/verificar",
        json={"clave_acceso": "clave-incorrecta"},
    )
    assert bloqueado.status_code == 429
    assert int(bloqueado.headers.get("retry-after", "0")) >= 1


@pytest.mark.asyncio
async def test_rate_limit_saas_admin_retorna_429(cliente_api: AsyncClient) -> None:
    for _ in range(5):
        r = await cliente_api.get(
            "/api/v1/configuracion/saas/estado",
            headers={"X-Clave-Maestra-SaaS": "clave-mala"},
        )
        assert r.status_code == 401

    bloqueado = await cliente_api.get(
        "/api/v1/configuracion/saas/estado",
        headers={"X-Clave-Maestra-SaaS": "clave-mala"},
    )
    assert bloqueado.status_code == 429


def test_proteccion_ssrf_url_media_meta() -> None:
    assert AdaptadorWhatsAppMetaCloud._es_url_media_meta_segura(
        "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=123"
    )
    assert not AdaptadorWhatsAppMetaCloud._es_url_media_meta_segura(
        "http://169.254.169.254/latest/meta-data"
    )
    assert not AdaptadorWhatsAppMetaCloud._es_url_media_meta_segura(
        "https://evil.com/media.ogg"
    )
    assert not AdaptadorWhatsAppMetaCloud._es_url_media_meta_segura(
        "https://user@lookaside.fbsbx.com/media"
    )


@pytest.mark.asyncio
async def test_rechaza_archivos_peligrosos_en_simulador_e_importacion(
    cliente_api: AsyncClient,
) -> None:
    cfg = obtener_configuracion()
    headers = {"X-Clave-Equipo": cfg.app_team_access_key}

    r_sim = await cliente_api.post(
        "/api/v1/whatsapp/simulador/mensaje",
        headers=headers,
        data={"identificador_telefono": "5493794000001", "contenido_texto": "adjunto"},
        files={"archivo": ("payload.html", b"<script>alert(1)</script>", "text/html")},
    )
    assert r_sim.status_code == 400

    r_sac = await cliente_api.post(
        "/api/v1/reclamos/importar-sac",
        headers=headers,
        files={"archivo": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert r_sac.status_code == 400


@pytest.mark.asyncio
async def test_sanitizacion_extension_y_path_traversal_evidencias(
    cliente_api: AsyncClient, tmp_path: Path
) -> None:
    almacen = AdaptadorAlmacenamientoLocalDemo(directorio_base=str(tmp_path / "evidencias"))
    res = await almacen.guardar_evidencia(
        reclamo_id=1,
        visita_id=1,
        contenido_bytes=b"contenido",
        nombre_original="evil.html",
        mime_type="application/octet-stream",
    )
    assert res.ruta_almacenamiento.endswith(".bin")
    assert not res.ruta_almacenamiento.endswith(".html")

    cfg = obtener_configuracion()
    headers = {"X-Clave-Equipo": cfg.app_team_access_key}
    for ruta_mala in ("../secreto.txt", "..\\etc\\passwd", "/etc/passwd"):
        r = await cliente_api.get(
            "/api/v1/reclamos/evidencias/archivo",
            params={"ruta": ruta_mala},
            headers=headers,
        )
        assert r.status_code == 403


def test_guardia_claves_produccion_falla_con_defaults() -> None:
    cfg_demo = ConfiguracionAplicacion(
        entorno="produccion",
        app_team_access_key="demo-bienestar-2026",
        saas_admin_master_key="clave-maestra-larga-1234",
    )
    with pytest.raises(ValueError):
        cfg_demo.validar_seguridad_produccion()

    cfg_saas_default = ConfiguracionAplicacion(
        entorno="produccion",
        app_team_access_key="clave-equipo-valida-123",
        saas_admin_master_key="admin-saas-dev-cambiar",
    )
    with pytest.raises(ValueError):
        cfg_saas_default.validar_seguridad_produccion()

    cfg_ok = ConfiguracionAplicacion(
        entorno="produccion",
        app_team_access_key="bienestar1429",
        saas_admin_master_key="clave-maestra-super-segura-2026",
    )
    cfg_ok.validar_seguridad_produccion()


def test_normalizacion_variante_argentina_meta() -> None:
    assert _variante_argentina_whatsapp("5493795074605") == "54379155074605"
    assert _variante_argentina_whatsapp("5491155551234") == "54111555551234"
    assert _variante_argentina_whatsapp("16315551181") is None


def test_lista_blanca_whatsapp_numeros_autorizados() -> None:
    cfg = ConfiguracionAplicacion(whatsapp_numeros_autorizados="3795074605")
    assert cfg.telefono_whatsapp_autorizado("3795074605")
    assert cfg.telefono_whatsapp_autorizado("5493795074605")
    assert cfg.telefono_whatsapp_autorizado("+54 9 379 507-4605")
    assert cfg.telefono_whatsapp_autorizado("54379155074605")
    assert not cfg.telefono_whatsapp_autorizado("5493794999999")
    assert not cfg.telefono_whatsapp_autorizado("16315551181")


@pytest.mark.asyncio
async def test_webhook_meta_deduplica_wamid_e_ignora_obsoletos(
    cliente_api: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = obtener_configuracion()
    monkeypatch.setattr(cfg, "meta_whatsapp_app_secret", "secreto-webhook-test")

    llamadas_envio: list[str] = []

    async def _mock_enviar(self, identificador_telefono: str, texto: str, metadatos=None):
        llamadas_envio.append(f"{identificador_telefono}:{texto}")
        return {"messages": [{"id": "wamid.out"}]}

    monkeypatch.setattr(AdaptadorWhatsAppMetaCloud, "enviar_mensaje_texto", _mock_enviar)

    def _firmar(cuerpo: dict) -> tuple[bytes, dict[str, str]]:
        raw = json.dumps(cuerpo).encode("utf-8")
        firma = hmac.new(b"secreto-webhook-test", msg=raw, digestmod=hashlib.sha256).hexdigest()
        return raw, {"X-Hub-Signature-256": f"sha256={firma}"}

    ahora = int(time.time())
    payload_dup = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "id": "wamid.dup.123",
                                    "from": "5493795074605",
                                    "timestamp": str(ahora),
                                    "type": "text",
                                    "text": {"body": "Hola"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    raw1, h1 = _firmar(payload_dup)
    r1 = await cliente_api.post("/api/v1/whatsapp/webhook", content=raw1, headers=h1)
    assert r1.status_code == 200
    assert r1.json()["mensajes_procesados"] == 1
    assert len(llamadas_envio) == 1

    r2 = await cliente_api.post("/api/v1/whatsapp/webhook", content=raw1, headers=h1)
    assert r2.status_code == 200
    assert r2.json()["mensajes_procesados"] == 0
    assert len(llamadas_envio) == 1

    payload_viejo = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "id": "wamid.viejo.999",
                                    "from": "5493795074605",
                                    "timestamp": str(ahora - 600),
                                    "type": "text",
                                    "text": {"body": "Hola viejo"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    raw_v, h_v = _firmar(payload_viejo)
    r3 = await cliente_api.post("/api/v1/whatsapp/webhook", content=raw_v, headers=h_v)
    assert r3.status_code == 200
    assert r3.json()["mensajes_procesados"] == 0
    assert len(llamadas_envio) == 1
