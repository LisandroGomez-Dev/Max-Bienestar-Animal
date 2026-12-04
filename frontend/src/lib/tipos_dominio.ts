export interface CatalogoCategoria {
  id: number;
  nombre: string;
  slug: string;
  peso_prioridad: number;
}

export interface CatalogoBarrio {
  id: number;
  nombre: string;
  latitud_centroide: number | null;
  longitud_centroide: number | null;
}

export interface CatalogoEstado {
  id: number;
  codigo: string;
  nombre_visible: string;
}

export interface CatalogosOperativos {
  categorias: CatalogoCategoria[];
  barrios: CatalogoBarrio[];
  estados: CatalogoEstado[];
}

export interface BaseOperativa {
  direccion: string;
  latitud: number;
  longitud: number;
}

export interface EvidenciaResumen {
  id: number;
  tipo_medio: string;
  nombre_archivo_original: string;
  ruta_almacenamiento: string;
  tamano_bytes: number;
  resumen_ia_opcional: string | null;
}

export interface VisitaResumen {
  id: number;
  estado_visita: string;
  descripcion_resolucion: string;
  resumen_plan_entrega: string;
  confirmado_por_jefe_en: string | null;
  evidencias: EvidenciaResumen[];
}

export interface ReclamoItem {
  id: number;
  numero_contacto_sac: string;
  tipo_contacto: string;
  codigo_gestor_asignado: string;
  fecha_hora_contacto: string;
  categoria_nombre: string;
  descripcion_ciudadano: string;
  barrio_nombre: string | null;
  calle: string;
  altura: string;
  datos_adicionales_ubicacion: string;
  telefono_extraido: string | null;
  latitud: number | null;
  longitud: number | null;
  precision_ubicacion: string;
  requiere_respuesta_inmediata: boolean;
  cantidad_reiterados: number;
  estado_codigo: string;
  estado_nombre: string;
  enviado_a_sac_en: string | null;
  forma_cierre_sac: string | null;
  ultima_visita: VisitaResumen | null;
}

export interface ListaReclamosRespuesta {
  total: number;
  items: ReclamoItem[];
}

export interface ResultadoImportacionSAC {
  lote_id: number;
  nombre_archivo: string;
  total_filas: number;
  cantidad_insertados: number;
  cantidad_actualizados: number;
  cantidad_errores: number;
  detalle_errores: Array<{ fila?: string; error?: string }>;
}

export interface MesSerieDashboard {
  periodo: string;
  etiqueta: string;
  total: number;
  solucionados: number;
  pendientes: number;
  en_proceso: number;
  tasa_resolucion_pct: number;
  cumple_meta: boolean;
  es_mes_destacado: boolean;
}

export interface UltimoEnviadoSACItem {
  id: number;
  numero_contacto_sac: string;
  barrio_nombre: string;
  categoria_nombre: string;
  estado_codigo: string;
  estado_nombre: string;
  enviado_a_sac_en: string | null;
  forma_cierre_sac: string;
  descripcion_resolucion: string;
}

export interface AvanceSACGrupo {
  barrio?: string;
  categoria?: string;
  enviados_sac: number;
  pendientes_sac: number;
  en_revision: number;
  solucionados: number;
}

export interface ResumenDashboardEjecutivo {
  periodo: { desde: string; hasta: string };
  estado_sac?: string;
  meta_resolucion_mensual_pct: number;
  kpi_principal: {
    titulo: string;
    valor_pct: number;
    delta_vs_anterior_pts: number;
    en_meta: boolean;
    etiqueta_estado: string;
  };
  kpis_secundarios: {
    total: number;
    delta_total_pct: number;
    pendientes: number;
    delta_pendientes_pct: number;
    en_proceso: number;
    en_revision?: number;
    solucionados: number;
    delta_solucionados_pct: number;
    urgencias_activas: number;
    listos_para_sac: number;
    pendientes_envio_sac?: number;
    enviados_sac?: number;
    pct_enviados_sac?: number;
    sla_promedio_horas: number;
    delta_sla_horas: number;
  };
  evolucion_mensual: {
    pregunta: string;
    titulo_conclusivo: string;
    resumen_ejecutivo: string;
    meses: MesSerieDashboard[];
  };
  por_categoria: {
    pregunta: string;
    items: Array<{
      nombre: string;
      cantidad: number;
      porcentaje: number;
      es_principal: boolean;
    }>;
  };
  top_barrios_pendientes: {
    pregunta: string;
    items: Array<{
      barrio: string;
      activos: number;
      total: number;
      es_critico: boolean;
    }>;
  };
  resumen_gestion_sac?: {
    ultimos_enviados: UltimoEnviadoSACItem[];
    avance_por_barrio: AvanceSACGrupo[];
    avance_por_categoria: AvanceSACGrupo[];
  };
}

export interface AgregadoPeriodoComparacion {
  total: number;
  pendientes: number;
  en_proceso: number;
  solucionados: number;
  urgencias_activas: number;
  listos_para_sac: number;
  total_reiterados: number;
  tasa_resolucion_pct: number;
  sla_promedio_horas: number;
}

