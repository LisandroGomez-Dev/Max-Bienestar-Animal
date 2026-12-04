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

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="es"
      className={`${plusJakartaSans.variable} ${jetBrainsMono.variable}`}
    >
      <body className="min-h-[100dvh] bg-[#EEF2F6] text-[#0F172A] antialiased">
        <MarcoAplicacion>{children}</MarcoAplicacion>
      </body>
    </html>
  );
}
