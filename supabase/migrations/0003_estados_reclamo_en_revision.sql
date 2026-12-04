-- ==============================================================================
-- Migracion 0003: Reemplaza estados 'pendiente_confirmacion' y 'desestimado'
-- por el estado operativo 'en_revision' en public.estados_reclamo.
-- ==============================================================================

BEGIN;

-- 1. Soltar cualquier CHECK sobre estados_reclamo(codigo)
ALTER TABLE public.estados_reclamo
    DROP CONSTRAINT IF EXISTS estados_reclamo_codigo_check;

-- 2. Asegurar existencia de 'en_revision' con orden_visual = 3 y ajustar 'solucionado' a orden_visual = 4
INSERT INTO public.estados_reclamo (codigo, nombre_visible, orden_visual, esta_activo)
VALUES ('en_revision', 'En revisión', 3, TRUE)
ON CONFLICT (codigo) DO UPDATE
SET nombre_visible = EXCLUDED.nombre_visible,
    orden_visual = EXCLUDED.orden_visual,
    esta_activo = TRUE;

UPDATE public.estados_reclamo
SET orden_visual = 4
WHERE codigo = 'solucionado';

-- 3. Migrar reclamos existentes en 'desestimado' -> 'en_revision'
--    (preservando historial de SAC para no inundar la bandeja de pendientes)
UPDATE public.reclamos r
SET estado_reclamo_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'en_revision'),
    enviado_a_sac_en = COALESCE(r.enviado_a_sac_en, r.actualizado_en, NOW()),
    forma_cierre_sac = COALESCE(NULLIF(r.forma_cierre_sac, ''), 'Aviso histórico migrado a En revisión')
WHERE r.estado_reclamo_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'desestimado'
);

-- 4. Migrar reclamos existentes en 'pendiente_confirmacion' -> 'en_proceso'
UPDATE public.reclamos r
SET estado_reclamo_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'en_proceso')
WHERE r.estado_reclamo_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'pendiente_confirmacion'
);

-- 5. Actualizar referencias historicas en historial_estados_reclamo
UPDATE public.historial_estados_reclamo
SET estado_anterior_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'en_revision')
WHERE estado_anterior_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'desestimado'
);

UPDATE public.historial_estados_reclamo
SET estado_nuevo_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'en_revision')
WHERE estado_nuevo_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'desestimado'
);

UPDATE public.historial_estados_reclamo
SET estado_anterior_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'en_proceso')
WHERE estado_anterior_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'pendiente_confirmacion'
);

UPDATE public.historial_estados_reclamo
SET estado_nuevo_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'en_proceso')
WHERE estado_nuevo_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'pendiente_confirmacion'
);

-- 6. Eliminar filas de los estados retirados
DELETE FROM public.estados_reclamo
WHERE codigo IN ('pendiente_confirmacion', 'desestimado');

-- 7. Agregar CHECK definitivo con los 4 estados operativos
ALTER TABLE public.estados_reclamo
    ADD CONSTRAINT estados_reclamo_codigo_check
    CHECK (codigo IN ('pendiente', 'en_proceso', 'en_revision', 'solucionado'));

COMMIT;
