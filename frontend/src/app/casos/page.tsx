"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  FileSpreadsheet,
  Inbox,
  Plus,
  RotateCcw,
  Search,
  X,
} from "lucide-react";
import { TarjetaServicioSuspendido } from "@/componentes/encabezado/TarjetaServicioSuspendido";
import { clienteAPI, ErrorClienteAPI } from "@/lib/cliente_api";
import type {
  CatalogosOperativos,
  ReclamoItem,
  ResultadoImportacionSAC,
} from "@/lib/tipos_dominio";

function BadgeEstado({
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

export default function PaginaCasos() {
  const [reclamos, setReclamos] = useState<ReclamoItem[]>([]);
  const [listosSacCount, setListosSacCount] = useState(0);
  const [catalogos, setCatalogos] = useState<CatalogosOperativos | null>(null);
  const [busqueda, setBusqueda] = useState("");
  const [busquedaDebounced, setBusquedaDebounced] = useState("");
  const [filtroEstado, setFiltroEstado] = useState("");
  const [cargando, setCargando] = useState(true);
  const [suspendido, setSuspendido] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reactivandoId, setReactivandoId] = useState<number | null>(null);

  const [modalNuevoAbierto, setModalNuevoAbierto] = useState(false);
  const [resultadoImportacion, setResultadoImportacion] =
    useState<ResultadoImportacionSAC | null>(null);

  const [nroSac, setNroSac] = useState("");
  const [catNombre, setCatNombre] = useState("Maltrato animal");
  const [barrioNombre, setBarrioNombre] = useState("CENTRO");
  const [calle, setCalle] = useState("");
  const [altura, setAltura] = useState("S/N");
  const [datosUbic, setDatosUbic] = useState("");
  const [descripcion, setDescripcion] = useState("");
  const [esUrgente, setEsUrgente] = useState(false);

  useEffect(() => {
    const id = setTimeout(() => setBusquedaDebounced(busqueda), 300);
    return () => clearTimeout(id);
  }, [busqueda]);

  const refrescarBandejaSac = useCallback(async () => {
    const paramsSac = { pendientes_envio_sac: true, limite: 1 };
    const cacheSac = clienteAPI.leerCacheReclamos(paramsSac);
    if (cacheSac) {
      setListosSacCount(cacheSac.total);
    }
    try {
      const bandeja = await clienteAPI.listarReclamos(paramsSac);
      setListosSacCount(bandeja.total);
    } catch {
      // manejado en cargarCasos
    }
  }, []);

  useEffect(() => {
    const catsCache = clienteAPI.leerCacheCatalogos();
    if (catsCache) setCatalogos(catsCache);
    clienteAPI
      .obtenerCatalogos()
      .then(setCatalogos)
      .catch(() => {
        // manejado en cargarCasos
      });
    refrescarBandejaSac();
  }, [refrescarBandejaSac]);

  const cargarCasos = useCallback(async () => {
    const params = {
      estado: filtroEstado || undefined,
      busqueda: busquedaDebounced || undefined,
      limite: 150,
    };
    const cacheLista = clienteAPI.leerCacheReclamos(params);
    if (cacheLista) {
      setReclamos(cacheLista.items);
      setCargando(false);
    } else {
      setCargando(true);
    }
    setError(null);
    try {
      const lista = await clienteAPI.listarReclamos(params);
      setReclamos(lista.items);
      setSuspendido(null);
    } catch (err) {
      if (err instanceof ErrorClienteAPI && err.estadoHttp === 402) {
        setSuspendido(err.message);
      } else if (!cacheLista) {
        setError(err instanceof Error ? err.message : "Error cargando casos.");
      }
    } finally {
      setCargando(false);
    }
  }, [filtroEstado, busquedaDebounced]);

  useEffect(() => {
    cargarCasos();
  }, [cargarCasos]);

  async function manejarCrearManual(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await clienteAPI.crearReclamoManual({
        numero_contacto_sac: nroSac,
        categoria_nombre: catNombre,
        descripcion_ciudadano: descripcion,
        barrio_nombre: barrioNombre,
        calle,
        altura,
        datos_adicionales_ubicacion: datosUbic,
        requiere_respuesta_inmediata: esUrgente,
      });
      setModalNuevoAbierto(false);
      setNroSac("");
      setCalle("");
      setAltura("S/N");
      setDatosUbic("");
      setDescripcion("");
      setEsUrgente(false);
      await Promise.all([cargarCasos(), refrescarBandejaSac()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear el reclamo.");
    }
  }

  async function manejarImportarExcel(e: React.ChangeEvent<HTMLInputElement>) {
    const archivo = e.target.files?.[0];
    if (!archivo) return;
    setError(null);
    try {
      const res = await clienteAPI.importarArchivoSAC(archivo);
      setResultadoImportacion(res);
      await Promise.all([cargarCasos(), refrescarBandejaSac()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al importar Excel SAC.");
    } finally {
      e.target.value = "";
    }
  }

  async function manejarReactivarCaso(reclamoId: number) {
    if (reactivandoId === reclamoId) return;
    setReactivandoId(reclamoId);
    setError(null);
    try {
      await clienteAPI.cambiarEstadoReclamo(
        reclamoId,
        "pendiente",
        "Reactivado desde Casos para nueva visita en campo"
      );
      await Promise.all([cargarCasos(), refrescarBandejaSac()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo reactivar el caso.");
    } finally {
      setReactivandoId(null);
    }
  }

  return (
    <>
      <div className="space-y-6">
        {suspendido ? (
          <TarjetaServicioSuspendido detalle={suspendido} />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <span className="inline-flex items-center rounded-full bg-[#EFF4FB] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.12em] text-[#163A70] ring-1 ring-[#BFDBFE]">
                  Padron General de Casos
                </span>
                <h2 className="mt-2 text-xl font-bold tracking-tight text-slate-900">
                  Gestión de Reclamos
                </h2>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Link
                  href="/recepcion"
                  className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-[#047857] ring-1 ring-emerald-200 transition-[transform,background-color] duration-150 ease-out hover:bg-emerald-100 active:scale-[0.97]"
                >
                  <Inbox className="h-3.5 w-3.5" strokeWidth={1.75} />
                  <span>Recepción SAC</span>
                  {listosSacCount > 0 && (
                    <span className="rounded-full bg-[#047857] px-1.5 py-0.5 font-mono text-[10px] text-white numeros-tabulares">
                      {listosSacCount}
                    </span>
                  )}
                </Link>

                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-semibold text-slate-800 ring-1 ring-slate-300/80 shadow-xs transition-[transform,background-color] duration-150 ease-out hover:bg-slate-50 active:scale-[0.97]">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-[#047857]" strokeWidth={1.75} />
                  <span>Importar Excel / CSV SAC</span>
                  <input
                    type="file"
                    accept=".xlsx,.xlsm,.csv"
                    onChange={manejarImportarExcel}
                    className="hidden"
                  />
                </label>

                <button
                  type="button"
                  onClick={() => setModalNuevoAbierto(true)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#0F2342] px-4 py-2 text-xs font-semibold text-white transition-[transform,background-color] duration-150 ease-out hover:bg-[#163A70] active:scale-[0.97]"
                >
                  <Plus className="h-3.5 w-3.5" strokeWidth={1.75} />
                  <span>Nuevo Reclamo</span>
                </button>
              </div>
            </div>

            {resultadoImportacion && (
              <div className="flex items-center justify-between rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-slate-900">
                <div>
                  <strong>Importación {resultadoImportacion.nombre_archivo}:</strong>{" "}
                  {resultadoImportacion.cantidad_insertados} nuevos ·{" "}
                  {resultadoImportacion.cantidad_actualizados} actualizados (sin pisar estados
                  activos) · {resultadoImportacion.cantidad_errores} errores.
                </div>
                <button
                  type="button"
                  onClick={() => setResultadoImportacion(null)}
                  className="text-slate-600 hover:text-slate-900"
                >
                  <X className="h-4 w-4" strokeWidth={1.75} />
                </button>
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-[#BE123C]">
                {error}
              </div>
            )}

            <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:gap-3">
              <div className="relative w-full sm:w-auto">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                  strokeWidth={1.75}
                />
                <input
                  type="text"
                  value={busqueda}
                  onChange={(e) => setBusqueda(e.target.value)}
                  placeholder="Buscar N° SAC, calle o texto..."
                  className="w-full rounded-full border border-slate-300 bg-white py-2 pl-8 pr-3 text-base text-slate-900 placeholder:text-slate-500 focus:border-[#163A70] focus:outline-none sm:w-72 sm:py-1.5 sm:text-xs"
                />
              </div>

              <select
                value={filtroEstado}
                onChange={(e) => setFiltroEstado(e.target.value)}
                className="w-full rounded-full border border-slate-300 bg-white px-3.5 py-2 text-base font-medium text-slate-800 sm:w-auto sm:py-1.5 sm:text-xs"
              >
                <option value="">Todos los estados</option>
                {catalogos?.estados.map((est) => (
                  <option key={est.codigo} value={est.codigo}>
                    {est.nombre_visible}
                  </option>
                ))}
              </select>
            </div>

            <div className="overflow-hidden rounded-2xl bg-white ring-1 ring-slate-300/80 shadow-xs">
              {/* Vista móvil en tarjetas (sin scroll horizontal) */}
              <div className="divide-y divide-slate-200/80 md:hidden">
                {cargando ? (
                  <p className="px-4 py-8 text-center text-xs font-medium text-slate-600">
                    Cargando reclamos...
                  </p>
                ) : reclamos.length === 0 ? (
                  <p className="px-4 py-8 text-center text-xs font-medium text-slate-600">
                    No se encontraron reclamos con los filtros actuales.
                  </p>
                ) : (
                  reclamos.map((r) => (
                    <div key={r.id} className="space-y-2 p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-xs font-bold text-[#163A70]">
                            {r.numero_contacto_sac}
                          </span>
                          {r.requiere_respuesta_inmediata && (
                            <span className="inline-flex items-center whitespace-nowrap rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-[#BE123C] ring-1 ring-rose-200">
                              Rta. Inmediata
                            </span>
                          )}
                        </div>
                        <BadgeEstado
                          codigo={r.estado_codigo}
                          nombre={r.estado_nombre}
                        />
                      </div>

                      <div>
                        <p className="text-xs font-bold text-slate-900">
                          {r.categoria_nombre}
                        </p>
                        <p className="mt-0.5 text-xs text-slate-700">
                          <span className="font-semibold text-slate-900">
                            {r.barrio_nombre || "Sin barrio"}
                          </span>{" "}
                          · {r.calle} {r.altura}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px]">
                        <div className="flex items-center gap-3">
                          {r.telefono_extraido ? (
                            <a
                              href={`tel:${r.telefono_extraido}`}
                              className="font-mono font-semibold text-[#163A70] underline decoration-[#BFDBFE] underline-offset-2"
                            >
                              {r.telefono_extraido}
                            </a>
                          ) : (
                            <span className="font-mono text-slate-400">Sin tel.</span>
                          )}
                          <span className="text-slate-600">
                            SAC:{" "}
                            {r.enviado_a_sac_en ? (
                              <strong className="text-[#047857]">Enviado</strong>
                            ) : (
                              <strong className="text-slate-800">Pendiente</strong>
                            )}
                          </span>
                        </div>

                        {r.estado_codigo === "en_revision" && (
                          <button
                            type="button"
                            disabled={reactivandoId === r.id}
                            onClick={() => manejarReactivarCaso(r.id)}
                            className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-3 py-1 text-[11px] font-semibold text-indigo-800 ring-1 ring-indigo-200 transition-[transform,background-color] duration-150 ease-out hover:bg-indigo-100 active:scale-95 disabled:opacity-50"
                          >
                            <RotateCcw className="h-3 w-3" strokeWidth={1.75} />
                            <span>
                              {reactivandoId === r.id ? "..." : "Reactivar"}
                            </span>
                          </button>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>

              {/* Vista escritorio en tabla */}
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-[#F8FAFC] text-[11px] font-bold uppercase tracking-wider text-slate-700">
                    <tr>
                      <th className="px-4 py-3">N° SAC</th>
                      <th className="px-4 py-3">Categoría</th>
                      <th className="px-4 py-3">Ubicación</th>
                      <th className="px-4 py-3">Teléfono</th>
                      <th className="px-4 py-3">Prioridad</th>
                      <th className="px-4 py-3">Estado</th>
                      <th className="px-4 py-3">SAC</th>
                      <th className="px-4 py-3 text-right">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200/70">
                    {cargando ? (
                      <tr>
                        <td colSpan={8} className="px-4 py-8 text-center font-medium text-slate-600">
                          Cargando reclamos...
                        </td>
                      </tr>
                    ) : reclamos.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="px-4 py-8 text-center font-medium text-slate-600">
                          No se encontraron reclamos con los filtros actuales.
                        </td>
                      </tr>
                    ) : (
                      reclamos.map((r) => (
                        <tr key={r.id} className="hover:bg-slate-50">
                          <td className="whitespace-nowrap px-4 py-3 font-mono font-bold text-[#163A70]">
                            {r.numero_contacto_sac}
                          </td>
                          <td className="px-4 py-3 font-semibold text-slate-900">
                            {r.categoria_nombre}
                          </td>
                          <td className="px-4 py-3 text-slate-700">
                            <span className="font-semibold text-slate-900">
                              {r.barrio_nombre || "Sin barrio"}
                            </span>{" "}
                            · {r.calle} {r.altura}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 font-mono text-slate-700">
                            {r.telefono_extraido || "—"}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3">
                            {r.requiere_respuesta_inmediata ? (
                              <span className="inline-flex items-center whitespace-nowrap rounded-full bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold text-[#BE123C] ring-1 ring-rose-200">
                                Rta. Inmediata
                              </span>
                            ) : (
                              <span className="font-medium text-slate-600">Normal</span>
                            )}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3">
                            <BadgeEstado
                              codigo={r.estado_codigo}
                              nombre={r.estado_nombre}
                            />
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-xs font-medium text-slate-700">
                            {r.enviado_a_sac_en ? (
                              <span className="font-semibold text-[#047857]">Enviado</span>
                            ) : (
                              "Pendiente"
                            )}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {r.estado_codigo === "en_revision" ? (
                              <button
                                type="button"
                                disabled={reactivandoId === r.id}
                                onClick={() => manejarReactivarCaso(r.id)}
                                className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-800 ring-1 ring-indigo-200 hover:bg-indigo-100 disabled:opacity-50"
                              >
                                <RotateCcw className="h-3 w-3" strokeWidth={1.75} />
                                <span>
                                  {reactivandoId === r.id ? "..." : "Reactivar"}
                                </span>
                              </button>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </div>

      {modalNuevoAbierto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="max-h-[90dvh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-4 ring-1 ring-slate-300 shadow-xl sm:p-6">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">
                Nuevo Reclamo (Carga Manual)
              </h3>
              <button
                type="button"
                onClick={() => setModalNuevoAbierto(false)}
                className="text-slate-600 hover:text-slate-900"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={manejarCrearManual} className="space-y-3 text-xs">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    N° Contacto SAC
                  </label>
                  <input
                    required
                    value={nroSac}
                    onChange={(e) => setNroSac(e.target.value)}
                    placeholder="Ej. 625.810"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-base text-slate-900 sm:text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    Categoría
                  </label>
                  <select
                    value={catNombre}
                    onChange={(e) => setCatNombre(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base text-slate-900 sm:text-xs"
                  >
                    {catalogos?.categorias.map((c) => (
                      <option key={c.id} value={c.nombre}>
                        {c.nombre}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">Barrio</label>
                  <input
                    value={barrioNombre}
                    onChange={(e) => setBarrioNombre(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base text-slate-900 sm:text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">Calle</label>
                  <input
                    required
                    value={calle}
                    onChange={(e) => setCalle(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base text-slate-900 sm:text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">Altura</label>
                  <input
                    value={altura}
                    onChange={(e) => setAltura(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base text-slate-900 sm:text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Datos adicionales (GPS, teléfono, manzana/casa)
                </label>
                <input
                  value={datosUbic}
                  onChange={(e) => setDatosUbic(e.target.value)}
                  placeholder="Ej. -27.4850, -58.8516 tel: 3794115076"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base text-slate-900 sm:text-xs"
                />
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Relato / Descripción del reclamo
                </label>
                <textarea
                  rows={3}
                  value={descripcion}
                  onChange={(e) => setDescripcion(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-base text-slate-900 sm:text-xs"
                />
              </div>

              <label className="flex items-center gap-2 text-xs font-medium text-slate-800">
                <input
                  type="checkbox"
                  checked={esUrgente}
                  onChange={(e) => setEsUrgente(e.target.checked)}
                />
                <span>Marcar como Respuesta Inmediata (urgencia)</span>
              </label>

              <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-end">
                <button
                  type="button"
                  onClick={() => setModalNuevoAbierto(false)}
                  className="rounded-xl px-4 py-2 font-medium text-slate-700 transition-[transform,background-color] duration-150 ease-out hover:bg-slate-100 active:scale-[0.97]"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-[#0F2342] px-4 py-2 font-semibold text-white transition-[transform,background-color] duration-150 ease-out hover:bg-[#163A70] active:scale-[0.97]"
                >
                  Guardar Reclamo
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
