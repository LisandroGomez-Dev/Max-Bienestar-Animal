"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import {
  BarChart3,
  ClipboardList,
  Inbox,
  LogOut,
  MapPin,
  Menu,
  MessageSquare,
  X,
} from "lucide-react";
import { limpiarClaveEquipo } from "@/lib/cliente_api";
import { ModalBaseOperativa } from "@/componentes/base_operativa/ModalBaseOperativa";

const ENLACES_NAV = [
  { href: "/", etiqueta: "Dashboard", icono: BarChart3 },
  { href: "/casos", etiqueta: "Casos", icono: ClipboardList },
  { href: "/recepcion", etiqueta: "Recepción", icono: Inbox },
  { href: "/simulador", etiqueta: "Simulador WhatsApp", icono: MessageSquare },
];

export function BarraNavegacionEjecutiva({
  alCambiarBaseOperativa,
  children,
}: {
  alCambiarBaseOperativa?: () => void;
  children?: ReactNode;
}) {
  const rutaActual = usePathname();
  const router = useRouter();
  const [modalBaseAbierto, setModalBaseAbierto] = useState(false);
  const [menuMovilAbierto, setMenuMovilAbierto] = useState(false);

  function cerrarSesion() {
    limpiarClaveEquipo();
    router.push("/acceso");
  }

  const contenidoSidebar = (
    <div className="flex h-full flex-col bg-[#0F2342] text-white">
      {/* Encabezado de marca */}
      <div className="flex items-center justify-between border-b border-white/10 px-5 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-sm font-extrabold text-[#0F2342] shadow-xs">
            BA
          </div>
          <div className="min-w-0">
            <h1 className="truncate text-sm font-bold tracking-tight text-white">
              Bienestar Animal
            </h1>
            <p className="truncate text-xs text-slate-300">
              Centro Operativo · SAC
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMenuMovilAbierto(false)}
          aria-label="Cerrar menú"
          className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white lg:hidden"
        >
          <X className="h-5 w-5" strokeWidth={1.75} />
        </button>
      </div>

      {/* Navegacion principal vertical */}
      <nav className="flex-1 space-y-1.5 px-3 py-5">
        <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-300/80">
          Menú operativo
        </p>
        {ENLACES_NAV.map((item) => {
          const activo =
            item.href === "/"
              ? rutaActual === "/"
              : rutaActual.startsWith(item.href);
          const Icono = item.icono;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMenuMovilAbierto(false)}
              className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-[13px] transition-[background-color,color,transform] duration-150 ease-out active:scale-[0.98] ${
                activo
                  ? "bg-white font-semibold text-[#0F2342] shadow-sm"
                  : "font-medium text-slate-200 hover:bg-white/10 hover:text-white"
              }`}
            >
              <Icono
                className={`h-4 w-4 shrink-0 ${
                  activo ? "text-[#163A70]" : "text-slate-300"
                }`}
                strokeWidth={1.75}
              />
              <span className="truncate">{item.etiqueta}</span>
            </Link>
          );
        })}
      </nav>

      {/* Acciones inferiores */}
      <div className="space-y-2 border-t border-white/10 p-3">
        <button
          type="button"
          onClick={() => {
            setMenuMovilAbierto(false);
            setModalBaseAbierto(true);
          }}
          className="flex w-full items-center gap-2.5 rounded-xl bg-white/10 px-3.5 py-2.5 text-xs font-semibold text-white ring-1 ring-white/15 transition-colors hover:bg-white/20"
        >
          <MapPin className="h-4 w-4 shrink-0 text-emerald-300" strokeWidth={1.75} />
          <span>Base Operativa</span>
        </button>
        <button
          type="button"
          onClick={cerrarSesion}
          className="flex w-full items-center gap-2.5 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-300 transition-colors hover:bg-rose-500/20 hover:text-rose-100"
        >
          <LogOut className="h-4 w-4 shrink-0" strokeWidth={1.75} />
          <span>Cerrar sesión</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-[100dvh] bg-[#EEF2F6] lg:flex">
      {/* Barra superior compacta solo en movil */}
      <header className="sticky top-0 z-30 flex items-center justify-between bg-[#0F2342] px-4 py-3 text-white shadow-sm lg:hidden">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-xs font-extrabold text-[#0F2342]">
            BA
          </div>
          <span className="text-sm font-bold tracking-tight">Bienestar Animal</span>
        </div>
        <button
          type="button"
          onClick={() => setMenuMovilAbierto(true)}
          aria-label="Abrir menú"
          className="inline-flex items-center gap-1.5 rounded-lg bg-white/10 px-3 py-1.5 text-xs font-semibold text-white ring-1 ring-white/15 transition-[transform,background-color] duration-150 ease-out hover:bg-white/20 active:scale-95"
        >
          <Menu className="h-4 w-4" strokeWidth={1.75} />
          <span>Menú</span>
        </button>
      </header>

      {/* Drawer movil */}
      {menuMovilAbierto && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            onClick={() => setMenuMovilAbierto(false)}
          />
          <aside className="relative z-50 h-full w-64 shrink-0 shadow-2xl">
            {contenidoSidebar}
          </aside>
        </div>
      )}

      {/* Sidebar fijo izquierda en escritorio */}
      <aside className="hidden lg:sticky lg:top-0 lg:block lg:h-[100dvh] lg:w-64 lg:shrink-0 lg:shadow-lg">
        {contenidoSidebar}
      </aside>

      {/* Area de contenido principal */}
      {children ? (
        <main className="min-w-0 flex-1 px-3 py-4 sm:px-6 sm:py-6 lg:px-8">
          <div className="mx-auto max-w-[1360px]">{children}</div>
        </main>
      ) : null}

      <ModalBaseOperativa
        abierto={modalBaseAbierto}
        alCerrar={() => setModalBaseAbierto(false)}
        alGuardar={() => alCambiarBaseOperativa?.()}
      />
    </div>
  );
}
