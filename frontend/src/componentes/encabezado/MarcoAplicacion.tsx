"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { BarraNavegacionEjecutiva } from "./BarraNavegacionEjecutiva";

export function MarcoAplicacion({ children }: { children: ReactNode }) {
  const ruta = usePathname();
  if (ruta.startsWith("/acceso")) {
    return <>{children}</>;
  }
  return <BarraNavegacionEjecutiva>{children}</BarraNavegacionEjecutiva>;
}
