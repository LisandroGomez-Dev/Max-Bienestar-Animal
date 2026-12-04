-- ==============================================================================
-- Rollback Reversible de la Migracion 0001: Bienestar Animal Agente
-- ==============================================================================

BEGIN;

DROP POLICY IF EXISTS "evidencias_autenticados_lectura" ON storage.objects;
DROP POLICY IF EXISTS "evidencias_autenticados_escritura" ON storage.objects;
DROP POLICY IF EXISTS "evidencias_autenticados_borrado" ON storage.objects;

DROP TABLE IF EXISTS public.configuraciones_sistema CASCADE;
DROP TABLE IF EXISTS public.trazas_ejecucion_agentes CASCADE;
DROP TABLE IF EXISTS public.mensajes_whatsapp CASCADE;
DROP TABLE IF EXISTS public.sesiones_whatsapp CASCADE;
DROP TABLE IF EXISTS public.historial_estados_reclamo CASCADE;
DROP TABLE IF EXISTS public.evidencias_visita CASCADE;
DROP TABLE IF EXISTS public.visitas_campo CASCADE;
DROP TABLE IF EXISTS public.paradas_ruta CASCADE;
DROP TABLE IF EXISTS public.planes_ruta CASCADE;
DROP TABLE IF EXISTS public.reclamos CASCADE;
DROP TABLE IF EXISTS public.lotes_importacion_sac CASCADE;
DROP TABLE IF EXISTS public.estados_reclamo CASCADE;
DROP TABLE IF EXISTS public.barrios CASCADE;
DROP TABLE IF EXISTS public.categorias_problema CASCADE;

DROP FUNCTION IF EXISTS public.sincronizar_origen_plan_ruta() CASCADE;
DROP FUNCTION IF EXISTS public.sincronizar_centroide_barrio() CASCADE;
DROP FUNCTION IF EXISTS public.sincronizar_punto_geografico_reclamo() CASCADE;
DROP FUNCTION IF EXISTS public.actualizar_marca_tiempo() CASCADE;

COMMIT;