export interface ComparacionRangosRespuesta {
  periodo_a: AgregadoPeriodoComparacion;
  periodo_b: AgregadoPeriodoComparacion;
  diferencias: {
    variacion_total_pct: number;
    variacion_solucionados_pct: number;
    diferencia_tasa_resolucion_pts: number;
    diferencia_sla_horas: number;
    diferencia_reiterados: number;
  };
}

export interface PuntoMapaReclamo {
  id: number;
  numero_contacto_sac: string;
  categoria: string;
  estado_codigo: string;
  estado_nombre: string;
  barrio: string;
  direccion: string;
  latitud: number;
  longitud: number;
  precision_ubicacion: string;
  requiere_respuesta_inmediata: boolean;
}

export interface DatosMapaRespuesta {
  base_operativa: BaseOperativa;
  puntos: PuntoMapaReclamo[];
}

export interface ParadaRuta {
  orden_parada: number;
  reclamo_id: number;
  numero_contacto_sac: string;
  categoria_nombre: string;
  barrio_nombre: string | null;
  direccion: string;
  latitud: number | null;
  longitud: number | null;
  distancia_desde_anterior_km: number;
  puntaje_prioridad: number;
  aceptada_por_jefe: boolean;
  requiere_respuesta_inmediata: boolean;
  enlace_google_maps: string | null;
}

export interface PlanRutaRespuesta {
  id: number;
  fecha_planificada: string;
  origen_direccion: string;
  origen_latitud: number;
  origen_longitud: number;
  distancia_total_estimada_km: number;
  estrategia_utilizada: string;
  paradas: ParadaRuta[];
  reclamos_sin_coordenadas: string[];
}

export interface ParadaTarjetaChat {
  orden_parada: number;
  reclamo_id: number;
  numero_contacto_sac: string;
  categoria_nombre: string;
  barrio_nombre: string;
  direccion: string;
  distancia_desde_anterior_km: number;
  requiere_respuesta_inmediata: boolean;
  aceptada_por_jefe: boolean;
  enlace_google_maps: string | null;
}

export interface CasoEnProcesoCercano {
  reclamo_id: number;
  numero_contacto_sac: string;
  categoria_nombre: string;
  barrio_nombre: string;
  direccion: string;
  distancia_km: number;
}

export interface DatosInteractivosRuta {
  tipo: "tarjetas_ruta";
  plan_id: number;
  origen_direccion: string;
  distancia_total_km: number;
  enlace_ruta_completa_maps: string | null;
  reclamos_sin_coordenadas: string[];
  paradas: ParadaTarjetaChat[];
  en_proceso_cercanos?: CasoEnProcesoCercano[];
  filtro_aplicado?: string | null;
  estrategia_utilizada?: string | null;
}

export interface AlertaSlaExterna {
  reclamo_id: number;
  numero_contacto_sac: string;
  barrio_nombre: string;
  categoria_nombre: string;
  horas_antiguedad: number;
}

export interface RecomendacionRutaDiaria {
  barrio_id: number;
  barrio_nombre: string;
  total_casos: number;
  urgentes: number;
  sla_en_riesgo: number;
  reiterados_altos: number;
  distancia_km: number;
  categoria_dominante: string;
  total_en_proceso: number;
  motivo_corto: string;
  comando_directo: string;
  alertas_sla_externas?: AlertaSlaExterna[];
}

export interface DatosInteractivosSelectorModoRuta {
  tipo: "tarjeta_selector_modo_ruta";
  total_pendientes: number;
  total_urgentes: number;
  cantidad_barrios: number;
  cantidad_categorias: number;
  cantidad_barrios_urgentes: number;
  cantidad_categorias_urgentes: number;
  recomendacion_diaria?: RecomendacionRutaDiaria | null;
}

export interface BarrioRutaResumen {
  barrio_id: number;
  barrio_nombre: string;
  total_casos: number;
  urgentes: number;
  con_coordenadas: number;
  distancia_desde_base_km: number;
  recomendado: boolean;
  comando_directo?: string;
}

export interface RecomendadoSelectorBarrio {
  barrio_id: number;
  barrio_nombre: string;
  total_casos: number;
  urgentes: number;
  distancia_km: number;
  motivo_corto: string;
  comando_directo: string;
  etiqueta_boton: string;
}

export interface DatosInteractivosSelectorBarrios {
  tipo: "tarjeta_selector_barrios";
  contexto_filtro: "general" | "categoria" | "urgencias";
  categoria_id: number | null;
  categoria_nombre: string | null;
  solo_urgentes: boolean;
  total_casos_filtro?: number;
  total_urgentes_filtro?: number;
  recomendacion_texto: string;
  recomendado_destacado?: RecomendadoSelectorBarrio | null;
  barrios: BarrioRutaResumen[];
}

export interface CategoriaRutaResumen {
  categoria_id: number;
  categoria_nombre: string;
  total_casos: number;
  urgentes: number;
  cantidad_barrios: number;
  barrio_top_nombre?: string | null;
  recomendado: boolean;
  comando_directo?: string;
}

