import io
from datetime import datetime, timedelta, timezone

from httpx import AsyncClient
from openpyxl import Workbook

from app.nucleo.configuracion import obtener_configuracion


def _headers_equipo() -> dict[str, str]:
    cfg = obtener_configuracion()
    return {"X-Clave-Equipo": cfg.app_team_access_key}


def _headers_saas() -> dict[str, str]:
    cfg = obtener_configuracion()
    return {"X-Clave-Maestra-SaaS": cfg.saas_admin_master_key}


def _crear_excel_sac_bytes() -> bytes:
    ahora = datetime.now(timezone.utc)
    fecha_reciente_1 = (ahora - timedelta(days=10)).strftime("%d/%m/%Y 08:29:27")
    fecha_reciente_2 = (ahora - timedelta(days=3)).strftime("%d/%m/%Y 11:08:15")
    wb = Workbook()
    ws = wb.active
    ws.append(
        [
            "Nro. Cto.",
            "Descr. tipo contacto",
            "Fecha hora contacto",
            "Descripción",
            "Descr. adicional",
            "Barrio",
            "Calle",
            "Altura",
            "Datos adicionales",
            "Cant.",
            "Rta. Inmediata",
        ]
    )
    ws.append(
        [
            "623.419",
            "Reclamo",
            fecha_reciente_1,
            "Maltrato animal",
            "Venta de loros en mal estado.",
            "GALVAN",
            "PAGO LARGO",
            "2576",
            "-27.4850536, -58.8516106 teléfono: 5493794115076",
            0,
            "SI",
        ]
    )
    ws.append(
        [
            "625.714",
            "Reclamo",
            fecha_reciente_2,
            "Maltrato animal",
            "Perro encerrado sin comida.",
            "LAS MIL VIVIENDAS",
            "CALINGASTA",
            "2200",
            "mz n casa 16",
            0,
            "SI",
        ]
    )
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


