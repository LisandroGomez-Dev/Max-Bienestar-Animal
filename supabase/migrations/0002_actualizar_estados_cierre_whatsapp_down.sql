-- Reversion de la migracion 0002: vuelve a los 3 estados originales.

ALTER TABLE public.sesiones_whatsapp
    DROP CONSTRAINT IF EXISTS sesiones_whatsapp_estado_cierre_activo_check;

ALTER TABLE public.sesiones_whatsapp
    ADD CONSTRAINT sesiones_whatsapp_estado_cierre_activo_check
    CHECK (
        estado_cierre_activo IN (
            'sin_cierre',
            'recolectando_evidencia',
            'esperando_confirmacion_jefe'
        )
    );
