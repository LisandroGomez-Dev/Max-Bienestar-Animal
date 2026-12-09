import type { Metadata } from "next";
import { JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import { MarcoAplicacion } from "@/componentes/encabezado/MarcoAplicacion";
import "./globals.css";

const plusJakartaSans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-jakarta",
  weight: ["400", "500", "600", "700"],
});

const jetBrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains",
  weight: ["400", "500", "600"],
});

export const metadata: Metadata = {
  title: "Bienestar Animal · Centro Operativo y Métricas",
  description:
    "Sistema ejecutivo de gestión de reclamos, rutas inteligentes y seguimiento de equipo en campo.",
};

function obtenerOrigenApi(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (!raw) return "";
  try {
    return new URL(raw).origin;
  } catch {
    return "";
  }
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const apiOrigin = obtenerOrigenApi();
  return (
    <html
      lang="es"
      className={`${plusJakartaSans.variable} ${jetBrainsMono.variable}`}
    >
      {apiOrigin ? (
        <head>
          <link rel="preconnect" href={apiOrigin} crossOrigin="anonymous" />
          <link rel="dns-prefetch" href={apiOrigin} />
        </head>
      ) : null}
      <body className="min-h-[100dvh] bg-[#EEF2F6] text-[#0F172A] antialiased">
        <MarcoAplicacion>{children}</MarcoAplicacion>
      </body>
    </html>
  );
}
