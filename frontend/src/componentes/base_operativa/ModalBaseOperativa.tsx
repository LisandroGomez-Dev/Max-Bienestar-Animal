"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { MapPin, X } from "lucide-react";
import { clienteAPI } from "@/lib/cliente_api";
import type { BaseOperativa } from "@/lib/tipos_dominio";

const MapaSelectorBase = dynamic(() => import("./MapaSelectorBase"), {
  ssr: false,
  loading: () => (
    <div className="h-64 w-full rounded-xl bg-slate-100 animate-pulse flex items-center justify-center text-sm text-slate-500">
      Cargando mapa de Corrientes...
    </div>
  ),
});

interface PropsModalBase {
  abierto: boolean;
  alCerrar: () => void;
  alGuardar?: (base: BaseOperativa) => void;
}

export function ModalBaseOperativa({
  abierto,
  alCerrar,
  alGuardar,
}: PropsModalBase) {
  const [direccion, setDireccion] = useState("");
  const [latitud, setLatitud] = useState(-27.46921);
  const [longitud, setLongitud] = useState(-58.83063);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!abierto) return;
    clienteAPI
      .obtenerBaseOperativa()
      .then((res) => {
        setDireccion(res.direccion);
        setLatitud(res.latitud);
        setLongitud(res.longitud);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Error al cargar base"));
  }, [abierto]);

  if (!abierto) return null;

  async function manejarGuardar(e: React.FormEvent) {
    e.preventDefault();
    setGuardando(true);
    setError(null);
    try {
      const actualizada = await clienteAPI.actualizarBaseOperativa({
        direccion,
        latitud,
        longitud,
      });
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("bienestar:base-operativa-actualizada"));
      }
      alGuardar?.(actualizada);
      alCerrar();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar");
    } finally {
      setGuardando(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 backdrop-blur-sm p-4">
      <div className="max-h-[90dvh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-slate-100/80 p-1.5 ring-1 ring-slate-200/90 shadow-xl">
        <div className="rounded-[14px] bg-white p-4 sm:p-6">
          <div className="flex items-start justify-between mb-4">
            <div className="flex items-center gap-2.5">
              <div className="h-9 w-9 rounded-xl bg-[#1B3B6F]/10 text-[#1B3B6F] flex items-center justify-center">
                <MapPin className="h-4 w-4" strokeWidth={1.5} />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Base Operativa de Partida
                </h2>
                <p className="text-xs text-slate-500">
                  Hacé clic en el mapa o ajustá la dirección desde donde sale el móvil.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={alCerrar}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors"
            >
              <X className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>

          <form onSubmit={manejarGuardar} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Dirección o referencia de salida
              </label>
              <input
                type="text"
                required
                value={direccion}
                onChange={(e) => setDireccion(e.target.value)}
                placeholder="Ej. Base Bienestar Animal - Av. Armenia 2400"
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-base text-slate-900 focus:border-[#1B3B6F] focus:bg-white focus:outline-none sm:text-sm"
              />
            </div>

            <MapaSelectorBase
              latitud={latitud}
              longitud={longitud}
              alSeleccionar={(lat, lng) => {
                setLatitud(lat);
                setLongitud(lng);
              }}
            />

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Latitud
                </label>
                <input
                  type="number"
                  step="0.000001"
                  value={latitud}
                  onChange={(e) => setLatitud(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-base numeros-tabulares text-slate-800 sm:text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Longitud
                </label>
                <input
                  type="number"
                  step="0.000001"
                  value={longitud}
                  onChange={(e) => setLongitud(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-base numeros-tabulares text-slate-800 sm:text-xs"
                />
              </div>
            </div>

            {error && (
              <p className="text-xs text-[#BE123C] bg-rose-50 px-3 py-2 rounded-lg">
                {error}
              </p>
            )}

            <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-end">
              <button
                type="button"
                onClick={alCerrar}
                className="rounded-xl px-4 py-2 text-xs font-medium text-slate-600 transition-[transform,background-color] duration-150 ease-out hover:bg-slate-100 active:scale-[0.97]"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={guardando}
                className="rounded-xl bg-[#1B3B6F] px-4 py-2 text-xs font-semibold text-white transition-[transform,background-color] duration-150 ease-out hover:bg-[#152E58] active:scale-[0.97] disabled:opacity-50"
              >
                {guardando ? "Guardando..." : "Guardar Base Operativa"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
