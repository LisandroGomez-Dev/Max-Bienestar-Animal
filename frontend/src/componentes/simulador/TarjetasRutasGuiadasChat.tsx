"use client";

import {
  AlertCircle,
  Compass,
  FolderKanban,
  MapPin,
  Navigation,
  Sparkles,
  Tag,
} from "lucide-react";
import type {
  DatosInteractivosSelectorBarrios,
  DatosInteractivosSelectorCategorias,
  DatosInteractivosSelectorModoRuta,
  DatosInteractivosSelectorUrgenciasModo,
} from "@/lib/tipos_dominio";

export function TarjetaSelectorModoRutaChat({
  datos,
  deshabilitado,
  esTarjetaActiva = true,
  alElegirModo,
}: {
  datos: DatosInteractivosSelectorModoRuta;
  deshabilitado: boolean;
  esTarjetaActiva?: boolean;
  alElegirModo: (comando: string) => void;
}) {
  const bloqueado = deshabilitado || !esTarjetaActiva;
  const recomendacion = datos.recomendacion_diaria;

  const opciones = [
    {
      etiqueta: "Por barrio",
      subtitulo: `${datos.cantidad_barrios} barrios · Resuelve más casos juntos`,
      comando: "Ruta por barrio",
      recomendado: !recomendacion,
      icono: MapPin,
      urgente: false,
    },
    {
      etiqueta: "Ruta general",
      subtitulo: "Corredor óptimo en toda la ciudad",
      comando: "Ruta general",
      recomendado: false,
      icono: Navigation,
      urgente: false,
    },
    {
      etiqueta: "Por categoría",
      subtitulo: `${datos.cantidad_categorias} categorías · Luego elige barrio`,
      comando: "Por categoría",
      recomendado: false,
      icono: Tag,
      urgente: false,
    },
    {
      etiqueta: "Solo urgencias",
      subtitulo: `${datos.total_urgentes} casos de respuesta inmediata`,
      comando: "Solo urgencias",
      recomendado: false,
      icono: AlertCircle,
      urgente: true,
    },
  ];

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[11px] font-bold text-white">
            <Compass className="h-3 w-3" strokeWidth={1.75} />
            Planificar ruta del día
          </span>
          <span className="font-mono text-[11px] font-bold text-[#163A70] numeros-tabulares">
            {datos.total_pendientes} pendientes · {datos.total_urgentes} urgentes
          </span>
        </div>
        <p className="mt-1.5 text-xs font-medium text-slate-800">
          ¿Cómo prefiere organizar el recorrido de hoy (tope 8 paradas)?
        </p>
      </div>

      {recomendacion && (
        <div className="rounded-xl border border-[#163A70]/35 bg-[#EFF4FB]/70 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[10px] font-bold text-white">
              <Sparkles className="h-2.5 w-2.5" />
              Sugerencia de Max para hoy
            </span>
            {recomendacion.total_en_proceso > 0 && (
              <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-[#B45309]">
                {recomendacion.total_en_proceso} en proceso
              </span>
            )}
          </div>
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-800">
            {recomendacion.motivo_corto}
          </p>
          <button
            type="button"
            disabled={bloqueado}
            onClick={() => alElegirModo(recomendacion.comando_directo)}
            className="mt-2.5 flex w-full flex-wrap items-center justify-between gap-2 rounded-lg bg-[#0F2342] px-3.5 py-2.5 text-left text-xs font-bold text-white transition-colors hover:bg-[#163A70] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
              Armar recomendada: {recomendacion.barrio_nombre}
            </span>
            <span className="font-mono text-[11px] font-semibold text-slate-200 numeros-tabulares">
              {recomendacion.total_casos} casos · {recomendacion.urgentes} urgentes ·{" "}
              {recomendacion.distancia_km} km
            </span>
          </button>
          {recomendacion.alertas_sla_externas &&
            recomendacion.alertas_sla_externas.length > 0 && (
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50/90 px-2.5 py-1.5">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#9F1239]">
                  <AlertCircle className="h-3.5 w-3.5 shrink-0 text-[#BE123C]" strokeWidth={2} />
                  <span>
                    {recomendacion.alertas_sla_externas.length} urgencia(s) por vencer SLA 24h en otra zona (ej.{" "}
                    <strong className="font-mono">
                      {recomendacion.alertas_sla_externas[0].numero_contacto_sac}
                    </strong>{" "}
                    · {recomendacion.alertas_sla_externas[0].barrio_nombre})
                  </span>
                </span>
                <button
                  type="button"
                  disabled={bloqueado}
                  onClick={() => alElegirModo("Solo urgencias")}
                  className="rounded-md bg-white px-2 py-0.5 text-[10px] font-bold text-[#BE123C] ring-1 ring-rose-300 hover:bg-rose-100 disabled:opacity-50"
                >
                  Ver urgencias
                </button>
              </div>
            )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {opciones.map((op) => {
          const Icono = op.icono;
          return (
            <button
              key={op.etiqueta}
              type="button"
              disabled={bloqueado || (op.urgente && datos.total_urgentes === 0)}
              onClick={() => alElegirModo(op.comando)}
              className={`group flex flex-col items-start rounded-xl border p-3 text-left transition-all disabled:cursor-not-allowed disabled:opacity-45 ${
                op.recomendado
                  ? "border-[#163A70] bg-[#EFF4FB]/70 hover:bg-[#EFF4FB]"
                  : op.urgente
                  ? "border-rose-200 bg-rose-50/50 hover:border-[#BE123C] hover:bg-rose-50"
                  : "border-slate-200 bg-[#F8FAFC] hover:border-[#163A70] hover:bg-white"
              }`}
            >
              <div className="flex w-full items-center justify-between gap-1.5">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-900">
                  <Icono
                    className={`h-3.5 w-3.5 ${
                      op.urgente ? "text-[#BE123C]" : "text-[#163A70]"
                    }`}
                    strokeWidth={1.9}
                  />
                  {op.etiqueta}
                </span>
                {op.recomendado && (
                  <span className="inline-flex items-center gap-0.5 rounded-full bg-[#0F2342] px-2 py-0.5 text-[10px] font-bold text-white">
                    <Sparkles className="h-2.5 w-2.5" />
                    Recomendado
                  </span>
                )}
              </div>
              <p className="mt-1 text-[11px] font-medium text-slate-600">
                {op.subtitulo}
              </p>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function TarjetaSelectorBarriosChat({
  datos,
  deshabilitado,
  esTarjetaActiva = true,
  alElegirBarrio,
}: {
  datos: DatosInteractivosSelectorBarrios;
  deshabilitado: boolean;
  esTarjetaActiva?: boolean;
  alElegirBarrio: (barrioNombre: string) => void;
}) {
  const bloqueado = deshabilitado || !esTarjetaActiva;
  const tituloContexto = datos.solo_urgentes
    ? datos.categoria_nombre
      ? `Urgencias · ${datos.categoria_nombre}`
      : "Urgencias por barrio"
    : datos.categoria_nombre
    ? `Barrios · ${datos.categoria_nombre}`
    : "Barrios por volumen de casos";

  const rec = datos.recomendado_destacado;

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[11px] font-bold text-white">
            <MapPin className="h-3 w-3" strokeWidth={1.75} />
            {tituloContexto}
          </span>
          <span className="font-mono text-[11px] font-bold text-[#163A70]">
            {datos.total_casos_filtro !== undefined
              ? `${datos.total_casos_filtro} casos · ${datos.barrios.length} barrio(s)`
              : `${datos.barrios.length} barrio(s)`}
          </span>
        </div>
        {!rec && (
          <p className="mt-1.5 text-xs font-medium leading-relaxed text-slate-800">
            {datos.recomendacion_texto}
          </p>
        )}
      </div>

      {rec && (
        <div className="rounded-xl border border-[#163A70]/35 bg-[#EFF4FB]/70 p-3">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[10px] font-bold text-white">
            <Sparkles className="h-2.5 w-2.5" />
            Sugerencia de Max para este filtro
          </span>
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-800">
            {rec.motivo_corto}
          </p>
          <button
            type="button"
            disabled={bloqueado}
            onClick={() => alElegirBarrio(rec.comando_directo)}
            className="mt-2.5 flex w-full flex-wrap items-center justify-between gap-2 rounded-lg bg-[#0F2342] px-3.5 py-2.5 text-left text-xs font-bold text-white transition-colors hover:bg-[#163A70] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
              {rec.etiqueta_boton}
            </span>
            <span className="font-mono text-[11px] font-semibold text-slate-200 numeros-tabulares">
              {rec.total_casos} casos · {rec.urgentes} urgentes · ~{rec.distancia_km} km
            </span>
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {datos.barrios.map((b) => (
          <button
            key={b.barrio_id}
            type="button"
            disabled={bloqueado}
            onClick={() => alElegirBarrio(b.comando_directo || `Barrio: ${b.barrio_nombre}`)}
            className={`flex flex-col items-start rounded-xl border p-2.5 text-left transition-colors disabled:opacity-50 ${
              b.recomendado
                ? "border-[#163A70] bg-[#EFF4FB]/70 hover:bg-[#EFF4FB]"
                : "border-slate-200 bg-[#F8FAFC] hover:border-[#163A70] hover:bg-white"
            }`}
          >
            <div className="flex w-full items-center justify-between gap-1.5">
              <span className="truncate text-xs font-bold text-slate-900">
                {b.barrio_nombre}
              </span>
              {b.recomendado && (
                <span className="inline-flex shrink-0 items-center gap-0.5 rounded-full bg-[#047857] px-2 py-0.5 text-[10px] font-bold text-white">
                  <Sparkles className="h-2.5 w-2.5" />
                  Óptimo
                </span>
              )}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-700">
              <span className="font-bold text-[#163A70]">{b.total_casos} casos</span>
              {b.urgentes > 0 && (
                <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-[#BE123C]">
                  {b.urgentes} urg.
                </span>
              )}
              <span className="text-[10px] text-slate-500">
                ~{b.distancia_desde_base_km} km
              </span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

export function TarjetaSelectorCategoriasChat({
  datos,
  deshabilitado,
  esTarjetaActiva = true,
  alElegirCategoria,
}: {
  datos: DatosInteractivosSelectorCategorias;
  deshabilitado: boolean;
  esTarjetaActiva?: boolean;
  alElegirCategoria: (comandoCategoria: string) => void;
}) {
  const bloqueado = deshabilitado || !esTarjetaActiva;
  const rec = datos.recomendado_destacado;
  const tituloCat = datos.solo_urgentes
    ? datos.barrio_nombre
      ? `Urgencias · ${datos.barrio_nombre}`
      : "Urgencias por categoría"
    : datos.barrio_nombre
    ? `Categorías · ${datos.barrio_nombre}`
    : "Elegir categoría";

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[11px] font-bold text-white">
            <FolderKanban className="h-3 w-3" strokeWidth={1.75} />
            {tituloCat}
          </span>
          <span className="font-mono text-[11px] font-bold text-[#163A70]">
            {datos.total_casos_filtro !== undefined
              ? `${datos.total_casos_filtro} casos · ${datos.categorias.length} categoría(s)`
              : `${datos.categorias.length} categoría(s)`}
          </span>
        </div>
        {!rec && (
          <p className="mt-1.5 text-xs font-medium leading-relaxed text-slate-800">
            {datos.recomendacion_texto}
          </p>
        )}
      </div>

      {rec && (
        <div className="rounded-xl border border-[#163A70]/35 bg-[#EFF4FB]/70 p-3">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[10px] font-bold text-white">
            <Sparkles className="h-2.5 w-2.5" />
            Sugerencia de Max para este filtro
          </span>
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-800">
            {rec.motivo_corto}
          </p>
          <button
            type="button"
            disabled={bloqueado}
            onClick={() => alElegirCategoria(rec.comando_directo)}
            className="mt-2.5 flex w-full flex-wrap items-center justify-between gap-2 rounded-lg bg-[#0F2342] px-3.5 py-2.5 text-left text-xs font-bold text-white transition-colors hover:bg-[#163A70] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-45"
          >
            <span className="inline-flex items-center gap-1.5">
              <FolderKanban className="h-3.5 w-3.5" strokeWidth={2} />
              {rec.etiqueta_boton}
            </span>
            <span className="font-mono text-[11px] font-semibold text-slate-200 numeros-tabulares">
              {rec.total_casos} casos · {rec.urgentes} urgentes
            </span>
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {datos.categorias.map((c) => (
          <button
            key={c.categoria_id}
            type="button"
            disabled={bloqueado}
            onClick={() => alElegirCategoria(c.comando_directo || `Categoría: ${c.categoria_nombre}`)}
            className={`flex flex-col items-start rounded-xl border p-2.5 text-left transition-colors disabled:opacity-50 ${
              c.recomendado
                ? "border-[#163A70] bg-[#EFF4FB]/70 hover:bg-[#EFF4FB]"
                : "border-slate-200 bg-[#F8FAFC] hover:border-[#163A70] hover:bg-white"
            }`}
          >
            <div className="flex w-full items-center justify-between gap-1.5">
              <span className="truncate text-xs font-bold text-slate-900">
                {c.categoria_nombre}
              </span>
              {c.recomendado && (
                <span className="inline-flex shrink-0 items-center gap-0.5 rounded-full bg-[#047857] px-2 py-0.5 text-[10px] font-bold text-white">
                  <Sparkles className="h-2.5 w-2.5" />
                  Óptimo
                </span>
              )}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-700">
              <span className="font-bold text-[#163A70]">{c.total_casos} casos</span>
              {c.urgentes > 0 && (
                <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-[#BE123C]">
                  {c.urgentes} urg.
                </span>
              )}
              <span className="text-[10px] text-slate-500">
                en {c.cantidad_barrios} barrio(s)
              </span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

export function TarjetaSelectorUrgenciasModoChat({
  datos,
  deshabilitado,
  esTarjetaActiva = true,
  alElegirModoUrgencias,
}: {
  datos: DatosInteractivosSelectorUrgenciasModo;
  deshabilitado: boolean;
  esTarjetaActiva?: boolean;
  alElegirModoUrgencias: (comando: string) => void;
}) {
  const bloqueado = deshabilitado || !esTarjetaActiva;
  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#BE123C] px-2.5 py-0.5 text-[11px] font-bold text-white">
            <AlertCircle className="h-3 w-3" strokeWidth={2} />
            Solo Urgencias
          </span>
          <span className="font-mono text-[11px] font-bold text-[#BE123C]">
            {datos.total_urgentes} casos de Rta. Inmediata
          </span>
        </div>
        <p className="mt-1.5 text-xs font-medium text-slate-800">
          ¿Cómo prefiere agrupar las urgencias para cubrir la mayor cantidad posible hoy?
        </p>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <button
          type="button"
          disabled={bloqueado}
          onClick={() => alElegirModoUrgencias("Urgencias por barrio")}
          className="flex flex-col items-start rounded-xl border border-[#163A70] bg-[#EFF4FB]/70 p-3 text-left transition-colors hover:bg-[#EFF4FB] disabled:opacity-50"
        >
          <span className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-900">
            <MapPin className="h-3.5 w-3.5 text-[#163A70]" strokeWidth={1.9} />
            Por barrio
          </span>
          <p className="mt-1 text-[11px] font-medium text-slate-600">
            {datos.cantidad_barrios_urgentes} barrio(s) · Le recomiendo el de mayor concentración
          </p>
        </button>

        <button
          type="button"
          disabled={bloqueado}
          onClick={() => alElegirModoUrgencias("Urgencias por categoría")}
          className="flex flex-col items-start rounded-xl border border-slate-200 bg-[#F8FAFC] p-3 text-left transition-colors hover:border-[#163A70] hover:bg-white disabled:opacity-50"
        >
          <span className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-900">
            <Tag className="h-3.5 w-3.5 text-[#163A70]" strokeWidth={1.9} />
            Por categoría
          </span>
          <p className="mt-1 text-[11px] font-medium text-slate-600">
            {datos.cantidad_categorias_urgentes} categoría(s) con respuesta inmediata
          </p>
        </button>
      </div>
    </div>
  );
}
