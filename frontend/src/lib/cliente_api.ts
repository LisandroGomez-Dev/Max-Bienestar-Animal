import type {
  BaseOperativa,
  CatalogosOperativos,
  ComparacionRangosRespuesta,
  DatosMapaRespuesta,
  HistorialSimuladorRespuesta,
  ListaReclamosRespuesta,
  PlanRutaRespuesta,
  ReclamoItem,
  ResultadoImportacionSAC,
  ResumenDashboardEjecutivo,
  TrazaAgente,
} from "./tipos_dominio";

const URL_BASE_API =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

const CLAVE_SESSION_STORAGE = "bienestar_animal_clave_equipo";

const CACHE_CLIENTE = new Map<string, { datos: unknown; guardadoEn: number }>();
const PROMESAS_EN_VUELO = new Map<string, Promise<unknown>>();
let precargaIniciada = false;

export function obtenerCacheCliente<T>(
  clave: string,
  maxEdadMs = 120_000
): T | null {
  const entrada = CACHE_CLIENTE.get(clave);
  if (!entrada) return null;
  if (Date.now() - entrada.guardadoEn > maxEdadMs) {
    return null;
  }
  return entrada.datos as T;
}

export function guardarCacheCliente(clave: string, datos: unknown): void {
  CACHE_CLIENTE.set(clave, { datos, guardadoEn: Date.now() });
}

export function invalidarCacheCliente(prefijo?: string): void {
  if (!prefijo) {
    CACHE_CLIENTE.clear();
    precargaIniciada = false;
    return;
  }
  for (const clave of Array.from(CACHE_CLIENTE.keys())) {
    if (clave.startsWith(prefijo)) {
      CACHE_CLIENTE.delete(clave);
    }
  }
}

export class ErrorClienteAPI extends Error {
  estadoHttp: number;
  codigo: string;

  constructor(mensaje: string, estadoHttp: number, codigo: string) {
    super(mensaje);
    this.estadoHttp = estadoHttp;
    this.codigo = codigo;
  }
}

export function guardarClaveEquipo(clave: string): void {
  if (typeof window !== "undefined") {
    window.sessionStorage.setItem(CLAVE_SESSION_STORAGE, clave.trim());
  }
}

export function obtenerClaveEquipo(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(CLAVE_SESSION_STORAGE);
}

export function limpiarClaveEquipo(): void {
  invalidarCacheCliente();
  if (typeof window !== "undefined") {
    window.sessionStorage.removeItem(CLAVE_SESSION_STORAGE);
  }
}

function claveDashboard(params: {
  fecha_desde?: string;
  fecha_hasta?: string;
  categoria_id?: number;
  barrio_id?: number;
  estado_sac?: "todos" | "enviados_sac" | "pendientes_sac";
}): string {
  const query = new URLSearchParams();
  if (params.fecha_desde) query.set("fecha_desde", params.fecha_desde);
  if (params.fecha_hasta) query.set("fecha_hasta", params.fecha_hasta);
  if (params.categoria_id) query.set("categoria_id", String(params.categoria_id));
  if (params.barrio_id) query.set("barrio_id", String(params.barrio_id));
  if (params.estado_sac && params.estado_sac !== "todos") {
    query.set("estado_sac", params.estado_sac);
  }
  const qs = query.toString();
  return `/metricas/dashboard${qs ? `?${qs}` : ""}`;
}

function claveComparacion(params: {
  periodo_a_desde: string;
  periodo_a_hasta: string;
  periodo_b_desde: string;
  periodo_b_hasta: string;
  categoria_id?: number;
  barrio_id?: number;
}): string {
  const query = new URLSearchParams({
    periodo_a_desde: params.periodo_a_desde,
    periodo_a_hasta: params.periodo_a_hasta,
    periodo_b_desde: params.periodo_b_desde,
    periodo_b_hasta: params.periodo_b_hasta,
  });
  if (params.categoria_id) query.set("categoria_id", String(params.categoria_id));
  if (params.barrio_id) query.set("barrio_id", String(params.barrio_id));
  return `/metricas/comparar-rangos?${query.toString()}`;
}

function claveMapa(params?: {
  estado?: string;
  categoria_id?: number;
}): string {
  const query = new URLSearchParams();
  if (params?.estado) query.set("estado", params.estado);
  if (params?.categoria_id) query.set("categoria_id", String(params.categoria_id));
  const qs = query.toString();
  return `/metricas/mapa${qs ? `?${qs}` : ""}`;
}

