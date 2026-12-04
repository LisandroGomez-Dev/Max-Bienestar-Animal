"use client";

import { AlertTriangle } from "lucide-react";

export function TarjetaServicioSuspendido({ detalle }: { detalle: string }) {
  return (
    <div className="mx-auto my-12 max-w-lg rounded-2xl bg-rose-50/70 p-1.5 ring-1 ring-rose-200">
      <div className="rounded-[14px] bg-white p-6 text-center">
        <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-rose-50 text-[#BE123C]">
          <AlertTriangle className="h-5 w-5" strokeWidth={1.5} />
        </div>
        <h2 className="text-base font-semibold text-slate-900">
          Servicio Temporalmente Suspendido
        </h2>
        <p className="mt-2 text-sm text-slate-700">{detalle}</p>
        <p className="mt-3 text-xs font-medium text-slate-600">
          Contactá al administrador del servicio SaaS para regularizar la suscripción.
        </p>
      </div>
    </div>
  );
}
