"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  ClipboardList,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  MessageSquare,
} from "lucide-react";
import { clienteAPI, guardarClaveEquipo } from "@/lib/cliente_api";

const CLAVE_DEMO =
  process.env.NEXT_PUBLIC_CLAVE_DEMO?.trim() || "bienestar1429";
const MOSTRAR_BANDA_DEMO =
  process.env.NEXT_PUBLIC_MODO_DEMO === "true" ||
  process.env.NODE_ENV !== "production";

const MODULOS_OPERATIVOS = [
  {
    icono: BarChart3,
    titulo: "Dashboard Ejecutivo",
    descripcion:
      "Evolución de reclamos, métricas de envío al SAC y control operativo.",
  },
  {
    icono: ClipboardList,
    titulo: "Casos y Recepción SAC",
    descripcion:
      "Importación de planillas, control de estados, envíos e historial SAC.",
  },
  {
    icono: MessageSquare,
    titulo: "Asistente Max en Terreno",
    descripcion:
      "Rutas por cercanía, notas de voz y cierres guiados por WhatsApp.",
  },
] as const;

export default function PaginaAccesoEquipo() {
  const router = useRouter();
  const inputClaveRef = useRef<HTMLInputElement>(null);
  const botonIngresarRef = useRef<HTMLButtonElement>(null);

  const [clave, setClave] = useState("");
  const [mostrarClave, setMostrarClave] = useState(false);
  const [bloqMayus, setBloqMayus] = useState(false);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function actualizarEstadoMayus(e: React.KeyboardEvent<HTMLInputElement>) {
    setBloqMayus(e.getModifierState("CapsLock"));
  }

  function cargarClaveDemo() {
    setClave(CLAVE_DEMO);
    setError(null);
    botonIngresarRef.current?.focus();
  }

  async function manejarIngreso(e: React.FormEvent) {
    e.preventDefault();
    const claveLimpia = clave.trim();
    if (!claveLimpia) {
      setError("Ingresá la clave operativa del equipo antes de continuar.");
      inputClaveRef.current?.focus();
      return;
    }

    setCargando(true);
    setError(null);
    try {
      const resp = await clienteAPI.verificarAcceso(claveLimpia);
      if (resp.autorizado) {
        guardarClaveEquipo(claveLimpia);
        clienteAPI.precargarVistasPrincipales();
        router.push("/");
      }
    } catch (err) {
      const textoCrudo = err instanceof Error ? err.message.trim() : "";
      const esErrorRed =
        err instanceof TypeError ||
        /failed to fetch|load failed|networkerror/i.test(textoCrudo);
      const mensaje = esErrorRed
        ? "No se pudo conectar con el servidor. Verificá que el backend esté activo e intentá nuevamente."
        : textoCrudo ||
          "No pudimos validar la clave. Verificá los caracteres e intentá nuevamente.";
      setError(mensaje);
      inputClaveRef.current?.focus();
    } finally {
      setCargando(false);
    }
  }

  return (
    <div className="min-h-[100dvh] bg-[#F6F8FB] lg:grid lg:grid-cols-[minmax(0,1.12fr)_minmax(0,0.95fr)]">
      <a
        href="#clave-operativa"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-[#0F2342] focus:px-4 focus:py-2 focus:text-xs focus:font-semibold focus:text-white focus:outline-none focus:ring-2 focus:ring-white"
      >
        Ir al acceso del equipo
      </a>

      {/* Panel izquierdo institucional (escritorio) */}
      <aside
        aria-label="Información del sistema"
        className="relative hidden overflow-hidden bg-[#0B1B34] text-white lg:flex lg:flex-col lg:justify-between lg:px-10 lg:py-7 xl:px-14 xl:py-9"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_16%_14%,rgba(22,58,112,0.62),transparent_55%),radial-gradient(circle_at_88%_88%,rgba(4,120,87,0.16),transparent_48%)]"
        />
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.06]"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <pattern
              id="reticula-territorial"
              width="48"
              height="48"
              patternUnits="userSpaceOnUse"
            >
              <path
                d="M 48 0 L 0 0 0 48"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="1"
              />
              <circle cx="0" cy="0" r="1.5" fill="#FFFFFF" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#reticula-territorial)" />
        </svg>

        <header className="relative flex items-center gap-3.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-sm font-extrabold tracking-tight text-[#0F2342] shadow-xs ring-1 ring-white/20">
            BA
          </div>
          <div>
            <p className="text-[15px] font-bold tracking-tight text-white">
              Bienestar Animal
            </p>
            <p className="text-xs text-slate-300">
              Centro Operativo Municipal · Corrientes
            </p>
          </div>
        </header>

        <div className="relative max-w-[500px] py-4">
          <p className="text-[1.7rem] font-bold leading-[1.12] tracking-[-0.03em] text-white [text-wrap:balance] xl:text-[2.1rem]">
            Despacho territorial, rutas óptimas y seguimiento en tiempo real.
          </p>
          <p className="mt-2.5 max-w-[44ch] text-[13px] leading-relaxed text-slate-300">
            Un solo entorno para priorizar reclamos del SAC, coordinar recorridos
            por barrio y registrar cierres desde el móvil.
          </p>

          {/* Artefacto focal Double-Bezel oscuro */}
          <div className="mt-5 rounded-[1.25rem] bg-white/[0.045] p-1 ring-1 ring-white/10">
            <div className="divide-y divide-white/[0.07] rounded-[calc(1.25rem-0.25rem)] bg-[#0F2342]/90 px-4 py-0.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]">
              {MODULOS_OPERATIVOS.map((modulo) => {
                const Icono = modulo.icono;
                return (
                  <div key={modulo.titulo} className="flex items-start gap-3 py-2.5">
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/[0.08] text-slate-200 ring-1 ring-white/10">
                      <Icono className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-[13px] font-semibold text-white">
                        {modulo.titulo}
                      </p>
                      <p className="mt-0.5 text-xs leading-relaxed text-slate-300">
                        {modulo.descripcion}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        <div className="relative flex items-center justify-between gap-4 border-t border-white/10 pt-3.5 text-xs text-slate-300">
          <span className="inline-flex items-center gap-2">
            <span
              aria-hidden="true"
              className="h-2 w-2 rounded-full bg-emerald-400"
            />
            Acceso restringido al equipo operativo
          </span>
          <span className="font-mono text-[11px] text-slate-300">
            SAC · Móvil Único
          </span>
        </div>
      </aside>

      {/* Panel derecho de autenticación */}
      <main
        id="contenido-principal"
        className="flex min-h-[100dvh] flex-col justify-between bg-[#F6F8FB] px-5 py-6 sm:px-8 lg:min-h-0 lg:px-12 lg:py-6 xl:px-16 xl:py-8"
      >
        {/* Cabecera móvil */}
        <div className="flex items-center gap-3 lg:hidden">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0F2342] text-xs font-extrabold tracking-tight text-white">
            BA
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-[#0F172A]">
              Bienestar Animal
            </p>
            <p className="text-xs text-slate-600">Centro Operativo</p>
          </div>
        </div>

        {/* Barra superior sutil escritorio */}
        <div className="hidden items-center justify-between text-xs text-slate-600 lg:flex">
          <span className="font-medium">Acceso de equipo</span>
          <span>Corrientes · Operación territorial</span>
        </div>

        {/* Bloque central del formulario */}
        <div className="mx-auto my-auto w-full max-w-[410px] py-4 lg:py-1">
          <div className="acceso-aparecer">
            <h1 className="text-xl font-bold tracking-[-0.025em] text-[#0F172A] [text-wrap:balance] sm:text-[1.45rem]">
              Ingresá al centro operativo
            </h1>
            <p className="mt-1 text-[13px] leading-relaxed text-slate-600">
              Introducí la clave del equipo para abrir el tablero, los reclamos
              y el canal de Max.
            </p>
          </div>

          {/* Marco Double-Bezel claro */}
          <div className="acceso-aparecer-2 mt-4 rounded-[1.35rem] bg-[#E6ECF4]/75 p-1.5 ring-1 ring-[#0F2342]/[0.06]">
            <div className="rounded-[calc(1.35rem-0.375rem)] bg-white p-5 shadow-[0_14px_34px_-16px_rgba(15,35,66,0.14),0_1px_2px_rgba(15,35,66,0.05)]">
              <form onSubmit={manejarIngreso} noValidate className="space-y-3.5">
                <div>
                  <div className="mb-2 flex min-h-[22px] items-center justify-between gap-2">
                    <label
                      htmlFor="clave-operativa"
                      className="text-[13px] font-semibold text-slate-800"
                    >
                      Clave operativa
                    </label>
                    {bloqMayus && (
                      <span
                        role="status"
                        className="inline-flex items-center rounded-md bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-[#92400E] ring-1 ring-amber-200"
                      >
                        Bloq Mayús activo
                      </span>
                    )}
                  </div>

                  <div className="relative">
                    <KeyRound
                      aria-hidden="true"
                      strokeWidth={1.6}
                      className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500"
                    />
                    <input
                      ref={inputClaveRef}
                      id="clave-operativa"
                      name="clave_acceso"
                      type={mostrarClave ? "text" : "password"}
                      autoComplete="current-password"
                      autoFocus
                      required
                      value={clave}
                      aria-invalid={Boolean(error)}
                      aria-describedby={error ? "error-clave" : "ayuda-clave"}
                      onKeyDown={actualizarEstadoMayus}
                      onKeyUp={actualizarEstadoMayus}
                      onChange={(e) => {
                        setClave(e.target.value);
                        if (error) setError(null);
                      }}
                      placeholder="Ingresá tu clave operativa"
                      className={`h-11 w-full rounded-xl border bg-[#F8FAFC] pl-10 pr-12 font-mono text-sm text-[#0F172A] placeholder:font-sans placeholder:text-slate-500 transition-[border-color,background-color,box-shadow] duration-150 focus:bg-white focus:outline-none focus:ring-2 ${
                        error
                          ? "border-[#BE123C] focus:border-[#BE123C] focus:ring-[#BE123C]/20"
                          : "border-slate-300 focus:border-[#163A70] focus:ring-[#163A70]/20"
                      }`}
                    />
                    <button
                      type="button"
                      onClick={() => setMostrarClave((prev) => !prev)}
                      aria-label={
                        mostrarClave
                          ? "Ocultar clave operativa"
                          : "Mostrar clave operativa"
                      }
                      aria-pressed={mostrarClave}
                      className="absolute right-1 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-lg text-slate-600 transition-colors duration-150 hover:bg-slate-200/70 hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#163A70]"
                    >
                      {mostrarClave ? (
                        <EyeOff className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
                      ) : (
                        <Eye className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
                      )}
                    </button>
                  </div>

                  {/* Ranura unificada de feedback para evitar saltos verticales y barra al mostrar errores */}
                  <div className="mt-2 flex min-h-[38px] items-center">
                    {error ? (
                      <div
                        id="error-clave"
                        role="alert"
                        aria-live="assertive"
                        className="acceso-alerta flex w-full items-center gap-2 rounded-lg bg-rose-50 px-3 py-2 text-xs font-medium leading-snug text-[#9F1239] ring-1 ring-rose-200"
                      >
                        <AlertCircle
                          className="h-3.5 w-3.5 shrink-0 text-[#BE123C]"
                          strokeWidth={1.75}
                          aria-hidden="true"
                        />
                        <span>{error}</span>
                      </div>
                    ) : (
                      <p
                        id="ayuda-clave"
                        className="text-xs leading-snug text-slate-600"
                      >
                        Clave asignada al equipo de recepción y coordinación en campo.
                      </p>
                    )}
                  </div>
                </div>

                <button
                  ref={botonIngresarRef}
                  type="submit"
                  disabled={cargando}
                  aria-busy={cargando}
                  className="acceso-btn-primario flex w-full items-center justify-between rounded-full bg-[#0F2342] py-2.5 pl-5 pr-2.5 text-[13px] font-semibold text-white transition-[background-color,transform,box-shadow] duration-200 ease-[cubic-bezier(0.23,1,0.32,1)] hover:bg-[#163A70] active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#163A70] focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-65"
                >
                  <span>
                    {cargando
                      ? "Verificando acceso..."
                      : "Ingresar al Centro Operativo"}
                  </span>
                  <span
                    aria-hidden="true"
                    className="acceso-btn-icono flex h-8 w-8 items-center justify-center rounded-full bg-white/15"
                  >
                    {cargando ? (
                      <Loader2 className="h-4 w-4 animate-spin" strokeWidth={1.75} />
                    ) : (
                      <ArrowRight className="h-4 w-4" strokeWidth={1.75} />
                    )}
                  </span>
                </button>
              </form>
            </div>
          </div>

          {/* Banda discreta de entorno de demostración (oculta en producción real) */}
          {MOSTRAR_BANDA_DEMO && (
            <div className="acceso-aparecer-3 mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200/90 bg-white/90 px-3.5 py-2">
              <div className="min-w-0">
                <p className="text-xs font-medium text-slate-600">
                  Entorno de demostración
                </p>
                <p className="mt-0.5 text-xs text-slate-700">
                  Clave:{" "}
                  <code className="font-mono font-semibold text-[#0F172A]">
                    {CLAVE_DEMO}
                  </code>
                </p>
              </div>
              <button
                type="button"
                onClick={cargarClaveDemo}
                className="min-h-[36px] shrink-0 rounded-lg border border-slate-300 bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#0F2342] transition-[background-color,border-color,transform] duration-150 ease-[cubic-bezier(0.23,1,0.32,1)] hover:border-slate-400 hover:bg-white active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#163A70]"
              >
                Usar clave demo
              </button>
            </div>
          )}
        </div>

        <footer className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/80 pt-3 text-[11px] text-slate-600 lg:mt-0">
          <span>Bienestar Animal · Uso interno</span>
          <span>Sesión temporal en este navegador</span>
        </footer>
      </main>
    </div>
  );
}
