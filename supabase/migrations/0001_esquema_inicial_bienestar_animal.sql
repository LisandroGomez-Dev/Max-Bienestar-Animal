-- ==============================================================================
-- Migracion 0001: Esquema Inicial Bienestar Animal Agente (PostgreSQL 17 + PostGIS)
-- Todas las entidades, columnas, indices y politicas usan nombres en espanol.
-- ==============================================================================

BEGIN;

-- 1. Extension PostGIS en esquema extensions (estandar Supabase)
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA extensions;
SET search_path TO public, extensions;

-- 2. Funciones de trigger reutilizables
CREATE OR REPLACE FUNCTION public.actualizar_marca_tiempo()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.actualizado_en = NOW();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION public.sincronizar_punto_geografico_reclamo()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.latitud IS NOT NULL AND NEW.longitud IS NOT NULL THEN
        NEW.coordenadas = extensions.ST_SetSRID(
            extensions.ST_MakePoint(NEW.longitud, NEW.latitud),
            4326
        )::extensions.geography;
    ELSE
        NEW.coordenadas = NULL;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION public.sincronizar_centroide_barrio()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.latitud_centroide IS NOT NULL AND NEW.longitud_centroide IS NOT NULL THEN
        NEW.coordenadas_centroide = extensions.ST_SetSRID(
            extensions.ST_MakePoint(NEW.longitud_centroide, NEW.latitud_centroide),
            4326
        )::extensions.geography;
    ELSE
        NEW.coordenadas_centroide = NULL;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION public.sincronizar_origen_plan_ruta()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.origen_latitud IS NOT NULL AND NEW.origen_longitud IS NOT NULL THEN
        NEW.origen_coordenadas = extensions.ST_SetSRID(
            extensions.ST_MakePoint(NEW.origen_longitud, NEW.origen_latitud),
            4326
        )::extensions.geography;
    ELSE
        NEW.origen_coordenadas = NULL;
    END IF;
    RETURN NEW;
END;
$$;

-- ==============================================================================
-- 3. Tablas de Catalogo
-- ==============================================================================