export interface RecomendadoSelectorCategoria {
  categoria_id: number;
  categoria_nombre: string;
  total_casos: number;
  urgentes: number;
  cantidad_barrios: number;
  barrio_top_nombre?: string | null;
  motivo_corto: string;
  comando_directo: string;
  etiqueta_boton: string;
}

export interface DatosInteractivosSelectorCategorias {
  tipo: "tarjeta_selector_categorias";
  solo_urgentes: boolean;
  barrio_id?: number | null;
  barrio_nombre?: string | null;
  total_casos_filtro?: number;
  total_urgentes_filtro?: number;
  recomendacion_texto: string;
  recomendado_destacado?: RecomendadoSelectorCategoria | null;
  categorias: CategoriaRutaResumen[];
}

export interface DatosInteractivosSelectorUrgenciasModo {
  tipo: "tarjeta_selector_urgencias_modo";
  total_urgentes: number;
  cantidad_barrios_urgentes: number;
  cantidad_categorias_urgentes: number;
}

export interface DatosInteractivosPreguntaFotos {
  tipo: "tarjeta_pregunta_fotos";
  reclamo_id: number;
  visita_id: number;
  numero_contacto_sac: string;
  categoria_nombre: string;
  direccion: string;
  barrio_nombre: string;
  descripcion_resolucion: string;
  cantidad_evidencias: number;
  aviso_superior: string | null;
  resuelta: boolean;
}

export interface DatosInteractivosFichaReclamo {
  tipo: "tarjeta_ficha_reclamo";
  reclamo_id: number;
  numero_contacto_sac: string;
  estado_codigo: string;
  estado_nombre: string;
  categoria_nombre: string;
  requiere_respuesta_inmediata: boolean;
  cantidad_reiterados: number;
  direccion: string;
  barrio_nombre: string;
  telefono: string | null;
  descripcion_ciudadano: string;
  notas_ubicacion: string | null;
  guia_protocolo: string;
  enlace_google_maps: string | null;
  respuesta_ia_especifica: string | null;
}

export interface DatosInteractivosPlanEntrega {
  tipo: "tarjeta_plan_entrega";
  reclamo_id: number;
  visita_id: number;
  numero_contacto_sac: string;
  categoria_nombre: string;
  direccion: string;
  barrio_nombre: string;
  descripcion_resolucion: string;
  cantidad_evidencias: number;
  estado_plan: "pendiente_confirmacion" | "confirmado" | "anulado";
  aviso_superior: string | null;
}

export interface SiguienteParadaSugerida {
  reclamo_id: number;
  numero_contacto_sac: string;
  categoria_nombre: string;
  barrio_nombre: string;
  direccion: string;
  distancia_km: number;
  requiere_respuesta_inmediata: boolean;
  enlace_google_maps: string | null;
}

export interface DatosInteractivosCierreResultado {
  tipo: "tarjeta_cierre_resultado";
  reclamo_id: number;
  numero_contacto_sac: string;
  categoria_nombre: string;
  direccion: string;
  barrio_nombre: string;
  estado_resultado:
    | "solucionado"
    | "en_revision"
    | "anulado"
    | "falta_descripcion"
    | "corrigiendo_descripcion";
  titulo: string;
  detalle: string;
  cantidad_evidencias: number | null;
  cantidad_casos?: number;
  numeros_sac?: string[];
  siguiente_parada_sugerida?: SiguienteParadaSugerida | null;
}

export type DatosInteractivosSimulador = (
  | DatosInteractivosRuta
  | DatosInteractivosSelectorModoRuta
  | DatosInteractivosSelectorBarrios
  | DatosInteractivosSelectorCategorias
  | DatosInteractivosSelectorUrgenciasModo
  | DatosInteractivosPreguntaFotos
  | DatosInteractivosFichaReclamo
  | DatosInteractivosPlanEntrega
  | DatosInteractivosCierreResultado
) & {
  saludo_del_dia?: string | null;
};

export interface MensajeSimulador {
  id: number;
  direccion: "entrante" | "saliente";
  tipo_contenido: string;
  contenido_texto: string;
  referencia_media: string | null;
  agente_responsable: string | null;
  id_traza: string | null;
  creado_en: string;
  datos_interactivos?: DatosInteractivosSimulador | null;
}

export interface TrazaAgente {
  id: number;
  id_traza: string;
  nombre_agente: string;
  modelo_ia: string;
  tokens_entrada: number;
  tokens_salida: number;
  costo_estimado_usd: number;
  latencia_ms: number;
  herramientas_usadas: string[];
  estado: string;
  creado_en?: string;
}

export interface HistorialSimuladorRespuesta {
  identificador_telefono: string;
  estado_cierre_activo: string;
  ultimo_plan_ruta_id: number | null;
  mensajes: MensajeSimulador[];
  trazas: TrazaAgente[];
  resumen_consumo: {
    total_ejecuciones: number;
    tokens_entrada_total: number;
    tokens_salida_total: number;
    costo_estimado_total_usd: number;
  };
}
