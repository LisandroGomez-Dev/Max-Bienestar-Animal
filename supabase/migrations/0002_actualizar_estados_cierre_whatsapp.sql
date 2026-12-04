-- Amplia el CHECK de sesiones_whatsapp.estado_cierre_activo para alinear Supabase
-- con los 5 estados HITL de EstadoCierreWhatsApp en Python.

ALTER TABLE public.sesiones_whatsapp
    DROP CONSTRAINT IF EXISTS sesiones_whatsapp_estado_cierre_activo_check;

ALTER TABLE public.sesiones_whatsapp
    ADD CONSTRAINT sesiones_whatsapp_estado_cierre_activo_check
    CHECK (
        estado_cierre_activo IN (
            'sin_cierre',
            'recolectando_evidencia',
            'preguntando_fotos',
            'esperando_confirmacion_jefe',
            'corrigiendo_descripcion'
        )
    );