function claveReclamos(params?: {
  estado?: string;
  categoria_id?: number;
  barrio_id?: number;
  pendientes_envio_sac?: boolean;
  enviados_a_sac?: boolean;
  solo_urgentes?: boolean;
  busqueda?: string;
  limite?: number;
}): string {
  const query = new URLSearchParams();
  if (params?.estado) query.set("estado", params.estado);
  if (params?.categoria_id) query.set("categoria_id", String(params.categoria_id));
  if (params?.barrio_id) query.set("barrio_id", String(params.barrio_id));
  if (params?.pendientes_envio_sac) query.set("pendientes_envio_sac", "true");
  if (params?.enviados_a_sac) query.set("enviados_a_sac", "true");
  if (params?.solo_urgentes) query.set("solo_urgentes", "true");
  if (params?.busqueda) query.set("busqueda", params.busqueda);
  if (params?.limite) query.set("limite", String(params.limite));
  const qs = query.toString();
  return `/reclamos${qs ? `?${qs}` : ""}`;
}

async function solicitarAPI<T>(
  ruta: string,
  opciones: RequestInit = {},
  requiereAuth = true
): Promise<T> {
  const metodo = (opciones.method || "GET").toUpperCase();
  const esGetDedup = metodo === "GET" && !opciones.signal;
  const claveVuelo = `${requiereAuth ? "auth" : "pub"}:${ruta}`;
  if (esGetDedup && PROMESAS_EN_VUELO.has(claveVuelo)) {
    return PROMESAS_EN_VUELO.get(claveVuelo) as Promise<T>;
  }

  const ejecutar = async (): Promise<T> => {
    const headers = new Headers(opciones.headers || {});
    if (requiereAuth) {
      const clave = obtenerClaveEquipo();
      if (!clave) {
        if (typeof window !== "undefined" && !window.location.pathname.startsWith("/acceso")) {
          window.location.href = "/acceso";
        }
        throw new ErrorClienteAPI("Sesion no iniciada.", 401, "no_autorizado");
      }
      headers.set("X-Clave-Equipo", clave);
    }

    let respuesta: Response;
    try {
      respuesta = await fetch(`${URL_BASE_API}${ruta}`, {
        ...opciones,
        headers,
        cache: "no-store",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      const esRed =
        err instanceof TypeError ||
        /failed to fetch|load failed|networkerror|network/i.test(msg);
      throw new ErrorClienteAPI(
        esRed
          ? "No se pudo conectar con el servidor. Verificá tu conexión o intentá nuevamente en unos segundos."
          : msg || "Error de comunicación con el servidor.",
        0,
        "error_red"
      );
    }

    if (!respuesta.ok) {
      let detalle =
        respuesta.status >= 500
          ? "Ocurrió un error interno del servidor. Intentá nuevamente."
          : `Error HTTP ${respuesta.status}`;
      let codigo = "error_api";
      try {
        const cuerpo = await respuesta.json();
        detalle = cuerpo.detalle || cuerpo.detail || detalle;
        codigo = cuerpo.codigo || codigo;
      } catch {
        // mantener mensaje amigable
      }
      if (
        respuesta.status === 401 &&
        typeof window !== "undefined" &&
        !window.location.pathname.startsWith("/acceso")
      ) {
        limpiarClaveEquipo();
        window.location.href = "/acceso";
      }
      throw new ErrorClienteAPI(detalle, respuesta.status, codigo);
    }

    return (await respuesta.json()) as T;
  };

  if (!esGetDedup) {
    return ejecutar();
  }

  const promesa = ejecutar().finally(() => {
    PROMESAS_EN_VUELO.delete(claveVuelo);
  });
  PROMESAS_EN_VUELO.set(claveVuelo, promesa);
  return promesa;
}

export const clienteAPI = {
  async verificarAcceso(claveAcceso: string): Promise<{ autorizado: boolean; mensaje: string }> {
    return solicitarAPI(
      "/acceso/verificar",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clave_acceso: claveAcceso }),
      },
      false
    );
  },

  leerCacheCatalogos(): CatalogosOperativos | null {
    return obtenerCacheCliente<CatalogosOperativos>("/configuracion/catalogos", 300_000);
  },

  async obtenerCatalogos(): Promise<CatalogosOperativos> {
    const clave = "/configuracion/catalogos";
    const enCache = obtenerCacheCliente<CatalogosOperativos>(clave, 300_000);
    if (enCache) return enCache;
    const datos = await solicitarAPI<CatalogosOperativos>(clave);
    guardarCacheCliente(clave, datos);
    return datos;
  },

  async obtenerBaseOperativa(): Promise<BaseOperativa> {
    const clave = "/configuracion/base-operativa";
    const enCache = obtenerCacheCliente<BaseOperativa>(clave, 120_000);
    if (enCache) return enCache;
    const datos = await solicitarAPI<BaseOperativa>(clave);
    guardarCacheCliente(clave, datos);
    return datos;
  },

  async actualizarBaseOperativa(payload: BaseOperativa): Promise<BaseOperativa> {
    const res = await solicitarAPI<BaseOperativa>("/configuracion/base-operativa", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    invalidarCacheCliente("/configuracion/base-operativa");
    invalidarCacheCliente("/metricas/mapa");
    guardarCacheCliente("/configuracion/base-operativa", res);
    return res;
  },

  leerCacheResumenDashboard(params: {
    fecha_desde?: string;
    fecha_hasta?: string;
    categoria_id?: number;
    barrio_id?: number;
    estado_sac?: "todos" | "enviados_sac" | "pendientes_sac";
  }): ResumenDashboardEjecutivo | null {
    return obtenerCacheCliente<ResumenDashboardEjecutivo>(claveDashboard(params), 180_000);
  },

  async obtenerResumenDashboard(params: {
    fecha_desde?: string;
    fecha_hasta?: string;
    categoria_id?: number;
    barrio_id?: number;
    estado_sac?: "todos" | "enviados_sac" | "pendientes_sac";
  }): Promise<ResumenDashboardEjecutivo> {
    const ruta = claveDashboard(params);
    const datos = await solicitarAPI<ResumenDashboardEjecutivo>(ruta);
    guardarCacheCliente(ruta, datos);
    return datos;
  },

  leerCacheComparacionRangos(params: {
    periodo_a_desde: string;
    periodo_a_hasta: string;
    periodo_b_desde: string;
    periodo_b_hasta: string;
    categoria_id?: number;
    barrio_id?: number;
  }): ComparacionRangosRespuesta | null {
    return obtenerCacheCliente<ComparacionRangosRespuesta>(claveComparacion(params), 180_000);
  },

  async compararRangosMeses(params: {
    periodo_a_desde: string;
    periodo_a_hasta: string;
    periodo_b_desde: string;
    periodo_b_hasta: string;
    categoria_id?: number;
    barrio_id?: number;
  }): Promise<ComparacionRangosRespuesta> {
    const ruta = claveComparacion(params);
    const datos = await solicitarAPI<ComparacionRangosRespuesta>(ruta);
    guardarCacheCliente(ruta, datos);
    return datos;
  },

  leerCachePuntosMapa(params?: {
    estado?: string;
    categoria_id?: number;
  }): DatosMapaRespuesta | null {
    return obtenerCacheCliente<DatosMapaRespuesta>(claveMapa(params), 180_000);
  },

  async obtenerPuntosMapa(params?: {
    estado?: string;
    categoria_id?: number;
  }): Promise<DatosMapaRespuesta> {
    const ruta = claveMapa(params);
    const datos = await solicitarAPI<DatosMapaRespuesta>(ruta);
    guardarCacheCliente(ruta, datos);
    return datos;
  },

  leerCacheReclamos(params?: {
    estado?: string;
    categoria_id?: number;
    barrio_id?: number;
    pendientes_envio_sac?: boolean;
    enviados_a_sac?: boolean;
    solo_urgentes?: boolean;
    busqueda?: string;
    limite?: number;
  }): ListaReclamosRespuesta | null {
    return obtenerCacheCliente<ListaReclamosRespuesta>(claveReclamos(params), 180_000);
  },

  async listarReclamos(params?: {
    estado?: string;
    categoria_id?: number;
    barrio_id?: number;
    pendientes_envio_sac?: boolean;
    enviados_a_sac?: boolean;
    solo_urgentes?: boolean;
    busqueda?: string;
    limite?: number;
  }): Promise<ListaReclamosRespuesta> {
    const ruta = claveReclamos(params);
    const datos = await solicitarAPI<ListaReclamosRespuesta>(ruta);
    guardarCacheCliente(ruta, datos);
    return datos;
  },

  async crearReclamoManual(payload: {
    numero_contacto_sac: string;
    categoria_nombre: string;
    descripcion_ciudadano: string;
    barrio_nombre: string;
    calle: string;
    altura: string;
    datos_adicionales_ubicacion: string;
    requiere_respuesta_inmediata: boolean;
  }): Promise<ReclamoItem> {
    const res = await solicitarAPI<ReclamoItem>("/reclamos", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    invalidarCacheCliente("/reclamos");
    invalidarCacheCliente("/metricas/");
    return res;
  },

  async importarArchivoSAC(archivo: File): Promise<ResultadoImportacionSAC> {
    const formData = new FormData();
    formData.append("archivo", archivo);
    const res = await solicitarAPI<ResultadoImportacionSAC>("/reclamos/importar-sac", {
      method: "POST",
      body: formData,
    });
    invalidarCacheCliente("/reclamos");
    invalidarCacheCliente("/metricas/");
    invalidarCacheCliente("/configuracion/catalogos");
    return res;
  },

  async marcarEnviadoSAC(
    reclamoId: number,
    formaCierreSac?: string
  ): Promise<ReclamoItem> {
    const res = await solicitarAPI<ReclamoItem>(`/reclamos/${reclamoId}/marcar-enviado-sac`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ forma_cierre_sac: formaCierreSac || null }),
    });
    invalidarCacheCliente("/reclamos");
    invalidarCacheCliente("/metricas/");
    return res;
  },

  async cambiarEstadoReclamo(
    reclamoId: number,
    estadoDestino: string,
    observacion = ""
  ): Promise<ReclamoItem> {
    const res = await solicitarAPI<ReclamoItem>(`/reclamos/${reclamoId}/estado`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ estado_destino: estadoDestino, observacion }),
    });
    invalidarCacheCliente("/reclamos");
    invalidarCacheCliente("/metricas/");
    return res;
  },

  async planificarRuta(maximoParadas = 8): Promise<PlanRutaRespuesta> {
    return solicitarAPI("/rutas/planificar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ maximo_paradas: maximoParadas }),
    });
  },

  leerCacheHistorialSimulador(): HistorialSimuladorRespuesta | null {
    return obtenerCacheCliente<HistorialSimuladorRespuesta>(
      "/whatsapp/simulador/historial",
      180_000
    );
  },

  async obtenerHistorialSimulador(): Promise<HistorialSimuladorRespuesta> {
    const ruta = "/whatsapp/simulador/historial";
    const datos = await solicitarAPI<HistorialSimuladorRespuesta>(ruta);
    guardarCacheCliente(ruta, datos);
    return datos;
  },

  async enviarMensajeSimulador(payload: {
    contenido_texto: string;
    latitud?: number | null;
    longitud?: number | null;
    archivo?: File | null;
    audio?: Blob | File | null;
    audioNombre?: string;
  }): Promise<{
    id_traza: string;
    respuesta_texto: string;
    agente_responsable: string;
    estado_cierre_activo: string;
    trazas_turno: TrazaAgente[];
    texto_transcrito?: string | null;
  }> {
    const formData = new FormData();
    formData.append("identificador_telefono", "jefe-movil-demo");
    formData.append("contenido_texto", payload.contenido_texto);
    if (payload.latitud !== undefined && payload.latitud !== null) {
      formData.append("latitud", String(payload.latitud));
    }
    if (payload.longitud !== undefined && payload.longitud !== null) {
      formData.append("longitud", String(payload.longitud));
    }
    if (payload.archivo) {
      formData.append("archivo", payload.archivo);
    }
    if (payload.audio) {
      formData.append("audio", payload.audio, payload.audioNombre || "nota_voz.webm");
    }
    const res = await solicitarAPI<{
      id_traza: string;
      respuesta_texto: string;
      agente_responsable: string;
      estado_cierre_activo: string;
      trazas_turno: TrazaAgente[];
      texto_transcrito?: string | null;
    }>("/whatsapp/simulador/mensaje", {
      method: "POST",
      body: formData,
    });
    invalidarCacheCliente("/whatsapp/simulador/historial");
    invalidarCacheCliente("/reclamos");
    invalidarCacheCliente("/metricas/");
    return res;
  },

  async reiniciarSimulador(): Promise<void> {
    await solicitarAPI("/whatsapp/simulador/reiniciar", { method: "POST" });
    invalidarCacheCliente("/whatsapp/simulador/historial");
  },

  precargarVistasPrincipales(): void {
    if (typeof window === "undefined" || precargaIniciada || !obtenerClaveEquipo()) {
      return;
    }
    precargaIniciada = true;
    void Promise.allSettled([
      this.obtenerCatalogos(),
      this.listarReclamos({ limite: 150 }),
      this.listarReclamos({ pendientes_envio_sac: true, limite: 100 }),
    ]);
  },

  async descargarEvidenciaBlobUrl(ruta: string): Promise<string> {
    const clave = obtenerClaveEquipo();
    const resp = await fetch(
      `${URL_BASE_API}/reclamos/evidencias/archivo?ruta=${encodeURIComponent(ruta)}`,
      {
        headers: clave ? { "X-Clave-Equipo": clave } : {},
      }
    );
    if (!resp.ok) {
      throw new Error("No se pudo cargar la evidencia.");
    }
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  },
};
