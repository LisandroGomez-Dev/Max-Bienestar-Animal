"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Image as IconoImagen,
  Inbox,
  Search,
  Send,
} from "lucide-react";
import { TarjetaServicioSuspendido } from "@/componentes/encabezado/TarjetaServicioSuspendido";
import { clienteAPI, ErrorClienteAPI } from "@/lib/cliente_api";
import type { ReclamoItem } from "@/lib/tipos_dominio";

function BadgeEstadoRecepcion({
  codigo,
  nombre,
}: {
  codigo: string;
  nombre: string;
}) {
  const estilos: Record<string, string> = {
    pendiente: "bg-slate-100 text-slate-800 ring-slate-300",
    en_proceso: "bg-amber-50 text-[#B45309] ring-amber-300",
    en_revision: "bg-indigo-50 text-indigo-800 ring-indigo-300",
    solucionado: "bg-emerald-50 text-[#047857] ring-emerald-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ${
        estilos[codigo] || estilos.pendiente
      }`}
    >
      {nombre}
    </span>
  );
}

function formatearFechaHora(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("es-AR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export default function PaginaRecepcionSAC() {
  const [pestana, setPestana] = useState<"listos_sac" | "enviados_sac">("listos_sac");
  const [reclamos, setReclamos] = useState<ReclamoItem[]>([]);
  const [listosCount, setListosCount] = useState(0);
  const [enviadosCount, setEnviadosCount] = useState(0);
  const [busqueda, setBusqueda] = useState("");
  const [busquedaDebounced, setBusquedaDebounced] = useState("");
  const [cargando, setCargando] = useState(true);
  const [suspendido, setSuspendido] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiadoId, setCopiadoId] = useState<number | null>(null);
  const [procesandoSacId, setProcesandoSacId] = useState<number | null>(null);
  const [previewsEvidencia, setPreviewsEvidencia] = useState<Record<number, string>>({});

  useEffect(() => {
    const id = setTimeout(() => setBusquedaDebounced(busqueda), 300);
    return () => clearTimeout(id);
  }, [busqueda]);

  const refrescarContadores = useCallback(async () => {
    try {
      const [pend, env] = await Promise.all([
        clienteAPI.listarReclamos({ pendientes_envio_sac: true, limite: 1 }),
        clienteAPI.listarReclamos({ enviados_a_sac: true, limite: 1 }),
      ]);
      setListosCount(pend.total);
      setEnviadosCount(env.total);
    } catch {
      // manejado en cargarLista si corresponde
    }
  }, []);

  const cargarLista = useCallback(async () => {
    const params =
      pestana === "listos_sac"
        ? {
            pendientes_envio_sac: true,
            busqueda: busquedaDebounced || undefined,
            limite: 150,
          }
        : {
            enviados_a_sac: true,
            busqueda: busquedaDebounced || undefined,
            limite: 150,
          };

    const cache = clienteAPI.leerCacheReclamos(params);
    if (cache) {
      setReclamos(cache.items);
      if (!busquedaDebounced) {
        if (pestana === "listos_sac") setListosCount(cache.total);
        else setEnviadosCount(cache.total);
      }
      setCargando(false);
    } else {
      setCargando(true);
    }
    setError(null);

    try {
      const res = await clienteAPI.listarReclamos(params);
      setReclamos(res.items);
      if (!busquedaDebounced) {
        if (pestana === "listos_sac") setListosCount(res.total);
        else setEnviadosCount(res.total);
      }
      setSuspendido(null);
    } catch (err) {
      if (err instanceof ErrorClienteAPI && err.estadoHttp === 402) {
        setSuspendido(err.message);
      } else if (!cache) {
        setError(err instanceof Error ? err.message : "Error cargando Recepción SAC.");
      }
    } finally {
      setCargando(false);
    }
  }, [pestana, busquedaDebounced]);

  useEffect(() => {
    cargarLista();
    refrescarContadores();
  }, [cargarLista, refrescarContadores]);

  async function copiarInformeSAC(r: ReclamoItem) {
    const base =
      r.ultima_visita?.resumen_plan_entrega ||
      `Reclamo ${r.numero_contacto_sac} - ${r.ultima_visita?.descripcion_resolucion || ""}`;
    const fechaSol = r.ultima_visita?.confirmado_por_jefe_en
      ? formatearFechaHora(r.ultima_visita.confirmado_por_jefe_en)
      : null;
    const etiquetaFecha =
      r.estado_codigo === "en_revision" ? "Fecha de pase a revisión" : "Fecha de solución";
    const texto =
      fechaSol && !base.toLowerCase().includes("fecha de soluc")
        ? `${etiquetaFecha}: ${fechaSol}\n${base}`
        : base;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(texto);
      } else {
        throw new Error("clipboard_no_disponible");
      }
    } catch {
      try {
        const area = document.createElement("textarea");
        area.value = texto;
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.focus();
        area.select();
        const ok = document.execCommand("copy");
        document.body.removeChild(area);
        if (!ok) throw new Error("execCommand_copy_failed");
      } catch {
        setError("No se pudo copiar el informe al portapapeles.");
        return;
      }
    }
    setCopiadoId(r.id);
    setTimeout(() => setCopiadoId(null), 2000);
  }

  async function verEvidencia(evidenciaId: number, ruta: string) {
    try {
      const blobUrl = await clienteAPI.descargarEvidenciaBlobUrl(ruta);
      setPreviewsEvidencia((prev) => ({ ...prev, [evidenciaId]: blobUrl }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo abrir la foto.");
    }
  }

  async function marcarPasadoSAC(r: ReclamoItem) {
    if (procesandoSacId === r.id) return;
    setProcesandoSacId(r.id);
    setError(null);
    const formaCierre =
      r.estado_codigo === "en_revision"
        ? "Aviso En revisión informado al SAC"
        : "Constatado en campo";
    try {
      await clienteAPI.marcarEnviadoSAC(r.id, formaCierre);
      await Promise.all([cargarLista(), refrescarContadores()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al marcar como enviado.");
    } finally {
      setProcesandoSacId(null);
    }
  }

  return (
    <div className="space-y-6">
      {suspendido ? (
        <TarjetaServicioSuspendido detalle={suspendido} />
      ) : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#EFF4FB] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.12em] text-[#163A70] ring-1 ring-[#BFDBFE]">
                <Inbox className="h-3.5 w-3.5" strokeWidth={1.75} />
                Recepción Municipal · SAC
              </span>
              <h2 className="mt-2 text-xl font-bold tracking-tight text-slate-900">
                Bandeja de Salida e Historial de Envíos al SAC
              </h2>
              <p className="mt-0.5 text-xs text-slate-600">
                Copia los informes formales de cierres y avisos En revisión para cargar en el SAC, y consulta todo el historial ya enviado.
              </p>
            </div>
          </div>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-[#BE123C]">
              {error}
            </div>
          )}

          <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:gap-3">
            <div className="grid w-full grid-cols-2 gap-1 rounded-full bg-white p-1 ring-1 ring-slate-300/80 shadow-xs sm:inline-flex sm:w-auto">
              <button
                type="button"
                onClick={() => setPestana("listos_sac")}
                className={`inline-flex items-center justify-center gap-1.5 rounded-full px-2.5 py-1.5 text-[11px] font-semibold transition-[transform,background-color,color] duration-150 ease-out active:scale-95 sm:px-4 sm:text-xs ${
                  pestana === "listos_sac"
                    ? "bg-[#047857] text-white"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <Clock className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
                <span className="hidden sm:inline">Listos para cargar al SAC</span>
                <span className="sm:hidden">Listos SAC</span>
                <span
                  className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] numeros-tabulares sm:px-2 ${
                    pestana === "listos_sac"
                      ? "bg-white/20 text-white"
                      : "bg-slate-100 text-slate-800"
                  }`}
                >
                  {listosCount}
                </span>
              </button>

              <button
                type="button"
                onClick={() => setPestana("enviados_sac")}
                className={`inline-flex items-center justify-center gap-1.5 rounded-full px-2.5 py-1.5 text-[11px] font-semibold transition-[transform,background-color,color] duration-150 ease-out active:scale-95 sm:px-4 sm:text-xs ${
                  pestana === "enviados_sac"
                    ? "bg-[#0F2342] text-white"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
                <span className="truncate">Enviados al SAC</span>
                <span
                  className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] numeros-tabulares sm:px-2 ${
                    pestana === "enviados_sac"
                      ? "bg-white/20 text-white"
                      : "bg-slate-100 text-slate-800"
                  }`}
                >
                  {enviadosCount}
                </span>
              </button>
            </div>

            <div className="relative w-full sm:w-auto">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                strokeWidth={1.75}
              />
              <input
                type="text"
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
                placeholder="Buscar N° SAC, calle o detalle..."
                className="w-full rounded-full border border-slate-300 bg-white py-2 pl-8 pr-3 text-base text-slate-900 placeholder:text-slate-500 focus:border-[#163A70] focus:outline-none sm:w-64 sm:py-1.5 sm:text-xs"
              />
            </div>
          </div>

          {cargando && reclamos.length === 0 ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[1, 2, 3, 4].map((k) => (
                <div
                  key={k}
                  className="h-44 rounded-2xl bg-white ring-1 ring-slate-300/80 animate-pulse"
                />
              ))}
            </div>
          ) : reclamos.length === 0 ? (
            <div className="rounded-2xl bg-white p-10 text-center text-xs font-medium text-slate-600 ring-1 ring-slate-300/80 shadow-xs">
              {pestana === "listos_sac"
                ? "No hay casos pendientes de enviar al SAC en este momento."
                : "Todavía no hay casos registrados como enviados al SAC."}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {reclamos.map((r) => (
                <div
                  key={r.id}
                  className="flex flex-col justify-between space-y-3 rounded-2xl bg-white p-5 ring-1 ring-slate-300/80 shadow-xs"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm font-bold text-[#163A70]">
                            N° {r.numero_contacto_sac}
                          </span>
                          {r.ultima_visita?.confirmado_por_jefe_en && (
                            <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-slate-100 px-2.5 py-0.5 text-[10px] font-semibold text-slate-700 ring-1 ring-slate-200">
                              <Clock className="h-3 w-3 text-slate-500" strokeWidth={1.75} />
                              {r.estado_codigo === "en_revision"
                                ? `En revisión desde ${formatearFechaHora(r.ultima_visita.confirmado_por_jefe_en)}`
                                : `Solucionado: ${formatearFechaHora(r.ultima_visita.confirmado_por_jefe_en)}`}
                            </span>
                          )}
                          {pestana === "enviados_sac" && (
                            <span className="inline-flex whitespace-nowrap rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-[#047857] ring-1 ring-emerald-200">
                              Enviado {formatearFechaHora(r.enviado_a_sac_en)}
                            </span>
                          )}
                        </div>
                        <h3 className="mt-0.5 text-sm font-semibold text-slate-900">
                          {r.categoria_nombre} · {r.barrio_nombre || "Sin barrio"}
                        </h3>
                        <p className="text-xs text-slate-600">
                          {r.calle} {r.altura}
                        </p>
                      </div>
                      <BadgeEstadoRecepcion
                        codigo={r.estado_codigo}
                        nombre={r.estado_nombre}
                      />
                    </div>

                    {pestana === "enviados_sac" && r.forma_cierre_sac && (
                      <div className="rounded-lg bg-[#EFF4FB] px-3 py-1.5 text-[11px] font-medium text-[#163A70]">
                        Forma de carga SAC: <strong>{r.forma_cierre_sac}</strong>
                      </div>
                    )}

                    <div className="rounded-xl bg-[#F8FAFC] p-3 text-xs whitespace-pre-line text-slate-800 ring-1 ring-slate-200">
                      {r.ultima_visita?.resumen_plan_entrega ||
                        r.ultima_visita?.descripcion_resolucion ||
                        "Sin resumen cargado."}
                    </div>

                    {r.ultima_visita && r.ultima_visita.evidencias.length > 0 && (
                      <div className="space-y-2">
                        <p className="text-[11px] font-semibold text-slate-700">
                          Evidencias adjuntas ({r.ultima_visita.evidencias.length})
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {r.ultima_visita.evidencias.map((ev) => (
                            <div key={ev.id} className="space-y-1">
                              {previewsEvidencia[ev.id] ? (
                                <img
                                  src={previewsEvidencia[ev.id]}
                                  alt={ev.nombre_archivo_original}
                                  className="h-20 w-24 rounded-lg object-cover ring-1 ring-slate-300"
                                />
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => verEvidencia(ev.id, ev.ruta_almacenamiento)}
                                  className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1.5 text-[11px] font-medium text-slate-800 hover:bg-slate-200"
                                >
                                  <IconoImagen className="h-3.5 w-3.5" strokeWidth={1.75} />
                                  <span>Ver {ev.nombre_archivo_original}</span>
                                </button>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-3">
                    <button
                      type="button"
                      onClick={() => copiarInformeSAC(r)}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-slate-100 px-3.5 py-2 text-xs font-semibold text-slate-800 transition-[transform,background-color] duration-150 ease-out hover:bg-slate-200 active:scale-[0.97] sm:flex-none sm:py-1.5"
                    >
                      {copiadoId === r.id ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-[#047857]" />
                          <span>Copiado</span>
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" strokeWidth={1.75} />
                          <span>Copiar informe para SAC</span>
                        </>
                      )}
                    </button>

                    {pestana === "listos_sac" && (
                      <button
                        type="button"
                        disabled={procesandoSacId === r.id}
                        onClick={() => marcarPasadoSAC(r)}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-[#047857] px-4 py-2 text-xs font-semibold text-white transition-[transform,background-color] duration-150 ease-out hover:bg-[#065F46] active:scale-[0.97] disabled:opacity-50 sm:flex-none sm:py-1.5"
                      >
                        <Send className="h-3.5 w-3.5" strokeWidth={1.75} />
                        <span>
                          {procesandoSacId === r.id ? "Guardando..." : "Marcar pasado al SAC"}
                        </span>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
