-- ==============================================================================
-- Reversion 0003: Restaura los 5 estados originales si hiciera falta rollback.
-- ==============================================================================

BEGIN;

ALTER TABLE public.estados_reclamo
    DROP CONSTRAINT IF EXISTS estados_reclamo_codigo_check;

INSERT INTO public.estados_reclamo (codigo, nombre_visible, orden_visual, esta_activo)
VALUES
    ('pendiente_confirmacion', 'Pendiente de confirmación', 3, TRUE),
    ('desestimado', 'Desestimado', 5, TRUE)
ON CONFLICT (codigo) DO UPDATE
SET nombre_visible = EXCLUDED.nombre_visible,
    orden_visual = EXCLUDED.orden_visual,
    esta_activo = TRUE;

UPDATE public.estados_reclamo SET orden_visual = 4 WHERE codigo = 'solucionado';

UPDATE public.reclamos r
SET estado_reclamo_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'desestimado')
WHERE r.estado_reclamo_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'en_revision'
);

UPDATE public.historial_estados_reclamo
SET estado_anterior_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'desestimado')
WHERE estado_anterior_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'en_revision'
);

UPDATE public.historial_estados_reclamo
SET estado_nuevo_id = (SELECT id FROM public.estados_reclamo WHERE codigo = 'desestimado')
WHERE estado_nuevo_id IN (
    SELECT id FROM public.estados_reclamo WHERE codigo = 'en_revision'
);

DELETE FROM public.estados_reclamo WHERE codigo = 'en_revision';

ALTER TABLE public.estados_reclamo
    ADD CONSTRAINT estados_reclamo_codigo_check
    CHECK (codigo IN ('pendiente', 'en_proceso', 'pendiente_confirmacion', 'solucionado', 'desestimado'));

COMMIT;
