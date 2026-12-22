"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileCheck2,
  Filter,
  Inbox,
  Send,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { TarjetaServicioSuspendido } from "@/componentes/encabezado/TarjetaServicioSuspendido";
import { clienteAPI, ErrorClienteAPI } from "@/lib/cliente_api";
import type {
  CatalogosOperativos,
  ResumenDashboardEjecutivo,
} from "@/lib/tipos_dominio";

type RangoTemporal = "30d" | "90d" | "180d";
type EstadoSACFiltro = "todos" | "enviados_sac" | "pendientes_sac";

function calcularRangoFechas(rango: RangoTemporal): {
  fecha_desde: string;
  fecha_hasta: string;
} {
  const ahora = new Date();
  ahora.setSeconds(0, 0);
  const dias = rango === "30d" ? 30 : rango === "90d" ? 90 : 180;
  const desde = new Date(ahora.getTime() - dias * 24 * 60 * 60 * 1000);
  return {
    fecha_desde: desde.toISOString(),
    fecha_hasta: ahora.toISOString(),
  };
}

function DeltaEtiqueta({
  valor,
  sufijo = "%",
  invertirColor = false,
}: {
  valor: number;
  sufijo?: string;
  invertirColor?: boolean;
}) {
  const positivo = valor > 0;
  const neutro = valor === 0;
  const esBueno = invertirColor ? !positivo : positivo;

  if (neutro) {
    return (
      <span className="inline-flex flex-wrap items-baseline gap-x-1.5 text-xs font-medium text-slate-600">
        <span className="whitespace-nowrap">0{sufijo}</span>
        <span className="whitespace-nowrap text-slate-500">vs período ant.</span>
      </span>
    );
  }

  return (
    <div className="flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5 text-xs">
      <span
        className={`inline-flex items-center gap-0.5 whitespace-nowrap font-semibold numeros-tabulares ${
          esBueno ? "text-[#047857]" : "text-[#BE123C]"
        }`}
      >
        {positivo ? (
          <ArrowUpRight className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
        ) : (
          <ArrowDownRight className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
        )}
        {positivo ? `+${valor}` : valor}
        {sufijo}
      </span>
      <span className="whitespace-nowrap font-normal text-slate-500">
        vs período ant.
      </span>
    </div>
  );
}