CREATE TABLE public.categorias_problema (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL UNIQUE,
    slug VARCHAR(120) NOT NULL UNIQUE,
    peso_prioridad INTEGER NOT NULL DEFAULT 1 CHECK (peso_prioridad >= 1 AND peso_prioridad <= 10),
    guia_protocolo TEXT NOT NULL DEFAULT '',
    esta_activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.barrios (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(140) NOT NULL,
    nombre_normalizado VARCHAR(140) NOT NULL UNIQUE,
    latitud_centroide DOUBLE PRECISION,
    longitud_centroide DOUBLE PRECISION,
    coordenadas_centroide extensions.geography(Point, 4326),
    esta_activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TRIGGER trg_barrios_centroide
    BEFORE INSERT OR UPDATE OF latitud_centroide, longitud_centroide ON public.barrios
    FOR EACH ROW EXECUTE FUNCTION public.sincronizar_centroide_barrio();

CREATE TABLE public.estados_reclamo (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo VARCHAR(40) NOT NULL UNIQUE CHECK (
        codigo IN ('pendiente', 'en_proceso', 'pendiente_confirmacion', 'solucionado', 'desestimado')
    ),
    nombre_visible VARCHAR(80) NOT NULL,
    orden_visual INTEGER NOT NULL DEFAULT 0,
    esta_activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE public.lotes_importacion_sac (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_archivo VARCHAR(255) NOT NULL,
    total_filas INTEGER NOT NULL DEFAULT 0 CHECK (total_filas >= 0),
    cantidad_insertados INTEGER NOT NULL DEFAULT 0 CHECK (cantidad_insertados >= 0),
    cantidad_actualizados INTEGER NOT NULL DEFAULT 0 CHECK (cantidad_actualizados >= 0),
    cantidad_errores INTEGER NOT NULL DEFAULT 0 CHECK (cantidad_errores >= 0),
    detalle_errores_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    importado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ==============================================================================
-- 4. Entidad Central: reclamos
-- ==============================================================================

CREATE TABLE public.reclamos (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_contacto_sac VARCHAR(32) NOT NULL UNIQUE,
    tipo_contacto VARCHAR(60) NOT NULL DEFAULT 'Reclamo',
    codigo_gestor_asignado VARCHAR(32) NOT NULL DEFAULT '320',
    lote_importacion_sac_id BIGINT REFERENCES public.lotes_importacion_sac(id) ON DELETE SET NULL,
    fecha_hora_contacto TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fecha_hora_asignacion_sac TIMESTAMPTZ,
    fecha_hora_visualizado_sac TIMESTAMPTZ,
    categoria_problema_id BIGINT NOT NULL REFERENCES public.categorias_problema(id) ON DELETE RESTRICT,
    descripcion_ciudadano TEXT NOT NULL DEFAULT '',
    barrio_id BIGINT REFERENCES public.barrios(id) ON DELETE SET NULL,
    calle VARCHAR(180) NOT NULL DEFAULT '',
    altura VARCHAR(40) NOT NULL DEFAULT 'S/N',
    datos_adicionales_ubicacion TEXT NOT NULL DEFAULT '',
    telefono_extraido VARCHAR(40),
    latitud DOUBLE PRECISION,
    longitud DOUBLE PRECISION,
    coordenadas extensions.geography(Point, 4326),
    precision_ubicacion VARCHAR(32) NOT NULL DEFAULT 'sin_ubicacion' CHECK (
        precision_ubicacion IN ('exacta_sac', 'geocodificada_calle', 'centroide_barrio', 'sin_ubicacion')
    ),
    requiere_respuesta_inmediata BOOLEAN NOT NULL DEFAULT FALSE,
    cantidad_reiterados INTEGER NOT NULL DEFAULT 0 CHECK (cantidad_reiterados >= 0),
    fecha_ultimo_reiterado TIMESTAMPTZ,
    estado_reclamo_id BIGINT NOT NULL REFERENCES public.estados_reclamo(id) ON DELETE RESTRICT,
    enviado_a_sac_en TIMESTAMPTZ,
    forma_cierre_sac VARCHAR(120),
    esta_activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_reclamos_actualizado_en
    BEFORE UPDATE ON public.reclamos
    FOR EACH ROW EXECUTE FUNCTION public.actualizar_marca_tiempo();

CREATE TRIGGER trg_reclamos_coordenadas
    BEFORE INSERT OR UPDATE OF latitud, longitud ON public.reclamos
    FOR EACH ROW EXECUTE FUNCTION public.sincronizar_punto_geografico_reclamo();

-- ==============================================================================
-- 5. Planificacion de Rutas, Visitas de Campo, Evidencias y Auditoria
-- ==============================================================================

CREATE TABLE public.planes_ruta (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fecha_planificada DATE NOT NULL DEFAULT CURRENT_DATE,
    origen_direccion VARCHAR(255) NOT NULL,
    origen_latitud DOUBLE PRECISION NOT NULL,
    origen_longitud DOUBLE PRECISION NOT NULL,
    origen_coordenadas extensions.geography(Point, 4326),
    distancia_total_estimada_km NUMERIC(8, 2) NOT NULL DEFAULT 0 CHECK (distancia_total_estimada_km >= 0),
    estrategia_utilizada VARCHAR(100) NOT NULL DEFAULT 'vecino_mas_cercano_2opt',
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_planes_ruta_origen
    BEFORE INSERT OR UPDATE OF origen_latitud, origen_longitud ON public.planes_ruta
    FOR EACH ROW EXECUTE FUNCTION public.sincronizar_origen_plan_ruta();

CREATE TABLE public.paradas_ruta (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plan_ruta_id BIGINT NOT NULL REFERENCES public.planes_ruta(id) ON DELETE CASCADE,
    reclamo_id BIGINT NOT NULL REFERENCES public.reclamos(id) ON DELETE CASCADE,
    orden_parada INTEGER NOT NULL CHECK (orden_parada >= 1),
    distancia_desde_anterior_km NUMERIC(8, 2) NOT NULL DEFAULT 0 CHECK (distancia_desde_anterior_km >= 0),
    puntaje_prioridad NUMERIC(8, 2) NOT NULL DEFAULT 0,
    aceptada_por_jefe BOOLEAN NOT NULL DEFAULT FALSE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_parada_plan_reclamo UNIQUE (plan_ruta_id, reclamo_id)
);

CREATE TABLE public.visitas_campo (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reclamo_id BIGINT NOT NULL REFERENCES public.reclamos(id) ON DELETE CASCADE,
    plan_ruta_id BIGINT REFERENCES public.planes_ruta(id) ON DELETE SET NULL,
    iniciada_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finalizada_en TIMESTAMPTZ,
    descripcion_resolucion TEXT NOT NULL DEFAULT '',
    resumen_plan_entrega TEXT NOT NULL DEFAULT '',
    confirmado_por_jefe_en TIMESTAMPTZ,
    mensaje_confirmacion_jefe TEXT,
    estado_visita VARCHAR(32) NOT NULL DEFAULT 'en_curso' CHECK (
        estado_visita IN ('en_curso', 'borrador_cierre', 'confirmada', 'cancelada')
    ),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_visita_confirmada_requiere_descripcion CHECK (
        estado_visita <> 'confirmada'
        OR (char_length(btrim(descripcion_resolucion)) >= 10 AND confirmado_por_jefe_en IS NOT NULL)
    )
);

CREATE TRIGGER trg_visitas_campo_actualizado_en
    BEFORE UPDATE ON public.visitas_campo
    FOR EACH ROW EXECUTE FUNCTION public.actualizar_marca_tiempo();

CREATE TABLE public.evidencias_visita (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visita_campo_id BIGINT NOT NULL REFERENCES public.visitas_campo(id) ON DELETE CASCADE,
    tipo_medio VARCHAR(24) NOT NULL DEFAULT 'imagen' CHECK (tipo_medio IN ('imagen', 'audio', 'documento')),
    ruta_almacenamiento TEXT NOT NULL,
    nombre_archivo_original VARCHAR(255) NOT NULL,
    tamano_bytes BIGINT NOT NULL DEFAULT 0 CHECK (tamano_bytes >= 0),
    resumen_ia_opcional TEXT,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.historial_estados_reclamo (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reclamo_id BIGINT NOT NULL REFERENCES public.reclamos(id) ON DELETE CASCADE,
    estado_anterior_id BIGINT REFERENCES public.estados_reclamo(id) ON DELETE RESTRICT,
    estado_nuevo_id BIGINT NOT NULL REFERENCES public.estados_reclamo(id) ON DELETE RESTRICT,
    origen_cambio VARCHAR(32) NOT NULL CHECK (
        origen_cambio IN ('panel_web', 'agente_whatsapp', 'importacion_sac', 'sistema')
    ),
    observacion TEXT NOT NULL DEFAULT '',
    cambiado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ==============================================================================
-- 6. Sesiones WhatsApp, Mensajes, Trazas de Agentes y Configuracion SaaS
-- ==============================================================================

CREATE TABLE public.sesiones_whatsapp (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    identificador_telefono VARCHAR(64) NOT NULL UNIQUE,
    canal VARCHAR(24) NOT NULL DEFAULT 'simulador' CHECK (canal IN ('simulador', 'meta_cloud')),
    estado_cierre_activo VARCHAR(40) NOT NULL DEFAULT 'sin_cierre' CHECK (
        estado_cierre_activo IN ('sin_cierre', 'recolectando_evidencia', 'esperando_confirmacion_jefe')
    ),
    reclamo_en_cierre_id BIGINT REFERENCES public.reclamos(id) ON DELETE SET NULL,
    visita_borrador_id BIGINT REFERENCES public.visitas_campo(id) ON DELETE SET NULL,
    ultimo_plan_ruta_id BIGINT REFERENCES public.planes_ruta(id) ON DELETE SET NULL,
    contexto_resumido_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    ultima_actividad_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.mensajes_whatsapp (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sesion_whatsapp_id BIGINT NOT NULL REFERENCES public.sesiones_whatsapp(id) ON DELETE CASCADE,
    direccion VARCHAR(16) NOT NULL CHECK (direccion IN ('entrante', 'saliente')),
    tipo_contenido VARCHAR(24) NOT NULL DEFAULT 'texto',
    contenido_texto TEXT NOT NULL DEFAULT '',
    referencia_media TEXT,
    agente_responsable VARCHAR(80),
    id_traza VARCHAR(64),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.trazas_ejecucion_agentes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_traza VARCHAR(64) NOT NULL,
    sesion_whatsapp_id BIGINT REFERENCES public.sesiones_whatsapp(id) ON DELETE SET NULL,
    nombre_agente VARCHAR(80) NOT NULL,
    modelo_ia VARCHAR(80) NOT NULL,
    tokens_entrada INTEGER NOT NULL DEFAULT 0 CHECK (tokens_entrada >= 0),
    tokens_salida INTEGER NOT NULL DEFAULT 0 CHECK (tokens_salida >= 0),
    costo_estimado_usd NUMERIC(10, 6) NOT NULL DEFAULT 0 CHECK (costo_estimado_usd >= 0),
    latencia_ms INTEGER NOT NULL DEFAULT 0 CHECK (latencia_ms >= 0),
    herramientas_usadas JSONB NOT NULL DEFAULT '[]'::jsonb,
    estado VARCHAR(24) NOT NULL CHECK (estado IN ('exito', 'error', 'degradado', 'bloqueado_hitl')),
    mensaje_error TEXT,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.configuraciones_sistema (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    clave VARCHAR(100) NOT NULL UNIQUE,
    valor_json JSONB NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_configuraciones_sistema_actualizado_en
    BEFORE UPDATE ON public.configuraciones_sistema
    FOR EACH ROW EXECUTE FUNCTION public.actualizar_marca_tiempo();

-- ==============================================================================
-- 7. Indices de Alto Rendimiento (FKs + Espaciales + Analitica + Bandeja SAC)
-- ==============================================================================

CREATE INDEX idx_barrios_coordenadas_gist ON public.barrios USING GIST (coordenadas_centroide);

CREATE INDEX idx_reclamos_lote_importacion ON public.reclamos(lote_importacion_sac_id);
CREATE INDEX idx_reclamos_categoria_problema ON public.reclamos(categoria_problema_id);
CREATE INDEX idx_reclamos_barrio ON public.reclamos(barrio_id);
CREATE INDEX idx_reclamos_estado ON public.reclamos(estado_reclamo_id);
CREATE INDEX idx_reclamos_coordenadas_gist ON public.reclamos USING GIST (coordenadas);
CREATE INDEX idx_reclamos_estado_fecha ON public.reclamos(estado_reclamo_id, fecha_hora_contacto DESC) WHERE esta_activo = TRUE;
CREATE INDEX idx_reclamos_urgencias_activas ON public.reclamos(fecha_hora_contacto DESC) WHERE requiere_respuesta_inmediata = TRUE AND esta_activo = TRUE;
CREATE INDEX idx_reclamos_bandeja_sac ON public.reclamos(actualizado_en DESC) WHERE enviado_a_sac_en IS NULL AND esta_activo = TRUE;

CREATE INDEX idx_paradas_ruta_plan ON public.paradas_ruta(plan_ruta_id, orden_parada);
CREATE INDEX idx_paradas_ruta_reclamo ON public.paradas_ruta(reclamo_id);

CREATE INDEX idx_visitas_campo_reclamo ON public.visitas_campo(reclamo_id);
CREATE INDEX idx_visitas_campo_plan_ruta ON public.visitas_campo(plan_ruta_id);
CREATE INDEX idx_evidencias_visita_visita ON public.evidencias_visita(visita_campo_id);

CREATE INDEX idx_historial_reclamo_fecha ON public.historial_estados_reclamo(reclamo_id, cambiado_en DESC);
CREATE INDEX idx_historial_estado_anterior ON public.historial_estados_reclamo(estado_anterior_id);
CREATE INDEX idx_historial_estado_nuevo ON public.historial_estados_reclamo(estado_nuevo_id);

CREATE INDEX idx_sesiones_reclamo_cierre ON public.sesiones_whatsapp(reclamo_en_cierre_id);
CREATE INDEX idx_sesiones_visita_borrador ON public.sesiones_whatsapp(visita_borrador_id);
CREATE INDEX idx_sesiones_ultimo_plan ON public.sesiones_whatsapp(ultimo_plan_ruta_id);

CREATE INDEX idx_mensajes_whatsapp_sesion_fecha ON public.mensajes_whatsapp(sesion_whatsapp_id, creado_en DESC);
CREATE INDEX idx_trazas_agentes_sesion_fecha ON public.trazas_ejecucion_agentes(sesion_whatsapp_id, creado_en DESC);
CREATE INDEX idx_trazas_agentes_id_traza ON public.trazas_ejecucion_agentes(id_traza);

-- ==============================================================================
-- 8. Seguridad RLS (Habilitado en todas las tablas, sin acceso publico anon)
-- ==============================================================================

ALTER TABLE public.categorias_problema ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.barrios ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.estados_reclamo ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lotes_importacion_sac ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reclamos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.planes_ruta ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.paradas_ruta ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.visitas_campo ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evidencias_visita ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.historial_estados_reclamo ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sesiones_whatsapp ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mensajes_whatsapp ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.trazas_ejecucion_agentes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.configuraciones_sistema ENABLE ROW LEVEL SECURITY;

-- Politicas: acceso permitido unicamente a usuarios autenticados (service_role bypass nativo en backend)
DO $$
DECLARE
    nombre_tabla TEXT;
    tablas TEXT[] := ARRAY[
        'categorias_problema', 'barrios', 'estados_reclamo', 'lotes_importacion_sac',
        'reclamos', 'planes_ruta', 'paradas_ruta', 'visitas_campo',
        'evidencias_visita', 'historial_estados_reclamo', 'sesiones_whatsapp',
        'mensajes_whatsapp', 'trazas_ejecucion_agentes', 'configuraciones_sistema'
    ];
BEGIN
    FOREACH nombre_tabla IN ARRAY tablas LOOP
        EXECUTE format(
            'CREATE POLICY "equipo_autenticado_acceso_total_%I" ON public.%I FOR ALL TO authenticated USING (auth.uid() IS NOT NULL) WITH CHECK (auth.uid() IS NOT NULL);',
            nombre_tabla, nombre_tabla
        );
    END LOOP;
END;
$$;

-- ==============================================================================
-- 9. Bucket Privado de Evidencias en Supabase Storage
-- ==============================================================================

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'evidencias-visitas',
    'evidencias-visitas',
    FALSE,
    10485760,
    ARRAY['image/jpeg', 'image/png', 'image/webp', 'audio/ogg', 'audio/mpeg', 'application/pdf']
)
ON CONFLICT (id) DO NOTHING;

CREATE POLICY "evidencias_autenticados_lectura"
ON storage.objects FOR SELECT TO authenticated
USING (bucket_id = 'evidencias-visitas' AND auth.uid() IS NOT NULL);

CREATE POLICY "evidencias_autenticados_escritura"
ON storage.objects FOR INSERT TO authenticated
WITH CHECK (bucket_id = 'evidencias-visitas' AND auth.uid() IS NOT NULL);

CREATE POLICY "evidencias_autenticados_borrado"
ON storage.objects FOR DELETE TO authenticated
USING (bucket_id = 'evidencias-visitas' AND auth.uid() IS NOT NULL);

-- ==============================================================================
-- 10. Datos Semilla de Catalogos (Corrientes Capital)
-- ==============================================================================

INSERT INTO public.estados_reclamo (codigo, nombre_visible, orden_visual) VALUES
    ('pendiente', 'Pendiente', 1),
    ('en_proceso', 'En proceso', 2),
    ('pendiente_confirmacion', 'Pendiente de confirmación', 3),
    ('solucionado', 'Solucionado', 4),
    ('desestimado', 'Desestimado', 5)
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO public.categorias_problema (nombre, slug, peso_prioridad, guia_protocolo) VALUES
    ('Razas Peligrosas', 'razas-peligrosas', 10, 'Prioridad maxima. Verificar animales sueltos sin bozal ni correa en via publica, identificar propietario, labrar acta de intimacion y evaluar riesgo inmediato para vecinos y ninos.'),
    ('Animal herido en vía pública', 'animal-herido-via-publica', 9, 'Evaluar estado clinico inicial, asegurar perimetro para evitar accidentes de transito y coordinar traslado veterinario urgente si hay hemorragia o fractura.'),
    ('Maltrato animal', 'maltrato-animal', 8, 'Constatar condiciones de alojamiento, agua, alimentacion, cadena corta o lesiones visibles. Documentar con descripcion detallada y fotos de respaldo si corresponden segun Ley 14.346.'),
    ('Perro mordedor / Agresión', 'perro-mordedor-agresion', 8, 'Verificar situacion de mordedura o amenaza, solicitar libreta antirrabica del propietario y notificar observacion antirrabica obligatoria.'),
    ('Abandono de animales', 'abandono-animales', 6, 'Constatar presencia de animales sin resguardo ni responsables en domicilio deshabitado o via publica y registrar testigos si los hubiera.'),
    ('Venta ilegal de fauna / animales', 'venta-ilegal-animales', 7, 'Verificar comercializacion irregular en via publica o domicilio, identificar especies (ej. aves/loros) y dar intervencion a inspectores/fauna si corresponde.')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO public.barrios (nombre, nombre_normalizado, latitud_centroide, longitud_centroide) VALUES
    ('GALVAN', 'galvan', -27.48505, -58.85161),
    ('LAS MIL VIVIENDAS', 'las mil viviendas', -27.48890, -58.81850),
    ('LOMAS', 'lomas', -27.47920, -58.78640),
    ('DR. MONTAÑA', 'dr montana', -27.51889, -58.79011),
    ('CENTRO', 'centro', -27.46921, -58.83063),
    ('SAN MARTIN', 'san martin', -27.47480, -58.83650),
    ('CAMBA CUA', 'camba cua', -27.46480, -58.84210),
    ('MOLINA PUNTA', 'molina punta', -27.44250, -58.78890),
    ('LAGUNA SECA', 'laguna seca', -27.48650, -58.80120),
    ('SAN GERONIMO', 'san geronimo', -27.47120, -58.80450),
    ('17 DE AGOSTO', '17 de agosto', -27.49850, -58.80210),
    ('INDEPENDENCIA', 'independencia', -27.50320, -58.82840),
    ('QUINTA FERRE', 'quinta ferre', -27.48410, -58.83680),
    ('BERON DE ASTRADA', 'beron de astrada', -27.47750, -58.82940),
    ('SANTA ROSA', 'santa rosa', -27.47630, -58.81990),
    ('PONCE', 'ponce', -27.49240, -58.77450)
ON CONFLICT (nombre_normalizado) DO NOTHING;

INSERT INTO public.configuraciones_sistema (clave, valor_json, descripcion) VALUES
    (
        'base_operativa_ubicacion',
        '{"direccion": "Base Operativa Bienestar Animal - Corrientes Capital", "latitud": -27.46921, "longitud": -58.83063}'::jsonb,
        'Punto de partida configurable por el equipo para el calculo diario de rutas'
    ),
    (
        'meta_resolucion_mensual_pct',
        '{"valor": 80}'::jsonb,
        'Porcentaje objetivo de resolucion mensual mostrado en linea de meta del Dashboard'
    ),
    (
        'sla_respuesta_inmediata_horas',
        '{"valor": 24}'::jsonb,
        'Objetivo maximo en horas para casos marcados con Respuesta Inmediata'
    ),
    (
        'estado_suscripcion_servicio',
        '{"estado": "activo", "motivo": "Servicio operativo habilitado"}'::jsonb,
        'Interruptor de gobernanza SaaS administrado por el proveedor del servicio'
    )
ON CONFLICT (clave) DO NOTHING;

COMMIT;
