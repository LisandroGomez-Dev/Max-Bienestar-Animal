# Bienestar Animal Agente (Max)

Sistema operativo en la nube para gestión territorial de reclamos, cálculo de rutas diarias desde Base Operativa configurable, atención por WhatsApp con 4 agentes especializados en español (`Gemini Flash`) y Dashboard Ejecutivo Senior.

**Demo en vivo:** https://max-bienestar-animal.vercel.app *(ingresá con el botón **Usar clave demo** o clave `bienestar1429` → menú **Simulador WhatsApp**)*

---

## Arquitectura y Patrones Aplicados

* **Monolito Modular + Arquitectura Hexagonal (Puertos y Adaptadores):** `PuertoMensajeriaWhatsApp` (`AdaptadorWhatsAppSimulador` / `AdaptadorWhatsAppMetaCloud`), `PuertoProveedorIA` (`AdaptadorGeminiFlash`), `PuertoAlmacenamientoEvidencias` (`AdaptadorAlmacenamientoSupabase` / `AdaptadorAlmacenamientoLocalDemo`).
* **Repositorio + Unidad de Trabajo (`UnidadDeTrabajoSQLAlchemy`):** Transacciones atómicas entre reclamos, visitas e historial de auditoría.
* **Patrón Estrategia (`Strategy`):** `EstrategiaVecinoMasCercanoDosOpt` (ruteo determinístico **0 tokens**) y `EstrategiaImportacionExcelSAC`.
* **Máquina de Estados (`MaquinaDeEstadosReclamo` & `MaquinaDeEstadosCierreWhatsApp`):** Cierre protegido por **descripción obligatoria** (≥10 caracteres), fotos opcionales y confirmación explícita humana (HITL Gate).
* **Capa Anticorrupción (`TraductorDatosSAC`):** Limpieza de datos crudos del SAC, extracción Regex de coordenadas GPS y teléfonos, y upsert idempotente.
* **CQRS Pragmático:** `ServicioConsultasMetricas` optimizado para Dashboard Ejecutivo (5 Notas Senior).
* **Circuit Breaker (`DisyuntorProveedorIA`):** Degradación automática a respuestas determinísticas desde PostgreSQL si Gemini falla.

---

## Arranque Local Rápido (Demo)

### 1. Variables de entorno
```bash
copy .env.example .env
```

### 2. Backend (Python 3.12 + FastAPI)
```powershell
# Cargar dataset demo realista (6 meses + los 4 casos reales de muestra SAC)
backend\.venv\Scripts\python.exe -m app.scripts.cargar_datos_demo

# Ejecutar pruebas y suite de evals multi-agente
backend\.venv\Scripts\pytest.exe backend\pruebas -v

# Levantar API en http://localhost:8000
Set-Location backend
..\backend\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Frontend (Next.js)
```powershell
Set-Location frontend
npm install
npm run dev
```

Ingresá a `http://localhost:3000/acceso` con el botón **Usar clave demo** (clave `bienestar1429`).

---

## Despliegue en Producción (Nube SaaS)

1. **Supabase (`Bienestar-Animal-Agentes`, región `sa-east-1`):**
   * Aplicar [`supabase/migrations/0001_esquema_inicial_bienestar_animal.sql`](supabase/migrations/0001_esquema_inicial_bienestar_animal.sql).
   * Configurar `DATABASE_URL` usando el Transaction Pooler (`:6543`), `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` en el backend (nunca con prefijo `NEXT_PUBLIC_`).
2. **Backend FastAPI (Railway / Render / VPS):**
   * Configurar `GEMINI_API_KEY`, `WHATSAPP_PROVIDER=meta_cloud`, `META_WHATSAPP_*`, `APP_TEAM_ACCESS_KEY` y `SAAS_ADMIN_MASTER_KEY`.
   * Control comercial SaaS disponible vía `GET/PUT /api/v1/configuracion/saas/estado` con header `X-Clave-Maestra-SaaS`.
3. **Frontend Next.js (Vercel):**
   * Configurar `NEXT_PUBLIC_API_BASE_URL` apuntando a tu dominio del backend FastAPI.