export function VistaDashboardSenior() {
  const [rango, setRango] = useState<RangoTemporal>("30d");
  const [categoriaId, setCategoriaId] = useState<number | undefined>(undefined);
  const [barrioId, setBarrioId] = useState<number | undefined>(undefined);
  const [estadoSac, setEstadoSac] = useState<EstadoSACFiltro>("todos");
  const [catalogos, setCatalogos] = useState<CatalogosOperativos | null>(null);
  const [resumen, setResumen] = useState<ResumenDashboardEjecutivo | null>(null);
  const [cargando, setCargando] = useState(true);
  const [suspendido, setSuspendido] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const catsCache = clienteAPI.leerCacheCatalogos();
    if (catsCache) {
      setCatalogos(catsCache);
    }
    clienteAPI
      .obtenerCatalogos()
      .then(setCatalogos)
      .catch(() => {
        // los errores de acceso/servicio se manejan en cargarTodo
      });
  }, []);

  const cargarTodo = useCallback(async () => {
    const fechas = calcularRangoFechas(rango);
    const params = {
      ...fechas,
      categoria_id: categoriaId,
      barrio_id: barrioId,
      estado_sac: estadoSac,
    };
    const cacheExistente = clienteAPI.leerCacheResumenDashboard(params);
    if (cacheExistente) {
      setResumen(cacheExistente);
      setCargando(false);
    } else {
      setCargando((prev) => (resumen ? prev : true));
    }
    setError(null);
    try {
      const dash = await clienteAPI.obtenerResumenDashboard(params);
      setResumen(dash);
      setSuspendido(null);
      clienteAPI.precargarVistasPrincipales();
    } catch (err) {
      if (err instanceof ErrorClienteAPI && err.estadoHttp === 402) {
        setSuspendido(err.message);
      } else if (!cacheExistente) {
        setError(err instanceof Error ? err.message : "Error cargando métricas.");
      }
    } finally {
      setCargando(false);
    }
  }, [rango, categoriaId, barrioId, estadoSac]);

  useEffect(() => {
    cargarTodo();
  }, [cargarTodo]);

  useEffect(() => {
    const alActualizarBase = () => {
      void cargarTodo();
    };
    window.addEventListener("bienestar:base-operativa-actualizada", alActualizarBase);
    return () =>
      window.removeEventListener("bienestar:base-operativa-actualizada", alActualizarBase);
  }, [cargarTodo]);

  return (
    <>
      {suspendido ? (
        <TarjetaServicioSuspendido detalle={suspendido} />
      ) : (
        <>
          {/* Encabezado ejecutivo + selector de rango */}
          <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
            <div>
              <span className="inline-flex items-center rounded-full bg-[#EFF4FB] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.12em] text-[#163A70] ring-1 ring-[#BFDBFE]">
                Tablero Ejecutivo · Bienestar Animal
              </span>
              <h2 className="mt-2 text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
                ¿Cómo responde el equipo en calle y dónde se concentran los reclamos pendientes?
              </h2>
            </div>

            <div className="grid w-full grid-cols-3 gap-1 rounded-full bg-white p-1 ring-1 ring-slate-300/80 shadow-xs sm:inline-flex sm:w-auto">
              {(
                [
                  ["30d", "30 días"],
                  ["90d", "3 meses"],
                  ["180d", "6 meses"],
                ] as const
              ).map(([valor, etiqueta]) => (
                <button
                  key={valor}
                  type="button"
                  onClick={() => setRango(valor)}
                  className={`whitespace-nowrap rounded-full px-2 py-1.5 text-[11px] transition-[transform,background-color,color] duration-150 ease-out active:scale-95 sm:px-3.5 sm:text-xs ${
                    rango === valor
                      ? "bg-[#0F2342] font-semibold text-white"
                      : "font-medium text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <span className="hidden sm:inline">Últimos </span>
                  {etiqueta}
                </button>
              ))}
            </div>
          </div>

          {error && (
            <div className="mb-6 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-[#BE123C]">
              {error}
            </div>
          )}

          {/* Franja superior unificada: Filtros + Foco del dia */}
          <div className="mb-6 grid grid-cols-1 gap-4 xl:grid-cols-12">
            <div className="rounded-2xl bg-white p-4 ring-1 ring-slate-300/80 shadow-xs xl:col-span-6">
              <div className="mb-3 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-800">
                  <Filter className="h-3.5 w-3.5 text-[#163A70]" strokeWidth={1.75} />
                  Filtros de análisis
                </span>
                {(categoriaId || barrioId || estadoSac !== "todos") && (
                  <button
                    type="button"
                    onClick={() => {
                      setCategoriaId(undefined);
                      setBarrioId(undefined);
                      setEstadoSac("todos");
                    }}
                    className="text-xs font-semibold text-[#163A70] hover:underline"
                  >
                    Limpiar
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                    Categoría
                  </label>
                  <select
                    value={categoriaId ?? ""}
                    onChange={(e) =>
                      setCategoriaId(e.target.value ? Number(e.target.value) : undefined)
                    }
                    className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-900 focus:border-[#163A70] focus:bg-white focus:outline-none"
                  >
                    <option value="">Todas</option>
                    {catalogos?.categorias.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.nombre}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                    Barrio / Zona
                  </label>
                  <select
                    value={barrioId ?? ""}
                    onChange={(e) =>
                      setBarrioId(e.target.value ? Number(e.target.value) : undefined)
                    }
                    className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-900 focus:border-[#163A70] focus:bg-white focus:outline-none"
                  >
                    <option value="">Todos</option>
                    {catalogos?.barrios.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.nombre}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                    Estado SAC
                  </label>
                  <select
                    value={estadoSac}
                    onChange={(e) => setEstadoSac(e.target.value as EstadoSACFiltro)}
                    className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-900 focus:border-[#163A70] focus:bg-white focus:outline-none"
                  >
                    <option value="todos">Todos los reclamos</option>
                    <option value="enviados_sac">Enviados al SAC</option>
                    <option value="pendientes_sac">Pendientes de envío al SAC</option>
                  </select>
                </div>
              </div>
            </div>

            <div className="rounded-2xl bg-white p-4 ring-1 ring-slate-300/80 shadow-xs xl:col-span-6">
              <p className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-700">
                Foco del día
              </p>
              {cargando || !resumen ? (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[1, 2, 3, 4].map((k) => (
                    <div
                      key={k}
                      className="h-14 rounded-xl bg-slate-100 animate-pulse"
                    />
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="flex flex-col justify-between gap-1.5 rounded-xl bg-rose-50 px-3.5 py-2.5 ring-1 ring-rose-200">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <AlertCircle
                        className="h-3.5 w-3.5 shrink-0 text-[#BE123C]"
                        strokeWidth={1.75}
                      />
                      <span className="truncate whitespace-nowrap text-[11px] font-semibold text-rose-900">
                        Urgencias
                      </span>
                    </div>
                    <span className="font-mono text-lg font-bold numeros-tabulares text-[#BE123C] whitespace-nowrap">
                      {resumen.kpis_secundarios.urgencias_activas}
                    </span>
                  </div>

                  <div className="flex flex-col justify-between gap-1.5 rounded-xl bg-indigo-50 px-3.5 py-2.5 ring-1 ring-indigo-200">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <Inbox className="h-3.5 w-3.5 shrink-0 text-indigo-700" strokeWidth={1.75} />
                      <span className="truncate whitespace-nowrap text-[11px] font-semibold text-indigo-950">
                        En revisión
                      </span>
                    </div>
                    <span className="font-mono text-lg font-bold numeros-tabulares text-indigo-800 whitespace-nowrap">
                      {resumen.kpis_secundarios.en_revision ?? 0}
                    </span>
                  </div>

                  <div className="flex flex-col justify-between gap-1.5 rounded-xl bg-emerald-50 px-3.5 py-2.5 ring-1 ring-emerald-200">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <FileCheck2
                        className="h-3.5 w-3.5 shrink-0 text-[#047857]"
                        strokeWidth={1.75}
                      />
                      <span className="truncate whitespace-nowrap text-[11px] font-semibold text-emerald-900">
                        Listos SAC
                      </span>
                    </div>
                    <span className="font-mono text-lg font-bold numeros-tabulares text-[#047857] whitespace-nowrap">
                      {resumen.kpis_secundarios.listos_para_sac}
                    </span>
                  </div>

                  <div className="flex flex-col justify-between gap-1.5 rounded-xl bg-[#EFF4FB] px-3.5 py-2.5 ring-1 ring-[#BFDBFE]">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <Clock className="h-3.5 w-3.5 shrink-0 text-[#163A70]" strokeWidth={1.75} />
                      <span className="truncate whitespace-nowrap text-[11px] font-semibold text-[#0F2342]">
                        SLA Prom.
                      </span>
                    </div>
                    <span className="font-mono text-lg font-bold numeros-tabulares text-[#163A70] whitespace-nowrap">
                      {resumen.kpis_secundarios.sla_promedio_horas} hs
                    </span>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Contenido Principal a ancho completo */}
          <section className="space-y-6">
            {cargando || !resumen ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                {[1, 2, 3].map((k) => (
                  <div
                    key={k}
                    className="h-36 rounded-2xl bg-white ring-1 ring-slate-300/80 animate-pulse"
                  />
                ))}
              </div>
            ) : (
              <>
                {/* Nota 01 & 02: KPI Principal Protagonista + 4 KPIs Secundarios con buen aire */}
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                  {/* Tarjeta Protagonista (4 columnas) */}
                  <div className="flex flex-col justify-between rounded-2xl border-l-4 border-[#163A70] bg-white p-5 ring-1 ring-slate-300/80 shadow-xs xl:col-span-4">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold uppercase tracking-wide text-slate-700">
                        {resumen.kpi_principal.titulo
                          .replace("RESOLUCION", "RESOLUCIÓN")
                          .replace("PERIODO", "PERÍODO")}
                      </span>
                      <span
                        className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          resumen.kpi_principal.en_meta
                            ? "bg-emerald-50 text-[#047857] ring-1 ring-emerald-300"
                            : "bg-rose-50 text-[#BE123C] ring-1 ring-rose-300"
                        }`}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.75} />
                        {resumen.kpi_principal.etiqueta_estado}
                      </span>
                    </div>

                    <div className="my-3 flex items-baseline gap-2.5">
                      <span className="font-mono text-4xl font-bold tracking-tight numeros-tabulares text-[#163A70]">
                        {resumen.kpi_principal.valor_pct}%
                      </span>
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
                        Meta {resumen.meta_resolucion_mensual_pct}%
                      </span>
                    </div>

                    <DeltaEtiqueta
                      valor={resumen.kpi_principal.delta_vs_anterior_pts}
                      sufijo=" pts"
                    />
                  </div>

                  {/* 5 KPIs Secundarios (8 columnas) */}
                  <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5 xl:col-span-8">
                    <div className="flex flex-col justify-between rounded-2xl bg-white p-4 ring-1 ring-slate-300/80 shadow-xs">
                      <span className="text-xs font-semibold text-slate-700">
                        Total del período
                      </span>
                      <span className="my-2 font-mono text-3xl font-bold numeros-tabulares text-slate-900">
                        {resumen.kpis_secundarios.total}
                      </span>
                      <DeltaEtiqueta valor={resumen.kpis_secundarios.delta_total_pct} />
                    </div>

                    <div className="flex flex-col justify-between rounded-2xl bg-white p-4 ring-1 ring-slate-300/80 shadow-xs">
                      <span className="text-xs font-semibold text-slate-700">
                        Pendientes
                      </span>
                      <span className="my-2 font-mono text-3xl font-bold numeros-tabulares text-slate-900">
                        {resumen.kpis_secundarios.pendientes}
                      </span>
                      <DeltaEtiqueta
                        valor={resumen.kpis_secundarios.delta_pendientes_pct}
                        invertirColor
                      />
                    </div>

                    <div className="flex flex-col justify-between rounded-2xl bg-white p-4 ring-1 ring-slate-300/80 shadow-xs">
                      <span className="text-xs font-semibold text-slate-700">
                        En proceso
                      </span>
                      <span className="my-2 font-mono text-3xl font-bold numeros-tabulares text-[#B45309]">
                        {resumen.kpis_secundarios.en_proceso}
                      </span>
                      <span className="text-xs font-medium text-slate-600">
                        En visita / móvil
                      </span>
                    </div>

                    <div className="flex flex-col justify-between rounded-2xl bg-white p-4 ring-1 ring-slate-300/80 shadow-xs">
                      <span className="text-xs font-semibold text-slate-700">
                        Solucionados
                      </span>
                      <span className="my-2 font-mono text-3xl font-bold numeros-tabulares text-[#047857]">
                        {resumen.kpis_secundarios.solucionados}
                      </span>
                      <DeltaEtiqueta valor={resumen.kpis_secundarios.delta_solucionados_pct} />
                    </div>

                    <div className="col-span-2 flex flex-col justify-between rounded-2xl bg-white p-4 ring-1 ring-slate-300/80 shadow-xs sm:col-span-1">
                      <span className="text-xs font-semibold text-slate-700">
                        Enviados al SAC
                      </span>
                      <span className="my-2 font-mono text-3xl font-bold numeros-tabulares text-[#163A70]">
                        {resumen.kpis_secundarios.enviados_sac ?? 0}
                      </span>
                      <span className="text-xs font-medium text-slate-600">
                        {resumen.kpis_secundarios.pct_enviados_sac ?? 0}% enviados al SAC
                      </span>
                    </div>
                  </div>
                </div>

                {/* Nota 03 & 04: Grafico Principal con Titulo Conclusivo, Alto Contraste y Resumen Ejecutivo */}
                <div className="rounded-2xl bg-white p-3.5 ring-1 ring-slate-300/80 shadow-xs sm:p-5">
                  <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-semibold text-slate-600">
                        {resumen.evolucion_mensual.pregunta}
                      </p>
                      <h3 className="mt-0.5 text-base font-bold text-slate-900">
                        {resumen.evolucion_mensual.titulo_conclusivo}
                      </h3>
                    </div>
                    <div className="flex items-center gap-4 text-xs font-medium text-slate-700">
                      <span className="inline-flex items-center gap-1.5">
                        <span className="h-2.5 w-2.5 rounded-xs bg-[#163A70]" />
                        Mes pico de demanda
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <span className="h-2.5 w-2.5 rounded-xs bg-[#94A3B8]" />
                        Resto del período
                      </span>
                    </div>
                  </div>

                  <div className="h-56 w-full sm:h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={resumen.evolucion_mensual.meses}
                        margin={{ top: 10, right: 16, left: -12, bottom: 0 }}
                      >
                        <CartesianGrid
                          strokeDasharray="3 3"
                          vertical={false}
                          stroke="#CBD5E1"
                        />
                        <XAxis
                          dataKey="etiqueta"
                          tick={{ fontSize: 12, fill: "#334155", fontWeight: 500 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <YAxis
                          tick={{ fontSize: 12, fill: "#334155", fontWeight: 500 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          cursor={{ fill: "#F1F5F9" }}
                          contentStyle={{
                            borderRadius: "12px",
                            border: "1px solid #CBD5E1",
                            fontSize: "12px",
                            color: "#0F172A",
                          }}
                          formatter={(value: number, name: string) => [
                            value,
                            name === "total" ? "Reclamos totales" : "Solucionados",
                          ]}
                        />
                        <ReferenceLine
                          y={
                            resumen.evolucion_mensual.meses.length > 0
                              ? Math.round(
                                  (resumen.evolucion_mensual.meses.reduce(
                                    (acc, m) => acc + m.total,
                                    0
                                  ) /
                                    resumen.evolucion_mensual.meses.length) *
                                    (resumen.meta_resolucion_mensual_pct / 100)
                                )
                              : 0
                          }
                          stroke="#047857"
                          strokeWidth={1.75}
                          strokeDasharray="4 4"
                          label={{
                            value: `Meta ${resumen.meta_resolucion_mensual_pct}%`,
                            position: "insideTopRight",
                            fill: "#047857",
                            fontSize: 11,
                            fontWeight: 700,
                          }}
                        />
                        <Bar dataKey="total" radius={[6, 6, 0, 0]} maxBarSize={46}>
                          {resumen.evolucion_mensual.meses.map((mes) => (
                            <Cell
                              key={mes.periodo}
                              fill={mes.es_mes_destacado ? "#163A70" : "#94A3B8"}
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  {/* Bloque Resumen Ejecutivo */}
                  <div className="mt-4 rounded-xl border-l-4 border-[#163A70] bg-[#EFF4FB] px-4 py-3">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-[#163A70]">
                      Resumen ejecutivo
                    </p>
                    <p className="mt-1 text-xs font-medium leading-relaxed text-slate-800">
                      {resumen.evolucion_mensual.resumen_ejecutivo}
                    </p>
                  </div>
                </div>

                {/* Desglose en 2 Tarjetas (1 pregunta por grafico + valores directos) */}
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {/* Por Categoria */}
                  <div className="rounded-2xl bg-white p-5 ring-1 ring-slate-300/80 shadow-xs">
                    <p className="text-xs font-semibold text-slate-600">
                      {resumen.por_categoria.pregunta}
                    </p>
                    <h3 className="mt-0.5 mb-4 text-sm font-bold text-slate-900">
                      Distribución por categoría de reclamo
                    </h3>
                    <div className="space-y-3">
                      {resumen.por_categoria.items.map((cat) => (
                        <div key={cat.nombre} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="truncate pr-2 font-semibold text-slate-800">
                              {cat.nombre}
                            </span>
                            <span className="font-mono font-bold numeros-tabulares text-slate-900">
                              {cat.cantidad}{" "}
                              <span className="text-xs font-medium text-slate-600">
                                ({cat.porcentaje}%)
                              </span>
                            </span>
                          </div>
                          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
                            <div
                              className="h-full rounded-full transition-all duration-500"
                              style={{
                                width: `${Math.max(cat.porcentaje, 3)}%`,
                                backgroundColor: cat.es_principal ? "#163A70" : "#64748B",
                              }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Top Barrios */}
                  <div className="rounded-2xl bg-white p-5 ring-1 ring-slate-300/80 shadow-xs">
                    <p className="text-xs font-semibold text-slate-600">
                      {resumen.top_barrios_pendientes.pregunta}
                    </p>
                    <h3 className="mt-0.5 mb-4 text-sm font-bold text-slate-900">
                      Top barrios por casos activos e históricos
                    </h3>
                    <div className="space-y-3">
                      {resumen.top_barrios_pendientes.items.map((b) => {
                        const maxTotal =
                          resumen.top_barrios_pendientes.items[0]?.total || 1;
                        const anchoPct = Math.round((b.total / maxTotal) * 100);
                        return (
                          <div key={b.barrio} className="space-y-1">
                            <div className="flex items-center justify-between text-xs">
                              <span className="font-semibold text-slate-800">
                                {b.barrio}
                              </span>
                              <span className="font-mono numeros-tabulares text-xs">
                                <strong
                                  className={
                                    b.es_critico ? "text-[#BE123C]" : "text-slate-900"
                                  }
                                >
                                  {b.activos} activos
                                </strong>{" "}
                                <span className="font-medium text-slate-600">/ {b.total} total</span>
                              </span>
                            </div>
                            <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
                              <div
                                className="h-full rounded-full transition-all duration-500"
                                style={{
                                  width: `${Math.max(anchoPct, 4)}%`,
                                  backgroundColor: b.es_critico ? "#BE123C" : "#64748B",
                                }}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
                {/* Opcion B: Resumen de Gestion SAC */}
                {resumen.resumen_gestion_sac && (
                  <div className="rounded-2xl bg-white p-5 ring-1 ring-slate-300/80 shadow-xs space-y-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#047857] ring-1 ring-emerald-200">
                          <Send className="h-3 w-3" strokeWidth={1.75} />
                          Gestión SAC · Historial y Avance
                        </span>
                        <h3 className="mt-1 text-base font-bold text-slate-900">
                          Resumen de Gestión SAC
                        </h3>
                      </div>

                      <Link
                        href="/recepcion"
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#0F2342] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#163A70]"
                      >
                        <span>Abrir Recepción SAC</span>
                        <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.75} />
                      </Link>
                    </div>

                    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                      {/* Ultimos enviados al SAC */}
                      <div className="lg:col-span-7 overflow-hidden rounded-xl border border-slate-200 bg-white">
                        <div className="flex items-center justify-between border-b border-slate-200 bg-[#F8FAFC] px-4 py-3">
                          <span className="text-xs font-bold text-slate-900">
                            Últimos casos enviados al SAC
                          </span>
                          <span className="rounded-full bg-slate-200/80 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-slate-700">
                            Últimos {resumen.resumen_gestion_sac.ultimos_enviados.length}
                          </span>
                        </div>
                        {resumen.resumen_gestion_sac.ultimos_enviados.length === 0 ? (
                          <p className="p-6 text-center text-xs text-slate-600">
                            Todavía no hay envíos registrados en el SAC.
                          </p>
                        ) : (
                          <>
                            {/* Vista móvil en tarjetas sin scroll horizontal */}
                            <div className="divide-y divide-slate-200/80 sm:hidden">
                              {resumen.resumen_gestion_sac.ultimos_enviados.map((u) => {
                                const esRev = u.estado_codigo === "en_revision";
                                return (
                                  <div key={u.id} className="space-y-1.5 p-3.5">
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="inline-flex items-center rounded-md bg-[#EFF4FB] px-2 py-0.5 font-mono text-xs font-bold text-[#0F2342] ring-1 ring-[#BFDBFE]">
                                        {u.numero_contacto_sac}
                                      </span>
                                      <span
                                        className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ${
                                          esRev
                                            ? "bg-indigo-100 text-indigo-900 ring-indigo-300"
                                            : "bg-emerald-100 text-[#065F46] ring-emerald-300"
                                        }`}
                                      >
                                        <span
                                          className={`h-1.5 w-1.5 rounded-full ${
                                            esRev ? "bg-indigo-600" : "bg-[#047857]"
                                          }`}
                                        />
                                        {u.estado_nombre}
                                      </span>
                                    </div>
                                    <div>
                                      <p className="text-xs font-bold text-slate-900">
                                        {u.barrio_nombre}
                                      </p>
                                      <p className="text-[11px] font-medium text-slate-600">
                                        {u.categoria_nombre}
                                      </p>
                                    </div>
                                    <div className="flex items-center justify-between gap-2 pt-0.5 text-[11px]">
                                      <span className="truncate font-semibold text-slate-700">
                                        {u.forma_cierre_sac}
                                      </span>
                                      <span className="shrink-0 font-mono text-[10px] font-medium text-slate-500">
                                        {u.enviado_a_sac_en
                                          ? new Date(u.enviado_a_sac_en).toLocaleDateString("es-AR")
                                          : "—"}
                                      </span>
                                    </div>
                                  </div>
                                );
                              })}
                            </div>

                            {/* Vista escritorio en tabla */}
                            <div className="hidden overflow-x-auto sm:block">
                              <table className="w-full text-left text-xs">
                                <thead className="border-b border-slate-200 bg-slate-50/70 text-[11px] font-bold uppercase tracking-wide text-slate-600">
                                  <tr>
                                    <th className="px-3.5 py-2.5">N° SAC</th>
                                    <th className="px-3.5 py-2.5">Zona y Categoría</th>
                                    <th className="px-3.5 py-2.5">Estado</th>
                                    <th className="px-3.5 py-2.5">Carga SAC</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-200/80">
                                  {resumen.resumen_gestion_sac.ultimos_enviados.map((u) => {
                                    const esRev = u.estado_codigo === "en_revision";
                                    return (
                                      <tr
                                        key={u.id}
                                        className="even:bg-slate-50/50 transition-colors duration-150 hover:bg-[#EFF4FB]/70"
                                      >
                                        <td className="whitespace-nowrap px-3.5 py-3">
                                          <span className="inline-flex items-center rounded-md bg-[#EFF4FB] px-2 py-0.5 font-mono text-xs font-bold text-[#0F2342] ring-1 ring-[#BFDBFE]">
                                            {u.numero_contacto_sac}
                                          </span>
                                        </td>
                                        <td className="px-3.5 py-3">
                                          <p className="text-xs font-bold text-slate-900">
                                            {u.barrio_nombre}
                                          </p>
                                          <p className="text-[11px] font-medium text-slate-600">
                                            {u.categoria_nombre}
                                          </p>
                                        </td>
                                        <td className="px-3.5 py-3">
                                          <span
                                            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ${
                                              esRev
                                                ? "bg-indigo-100 text-indigo-900 ring-indigo-300"
                                                : "bg-emerald-100 text-[#065F46] ring-emerald-300"
                                            }`}
                                          >
                                            <span
                                              className={`h-1.5 w-1.5 rounded-full ${
                                                esRev ? "bg-indigo-600" : "bg-[#047857]"
                                              }`}
                                            />
                                            {u.estado_nombre}
                                          </span>
                                        </td>
                                        <td className="px-3.5 py-3 text-[11px]">
                                          <p className="font-semibold text-slate-800">
                                            {u.forma_cierre_sac}
                                          </p>
                                          <p className="mt-0.5 font-mono text-[10px] font-medium text-slate-500">
                                            {u.enviado_a_sac_en
                                              ? new Date(u.enviado_a_sac_en).toLocaleDateString("es-AR")
                                              : "—"}
                                          </p>
                                        </td>
                                      </tr>
                                    );
                                  })}
                                </tbody>
                              </table>
                            </div>
                          </>
                        )}
                      </div>

                      {/* Avance por barrio y categoria */}
                      <div className="lg:col-span-5 space-y-4">
                        <div className="rounded-xl border border-slate-200 bg-white p-4">
                          <div className="mb-3 flex items-center justify-between">
                            <h4 className="text-xs font-bold text-slate-900">
                              Avance de envío al SAC por barrio
                            </h4>
                            <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                              Top 5
                            </span>
                          </div>
                          <div className="space-y-3">
                            {resumen.resumen_gestion_sac.avance_por_barrio.slice(0, 5).map((b) => {
                              const totSac = b.enviados_sac + b.pendientes_sac;
                              const pct = totSac > 0 ? Math.round((b.enviados_sac / totSac) * 100) : 0;
                              const completo = b.pendientes_sac === 0 && b.enviados_sac > 0;
                              return (
                                <div key={b.barrio} className="space-y-1.5">
                                  <div className="flex items-center justify-between gap-2 text-[11px]">
                                    <span className="truncate font-bold text-slate-900">
                                      {b.barrio}
                                    </span>
                                    <div className="flex shrink-0 items-center gap-2 font-mono numeros-tabulares">
                                      <span className="text-slate-700">
                                        <strong className="text-[#047857]">{b.enviados_sac}</strong> env
                                        {b.pendientes_sac > 0 ? (
                                          <span className="text-[#B45309]"> · {b.pendientes_sac} pend</span>
                                        ) : null}
                                        {b.en_revision > 0 ? (
                                          <span className="text-indigo-700"> · {b.en_revision} rev</span>
                                        ) : null}
                                      </span>
                                      <span
                                        className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold ${
                                          completo
                                            ? "bg-emerald-100 text-[#065F46]"
                                            : "bg-[#EFF4FB] text-[#163A70]"
                                        }`}
                                      >
                                        {pct}%
                                      </span>
                                    </div>
                                  </div>
                                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
                                    <div
                                      className={`h-full rounded-full transition-all duration-300 ${
                                        completo ? "bg-[#047857]" : "bg-[#163A70]"
                                      }`}
                                      style={{ width: `${Math.max(pct, b.enviados_sac > 0 ? 6 : 0)}%` }}
                                    />
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>

                        <div className="rounded-xl border border-slate-200 bg-white p-4">
                          <h4 className="mb-3 text-xs font-bold text-slate-900">
                            Avance de envío al SAC por categoría
                          </h4>
                          <div className="space-y-2.5">
                            {resumen.resumen_gestion_sac.avance_por_categoria.slice(0, 4).map((c) => {
                              const totCat = c.enviados_sac + c.pendientes_sac;
                              const pctCat = totCat > 0 ? Math.round((c.enviados_sac / totCat) * 100) : 0;
                              const completoCat = c.pendientes_sac === 0 && c.enviados_sac > 0;
                              return (
                                <div
                                  key={c.categoria}
                                  className="space-y-1.5 rounded-lg border border-slate-200/80 bg-[#F8FAFC] px-3 py-2"
                                >
                                  <div className="flex items-center justify-between gap-2 text-[11px]">
                                    <span className="truncate font-bold text-slate-900">
                                      {c.categoria}
                                    </span>
                                    <span className="shrink-0 font-mono font-semibold text-slate-700 numeros-tabulares">
                                      <strong className="text-[#047857]">{c.enviados_sac}</strong>/{totCat} SAC{" "}
                                      <span className="text-slate-500">({pctCat}%)</span>
                                    </span>
                                  </div>
                                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                                    <div
                                      className={`h-full rounded-full transition-all duration-300 ${
                                        completoCat ? "bg-[#047857]" : "bg-[#163A70]"
                                      }`}
                                      style={{ width: `${Math.max(pctCat, c.enviados_sac > 0 ? 6 : 0)}%` }}
                                    />
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}
          </section>
        </>
      )}
    </>
  );
}
