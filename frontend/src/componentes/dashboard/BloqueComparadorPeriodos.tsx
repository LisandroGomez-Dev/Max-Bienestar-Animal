"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowRightLeft } from "lucide-react";
import { clienteAPI, ErrorClienteAPI } from "@/lib/cliente_api";
import type { ComparacionRangosRespuesta } from "@/lib/tipos_dominio";

function formatearFechaInput(diasAtras: number): string {
  const d = new Date(Date.now() - diasAtras * 24 * 60 * 60 * 1000);
  return d.toISOString().slice(0, 10);
}

export function BloqueComparadorPeriodos({
  categoriaId,
  barrioId,
}: {
  categoriaId?: number;
  barrioId?: number;
}) {
  const [aDesde, setADesde] = useState(formatearFechaInput(60));
  const [aHasta, setAHasta] = useState(formatearFechaInput(31));
  const [bDesde, setBDesde] = useState(formatearFechaInput(30));
  const [bHasta, setBHasta] = useState(formatearFechaInput(0));
  const [comparacion, setComparacion] =
    useState<ComparacionRangosRespuesta | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cargarComparacion = useCallback(async () => {
    const params = {
      periodo_a_desde: new Date(`${aDesde}T00:00:00Z`).toISOString(),
      periodo_a_hasta: new Date(`${aHasta}T23:59:59Z`).toISOString(),
      periodo_b_desde: new Date(`${bDesde}T00:00:00Z`).toISOString(),
      periodo_b_hasta: new Date(`${bHasta}T23:59:59Z`).toISOString(),
      categoria_id: categoriaId,
      barrio_id: barrioId,
    };
    const cacheComp = clienteAPI.leerCacheComparacionRangos(params);
    if (cacheComp) {
      setComparacion(cacheComp);
    }
    setError(null);
    try {
      const comp = await clienteAPI.compararRangosMeses(params);
      setComparacion(comp);
    } catch (err) {
      if (err instanceof ErrorClienteAPI && err.estadoHttp === 402) {
        return;
      }
      if (!cacheComp) {
        setError(
          err instanceof Error ? err.message : "No se pudo cargar la comparación de períodos."
        );
      }
    }
  }, [aDesde, aHasta, bDesde, bHasta, categoriaId, barrioId]);

  useEffect(() => {
    cargarComparacion();
  }, [cargarComparacion]);

  return (
    <section className="rounded-2xl bg-white p-5 ring-1 ring-slate-300/80 shadow-xs">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-slate-600">
            ¿Mejoramos la tasa de resolución y bajamos la demora respecto al rango anterior?
          </p>
          <h3 className="mt-0.5 flex items-center gap-2 text-base font-bold text-slate-900">
            <ArrowRightLeft className="h-4 w-4 text-[#163A70]" strokeWidth={1.75} />
            Comparador de Períodos (Análisis Histórico)
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div className="flex items-center gap-1.5 rounded-xl bg-slate-50 px-3 py-1.5 ring-1 ring-slate-300/80">
            <span className="font-semibold text-slate-700">Período A:</span>
            <input
              type="date"
              value={aDesde}
              onChange={(e) => setADesde(e.target.value)}
              className="bg-transparent font-mono text-xs text-slate-900 focus:outline-none"
            />
            <span className="text-slate-600">a</span>
            <input
              type="date"
              value={aHasta}
              onChange={(e) => setAHasta(e.target.value)}
              className="bg-transparent font-mono text-xs text-slate-900 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-1.5 rounded-xl bg-[#EFF4FB] px-3 py-1.5 ring-1 ring-[#BFDBFE]">
            <span className="font-semibold text-[#163A70]">Período B:</span>
            <input
              type="date"
              value={bDesde}
              onChange={(e) => setBDesde(e.target.value)}
              className="bg-transparent font-mono text-xs text-slate-900 focus:outline-none"
            />
            <span className="text-slate-600">a</span>
            <input
              type="date"
              value={bHasta}
              onChange={(e) => setBHasta(e.target.value)}
              className="bg-transparent font-mono text-xs text-slate-900 focus:outline-none"
            />
          </div>
        </div>
      </div>

      {error && (
        <p className="mb-3 text-xs font-medium text-[#BE123C]">{error}</p>
      )}

      {comparacion && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl bg-[#F8FAFC] p-4 ring-1 ring-slate-200">
            <p className="text-xs font-semibold text-slate-700">
              Volumen de Reclamos
            </p>
            <div className="mt-2 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold numeros-tabulares text-[#163A70]">
                {comparacion.periodo_b.total}
              </span>
              <span className="font-mono text-xs font-medium text-slate-600">
                vs {comparacion.periodo_a.total} (A)
              </span>
            </div>
            <p className="mt-1.5 font-mono text-xs font-semibold text-slate-700">
              Variación: {comparacion.diferencias.variacion_total_pct > 0 ? "+" : ""}
              {comparacion.diferencias.variacion_total_pct}%
            </p>
          </div>

          <div className="rounded-xl bg-[#F8FAFC] p-4 ring-1 ring-slate-200">
            <p className="text-xs font-semibold text-slate-700">
              Tasa de Resolución
            </p>
            <div className="mt-2 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold numeros-tabulares text-[#047857]">
                {comparacion.periodo_b.tasa_resolucion_pct}%
              </span>
              <span className="font-mono text-xs font-medium text-slate-600">
                vs {comparacion.periodo_a.tasa_resolucion_pct}% (A)
              </span>
            </div>
            <p
              className={`mt-1.5 font-mono text-xs font-semibold ${
                comparacion.diferencias.diferencia_tasa_resolucion_pts >= 0
                  ? "text-[#047857]"
                  : "text-[#BE123C]"
              }`}
            >
              {comparacion.diferencias.diferencia_tasa_resolucion_pts > 0 ? "+" : ""}
              {comparacion.diferencias.diferencia_tasa_resolucion_pts} pts
            </p>
          </div>

          <div className="rounded-xl bg-[#F8FAFC] p-4 ring-1 ring-slate-200">
            <p className="text-xs font-semibold text-slate-700">
              SLA Promedio de Cierre
            </p>
            <div className="mt-2 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold numeros-tabulares text-slate-900">
                {comparacion.periodo_b.sla_promedio_horas} hs
              </span>
              <span className="font-mono text-xs font-medium text-slate-600">
                vs {comparacion.periodo_a.sla_promedio_horas} hs (A)
              </span>
            </div>
            <p
              className={`mt-1.5 font-mono text-xs font-semibold ${
                comparacion.diferencias.diferencia_sla_horas <= 0
                  ? "text-[#047857]"
                  : "text-[#BE123C]"
              }`}
            >
              {comparacion.diferencias.diferencia_sla_horas > 0 ? "+" : ""}
              {comparacion.diferencias.diferencia_sla_horas} hs
            </p>
          </div>

          <div className="rounded-xl bg-[#F8FAFC] p-4 ring-1 ring-slate-200">
            <p className="text-xs font-semibold text-slate-700">
              Reincidencias (Reiterados)
            </p>
            <div className="mt-2 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold numeros-tabulares text-slate-900">
                {comparacion.periodo_b.total_reiterados}
              </span>
              <span className="font-mono text-xs font-medium text-slate-600">
                vs {comparacion.periodo_a.total_reiterados} (A)
              </span>
            </div>
            <p className="mt-1.5 font-mono text-xs font-semibold text-slate-700">
              Dif.: {comparacion.diferencias.diferencia_reiterados > 0 ? "+" : ""}
              {comparacion.diferencias.diferencia_reiterados}
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