async def test_flujo_completo_reclamos_importacion_rutas_metricas_y_saas(
    cliente_api: AsyncClient,
) -> None:
    headers = _headers_equipo()

    # 1. Salud del sistema
    resp_salud = await cliente_api.get("/api/v1/salud")
    assert resp_salud.status_code == 200
    assert resp_salud.json()["estado"] == "operativo"

    # 2. Actualizar Base Operativa configurable
    resp_base = await cliente_api.put(
        "/api/v1/configuracion/base-operativa",
        headers=headers,
        json={
            "direccion": "Base Parque Mitre, Corrientes",
            "latitud": -27.4631,
            "longitud": -58.8282,
        },
    )
    assert resp_base.status_code == 200
    assert resp_base.json()["direccion"] == "Base Parque Mitre, Corrientes"

    # 3. Importar Excel SAC y verificar extraccion de GPS y telefono
    excel_bytes = _crear_excel_sac_bytes()
    resp_imp = await cliente_api.post(
        "/api/v1/reclamos/importar-sac",
        headers=headers,
        files={
            "archivo": (
                "sac_export.xlsx",
                excel_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp_imp.status_code == 200
    data_imp = resp_imp.json()
    assert data_imp["cantidad_insertados"] == 2
    assert data_imp["cantidad_errores"] == 0

    # 4. Alta manual de un tercer caso
    resp_manual = await cliente_api.post(
        "/api/v1/reclamos",
        headers=headers,
        json={
            "numero_contacto_sac": "625.900",
            "categoria_nombre": "Razas Peligrosas",
            "descripcion_ciudadano": "Pitbull suelto frente a escuela.",
            "barrio_nombre": "CENTRO",
            "calle": "Junin",
            "altura": "1200",
            "requiere_respuesta_inmediata": True,
        },
    )
    assert resp_manual.status_code == 201

    # 5. Generar ruta diaria desde la Base Operativa configurada y tomar casos
    resp_ruta = await cliente_api.post(
        "/api/v1/rutas/planificar",
        headers=headers,
        json={"maximo_paradas": 5},
    )
    assert resp_ruta.status_code == 200
    plan = resp_ruta.json()
    assert plan["origen_direccion"] == "Base Parque Mitre, Corrientes"
    assert len(plan["paradas"]) == 3

    resp_tomar = await cliente_api.post(
        f"/api/v1/rutas/{plan['id']}/tomar-casos",
        headers=headers,
        json={"numeros_orden_o_sac": ["623.419"]},
    )
    assert resp_tomar.status_code == 200
    id_reclamo_tomado = resp_tomar.json()["ids_reclamos"][0]

    # 6. Reimportar el mismo Excel SAC: NO debe pisar el estado 'en_proceso'
    resp_reimp = await cliente_api.post(
        "/api/v1/reclamos/importar-sac",
        headers=headers,
        files={
            "archivo": (
                "sac_export.xlsx",
                excel_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp_reimp.status_code == 200
    assert resp_reimp.json()["cantidad_insertados"] == 0
    assert resp_reimp.json()["cantidad_actualizados"] == 2

    resp_detalle = await cliente_api.get(
        f"/api/v1/reclamos/{id_reclamo_tomado}", headers=headers
    )
    assert resp_detalle.json()["estado_codigo"] == "en_proceso"

    # 7. Cierre HITL: borrador con descripcion obligatoria (sin fotos) + confirmacion
    resp_borrador = await cliente_api.post(
        f"/api/v1/reclamos/{id_reclamo_tomado}/borrador-cierre",
        headers=headers,
        json={
            "descripcion_resolucion": "Se visito domicilio, se constato resguardo de aves y se labro acta preventiva."
        },
    )
    assert resp_borrador.status_code == 200
    visita_id = resp_borrador.json()["visita_id"]

    resp_confirmar = await cliente_api.post(
        f"/api/v1/reclamos/{id_reclamo_tomado}/confirmar-cierre",
        headers=headers,
        json={"visita_id": visita_id, "mensaje_confirmacion_jefe": "Todo en orden, cerrar."},
    )
    assert resp_confirmar.status_code == 200
    assert resp_confirmar.json()["estado_codigo"] == "solucionado"

    # Verificar bandeja pendientes_envio_sac y luego marcar enviado al SAC
    resp_bandeja = await cliente_api.get(
        "/api/v1/reclamos?pendientes_envio_sac=true", headers=headers
    )
    assert resp_bandeja.status_code == 200
    assert resp_bandeja.json()["total"] == 1

    resp_sac = await cliente_api.post(
        f"/api/v1/reclamos/{id_reclamo_tomado}/marcar-enviado-sac",
        headers=headers,
        json={"forma_cierre_sac": "Constatado con acta"},
    )
    assert resp_sac.status_code == 200
    assert resp_sac.json()["enviado_a_sac_en"] is not None

    # Verificar historial de Enviados al SAC
    resp_enviados = await cliente_api.get(
        "/api/v1/reclamos?enviados_a_sac=true", headers=headers
    )
    assert resp_enviados.status_code == 200
    assert resp_enviados.json()["total"] == 1
    assert resp_enviados.json()["items"][0]["id"] == id_reclamo_tomado

    # Probar caso En revision -> aparece en Recepcion listos_sac y al marcarlo enviado conserva en_revision
    r_rev_create = await cliente_api.post(
        "/api/v1/reclamos",
        headers=headers,
        json={
            "numero_contacto_sac": "625.901",
            "categoria_nombre": "Maltrato animal",
            "descripcion_ciudadano": "Sin numero de telefono para ubicar casa.",
            "barrio_nombre": "CENTRO",
            "calle": "San Martin",
            "altura": "100",
        },
    )
    assert r_rev_create.status_code == 201
    rev_id = r_rev_create.json()["id"]
    resp_patch_rev = await cliente_api.patch(
        f"/api/v1/reclamos/{rev_id}/estado",
        headers=headers,
        json={"estado_destino": "en_revision", "observacion": "Sin telefono ni referencias"},
    )
    assert resp_patch_rev.status_code == 200
    assert resp_patch_rev.json()["estado_codigo"] == "en_revision"

    resp_bandeja_rev = await cliente_api.get(
        "/api/v1/reclamos?pendientes_envio_sac=true", headers=headers
    )
    assert any(it["id"] == rev_id for it in resp_bandeja_rev.json()["items"])

    resp_env_rev = await cliente_api.post(
        f"/api/v1/reclamos/{rev_id}/marcar-enviado-sac",
        headers=headers,
        json={"forma_cierre_sac": "Aviso En revisión informado al SAC"},
    )
    assert resp_env_rev.status_code == 200
    assert resp_env_rev.json()["estado_codigo"] == "en_revision"
    assert resp_env_rev.json()["enviado_a_sac_en"] is not None

    # Reactivar el caso de en_revision -> pendiente debe sacarlo de enviados_a_sac
    resp_reactivar_rev = await cliente_api.patch(
        f"/api/v1/reclamos/{rev_id}/estado",
        headers=headers,
        json={"estado_destino": "pendiente", "observacion": "Reactivado tras recibir telefono"},
    )
    assert resp_reactivar_rev.status_code == 200
    assert resp_reactivar_rev.json()["estado_codigo"] == "pendiente"
    assert resp_reactivar_rev.json()["enviado_a_sac_en"] is None
    assert resp_reactivar_rev.json()["forma_cierre_sac"] is None

    env_post_reactivar = await cliente_api.get(
        "/api/v1/reclamos?enviados_a_sac=true", headers=headers
    )
    assert not any(it["id"] == rev_id for it in env_post_reactivar.json()["items"])

    # 8. Metricas Dashboard con filtro estado_sac y Resumen de Gestion SAC (Opcion B)
    resp_dash = await cliente_api.get("/api/v1/metricas/dashboard", headers=headers)
    assert resp_dash.status_code == 200
    dash = resp_dash.json()
    assert dash["kpis_secundarios"]["total"] == 4
    assert dash["kpis_secundarios"]["solucionados"] == 1
    assert dash["kpis_secundarios"]["en_revision"] == 0
    assert dash["kpis_secundarios"]["enviados_sac"] == 1
    assert len(dash["resumen_gestion_sac"]["ultimos_enviados"]) == 1

    resp_dash_sac = await cliente_api.get(
        "/api/v1/metricas/dashboard?estado_sac=enviados_sac", headers=headers
    )
    assert resp_dash_sac.status_code == 200
    assert resp_dash_sac.json()["kpis_secundarios"]["total"] == 1

    ahora = datetime.now(timezone.utc)
    resp_comp = await cliente_api.get(
        "/api/v1/metricas/comparar-rangos",
        headers=headers,
        params={
            "periodo_a_desde": (ahora - timedelta(days=60)).isoformat(),
            "periodo_a_hasta": (ahora - timedelta(days=31)).isoformat(),
            "periodo_b_desde": (ahora - timedelta(days=30)).isoformat(),
            "periodo_b_hasta": ahora.isoformat(),
        },
    )
    assert resp_comp.status_code == 200
    assert "diferencias" in resp_comp.json()

    # 9. Gobernanza SaaS: suspender y verificar bloqueo HTTP 402
    resp_susp = await cliente_api.put(
        "/api/v1/configuracion/saas/estado",
        headers=_headers_saas(),
        json={"estado": "suspendido", "motivo": "Prueba suspension mensual"},
    )
    assert resp_susp.status_code == 200

    resp_bloqueado = await cliente_api.get("/api/v1/reclamos", headers=headers)
    assert resp_bloqueado.status_code == 402
    assert resp_bloqueado.json()["codigo"] == "servicio_suspendido"


async def test_manejador_global_500_incluye_json_seguro_y_cors(monkeypatch) -> None:
    from httpx import ASGITransport, AsyncClient
    from app.main import crear_aplicacion
    from app.nucleo.configuracion import obtener_configuracion

    app_test = crear_aplicacion()

    @app_test.get("/api/v1/_prueba_error_500")
    async def endpoint_falla() -> None:
        raise RuntimeError("Fallo simulado de base de datos")

    origen = obtener_configuracion().origenes_cors_lista[0]
    transporte = ASGITransport(app=app_test, raise_app_exceptions=False)
    async with AsyncClient(transport=transporte, base_url="http://testserver") as cli:
        resp = await cli.get("/api/v1/_prueba_error_500", headers={"Origin": origen})

    assert resp.status_code == 500
    assert resp.headers.get("access-control-allow-origin") == origen
    cuerpo = resp.json()
    assert cuerpo["codigo"] == "error_interno"
    assert "RuntimeError" not in cuerpo["detalle"]
    assert "Fallo simulado" not in cuerpo["detalle"]
