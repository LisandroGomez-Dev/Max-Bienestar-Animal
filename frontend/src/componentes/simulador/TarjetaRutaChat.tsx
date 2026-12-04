"use client";

import { useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ExternalLink,
  FileSearch,
  MapPin,
  Navigation,
  Route,
} from "lucide-react";
import type { DatosInteractivosRuta } from "@/lib/tipos_dominio";

const TOKEN_FORMATO_REGEX =
  /(https?:\/\/[^\s]+|\*\*[^*\n]+\*\*|\*[^*\n]+\*|`[^`\n]+`)/g;

export function TextoWhatsAppFormateado({ texto }: { texto: string }) {
  const lineas = texto.split("\n");
  return (
    <div className="space-y-1 leading-relaxed">
      {lineas.map((linea, idxLinea) => {
        if (!linea.trim()) {
          return <div key={idxLinea} className="h-1.5" />;
        }
        const partes = linea.split(TOKEN_FORMATO_REGEX);
        return (
          <p key={idxLinea} className="break-words">
            {partes.map((parte, idxParte) => {
              if (!parte) return null;
              if (parte.startsWith("http://") || parte.startsWith("https://")) {
                return (
                  <a
                    key={idxParte}
                    href={parte}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 font-semibold text-[#163A70] underline decoration-[#163A70]/40 hover:text-[#0F2342]"
                  >
                    <span>Abrir en Google Maps</span>
                    <ExternalLink className="h-3 w-3 shrink-0" strokeWidth={1.75} />
                  </a>
                );
              }
              if (parte.startsWith("**") && parte.endsWith("**") && parte.length > 4) {
                return (
                  <strong key={idxParte} className="font-bold text-slate-900">
                    {parte.slice(2, -2)}
                  </strong>
                );
              }
              if (parte.startsWith("*") && parte.endsWith("*") && parte.length > 2) {
                return (
                  <strong key={idxParte} className="font-bold text-slate-900">
                    {parte.slice(1, -1)}
                  </strong>
                );
              }
              if (parte.startsWith("`") && parte.endsWith("`") && parte.length > 2) {
                return (
                  <code
                    key={idxParte}
                    className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[#163A70]"
                  >
                    {parte.slice(1, -1)}
                  </code>
                );
              }
              return <span key={idxParte}>{parte}</span>;
            })}
          </p>
        );
      })}
    </div>
  );
}

export function TarjetaRutaChat({
  datos,
  deshabilitado,
  esTarjetaActiva = true,
  alTomarParadas,
  alConsultarCaso,
}: {
  datos: DatosInteractivosRuta;
  deshabilitado: boolean;
  esTarjetaActiva?: boolean;
  alTomarParadas: (paradas: number[] | "todos") => void;
  alConsultarCaso: (numeroSac: string) => void;
}) {
  const [seleccionadas, setSeleccionadas] = useState<number[]>([]);

  const paradasPendientes = datos.paradas.filter((p) => !p.aceptada_por_jefe);
  const seleccionBloqueada = deshabilitado || !esTarjetaActiva;

  function alternarParada(orden: number) {
    setSeleccionadas((prev) =>
      prev.includes(orden) ? prev.filter((x) => x !== orden) : [...prev, orden].sort((a, b) => a - b)
    );
  }

  return (
    <div className="space-y-3">
      {/* Cabecera del recorrido */}
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[11px] font-bold text-white">
              <Route className="h-3 w-3" strokeWidth={1.75} />
              Ruta #{datos.plan_id}
            </span>
            {datos.filtro_aplicado && (
              <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold text-[#163A70] ring-1 ring-[#BFDBFE]">
                {datos.filtro_aplicado}
              </span>
            )}
            <span className="font-mono text-xs font-bold text-[#163A70] numeros-tabulares">
              {datos.paradas.length} paradas · {datos.distancia_total_km.toFixed(2)} km
            </span>
          </div>

          {datos.enlace_ruta_completa_maps && (
            <a
              href={datos.enlace_ruta_completa_maps}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-full bg-[#0F2342] px-3 py-1 text-[11px] font-semibold text-white transition-colors hover:bg-[#163A70]"
            >
              <Navigation className="h-3 w-3" strokeWidth={1.75} />
              <span>Abrir recorrido en Maps</span>
              <ExternalLink className="h-3 w-3" strokeWidth={1.75} />
            </a>
          )}
        </div>
        <p className="mt-1.5 flex items-center gap-1 text-[11px] font-medium text-slate-700">
          <MapPin className="h-3 w-3 shrink-0 text-[#163A70]" strokeWidth={1.75} />
          <span className="truncate">Desde: {datos.origen_direccion}</span>
        </p>
      </div>

      {/* Lista de tarjetas por parada */}
      <div className="space-y-2">
        {datos.paradas.map((parada) => {
          const marcada =
            parada.aceptada_por_jefe || seleccionadas.includes(parada.orden_parada);
          return (
            <div
              key={`${datos.plan_id}-${parada.reclamo_id}`}
              className={`rounded-xl border p-3 transition-colors ${
                parada.aceptada_por_jefe
                  ? "border-emerald-200 bg-emerald-50/60"
                  : marcada
                  ? "border-[#163A70] bg-[#EFF4FB]/70"
                  : "border-slate-200 bg-[#F8FAFC] hover:border-slate-300"
              }`}
            >
              <div className="flex items-start gap-2.5">
                <button
                  type="button"
                  disabled={seleccionBloqueada || parada.aceptada_por_jefe}
                  onClick={() => alternarParada(parada.orden_parada)}
                  aria-label={`Seleccionar parada ${parada.orden_parada}`}
                  className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition-colors ${
                    parada.aceptada_por_jefe
                      ? "border-[#047857] bg-[#047857] text-white"
                      : marcada
                      ? "border-[#0F2342] bg-[#0F2342] text-white"
                      : "border-slate-300 bg-white hover:border-[#163A70]"
                  }`}
                >
                  {marcada && <Check className="h-3.5 w-3.5" strokeWidth={2.5} />}
                </button>

                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="inline-flex h-5 items-center rounded-md bg-[#0F2342] px-1.5 font-mono text-[11px] font-bold text-white">
                        #{parada.orden_parada}
                      </span>
                      <span className="font-mono text-xs font-bold text-[#163A70]">
                        {parada.numero_contacto_sac}
                      </span>
                      <span className="text-xs font-bold text-slate-900">
                        · {parada.categoria_nombre}
                      </span>
                    </div>

                    <div className="flex items-center gap-1.5">
                      {parada.aceptada_por_jefe ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-[#047857]">
                          <CheckCircle2 className="h-3 w-3" strokeWidth={2} />
                          En proceso
                        </span>
                      ) : parada.requiere_respuesta_inmediata ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-[#BE123C]">
                          <AlertCircle className="h-3 w-3" strokeWidth={2} />
                          Rta. Inmediata
                        </span>
                      ) : null}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[11px] font-medium text-slate-700">
                      {parada.direccion} ({parada.barrio_nombre || "Sin barrio"}) ·{" "}
                      <span className="font-mono font-semibold text-slate-800">
                        +{parada.distancia_desde_anterior_km.toFixed(2)} km
                      </span>
                    </p>

                    <div className="flex items-center gap-1.5">
                      {parada.enlace_google_maps && (
                        <a
                          href={parada.enlace_google_maps}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-lg bg-white px-2 py-1 text-[11px] font-semibold text-[#163A70] ring-1 ring-slate-300/80 hover:bg-slate-100"
                        >
                          <MapPin className="h-3 w-3" strokeWidth={1.75} />
                          <span>Maps</span>
                        </a>
                      )}
                      <button
                        type="button"
                        disabled={deshabilitado}
                        onClick={() => alConsultarCaso(parada.numero_contacto_sac)}
                        className="inline-flex items-center gap-1 rounded-lg bg-white px-2 py-1 text-[11px] font-semibold text-slate-800 ring-1 ring-slate-300/80 hover:bg-slate-100 disabled:opacity-50"
                      >
                        <FileSearch className="h-3 w-3 text-[#163A70]" strokeWidth={1.75} />
                        <span>Ver ficha</span>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {datos.en_proceso_cercanos && datos.en_proceso_cercanos.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-2.5">
          <p className="flex items-center gap-1.5 text-[11px] font-bold text-[#B45309]">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
            <span>
              {datos.en_proceso_cercanos.length} caso(s) En proceso a menos de 500 m
            </span>
          </p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {datos.en_proceso_cercanos.map((c) => (
              <button
                key={c.reclamo_id}
                type="button"
                disabled={deshabilitado}
                onClick={() => alConsultarCaso(c.numero_contacto_sac)}
                className="inline-flex items-center gap-1 rounded-lg bg-white px-2 py-1 text-[11px] font-semibold text-slate-800 ring-1 ring-amber-300/80 hover:bg-amber-100/60 disabled:opacity-50"
              >
                <span className="font-mono font-bold text-[#163A70]">
                  {c.numero_contacto_sac}
                </span>
                <span>
                  · {c.categoria_nombre} ({c.distancia_km.toFixed(2)} km)
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {datos.reclamos_sin_coordenadas.length > 0 && (
        <p className="rounded-lg bg-amber-50 px-3 py-1.5 text-[11px] font-medium text-[#B45309] ring-1 ring-amber-200">
          {datos.reclamos_sin_coordenadas.length} caso(s) sin coordenadas:{" "}
          {datos.reclamos_sin_coordenadas.slice(0, 5).join(", ")}
        </p>
      )}

      {/* Acciones rapidas */}
      {paradasPendientes.length > 0 && esTarjetaActiva && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-2.5">
          <button
            type="button"
            disabled={seleccionBloqueada || seleccionadas.length === 0}
            onClick={() => {
              const elegidas = [...seleccionadas];
              setSeleccionadas([]);
              alTomarParadas(elegidas);
            }}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#0F2342] px-3.5 py-1.5 text-[11px] font-semibold text-white transition-colors hover:bg-[#163A70] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <Check className="h-3.5 w-3.5" strokeWidth={2} />
            <span>
              Tomar seleccionadas
              {seleccionadas.length > 0 ? ` (${seleccionadas.length})` : ""}
            </span>
          </button>

          <button
            type="button"
            disabled={seleccionBloqueada}
            onClick={() => {
              setSeleccionadas([]);
              alTomarParadas("todos");
            }}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#047857] px-3.5 py-1.5 text-[11px] font-semibold text-white transition-colors hover:bg-[#065F46] disabled:opacity-50"
          >
            <span>Tomar todas ({paradasPendientes.length})</span>
          </button>
        </div>
      )}
    </div>
  );
}
