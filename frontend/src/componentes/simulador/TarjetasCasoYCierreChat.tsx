"use client";

import Link from "next/link";
import {
  AlertCircle,
  Camera,
  Check,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  FileText,
  MapPin,
  Pencil,
  Phone,
  RotateCcw,
  ShieldCheck,
  X,
} from "lucide-react";
import { TextoWhatsAppFormateado } from "@/componentes/simulador/TarjetaRutaChat";
import type {
  DatosInteractivosCierreResultado,
  DatosInteractivosFichaReclamo,
  DatosInteractivosPlanEntrega,
  DatosInteractivosPreguntaFotos,
} from "@/lib/tipos_dominio";

function PillEstadoExpediente({
  codigo,
  nombre,
}: {
  codigo: string;
  nombre: string;
}) {
  const clases =
    codigo === "solucionado"
      ? "bg-emerald-100 text-[#047857]"
      : codigo === "en_proceso"
      ? "bg-blue-100 text-[#163A70]"
      : codigo === "en_revision"
      ? "bg-indigo-100 text-indigo-800"
      : "bg-slate-200 text-slate-800";

  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[10px] font-bold ${clases}`}>
      {nombre}
    </span>
  );
}

function esResumenCompletoDuplicado(respuestaIa: string): boolean {
  const norm = respuestaIa.toLowerCase();
  const tieneCabecera = norm.includes("expediente");
  const tieneSecciones =
    norm.includes("categoría") || norm.includes("categoria");
  const tieneDireccion =
    norm.includes("dirección") || norm.includes("direccion");
  const tieneProtocolo = norm.includes("protocolo");
  return tieneCabecera && tieneSecciones && tieneDireccion && tieneProtocolo;
}

export function TarjetaFichaReclamoChat({
  datos,
  deshabilitado,
  alIniciarCierre,
}: {
  datos: DatosInteractivosFichaReclamo;
  deshabilitado: boolean;
  alIniciarCierre: (numeroSac: string) => void;
}) {
  const mostrarCalloutIa =
    Boolean(datos.respuesta_ia_especifica?.trim()) &&
    !esResumenCompletoDuplicado(datos.respuesta_ia_especifica || "");

  return (
    <div className="space-y-3">
      {/* Cabecera de expediente */}
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[11px] font-bold text-white">
              <FileText className="h-3 w-3" strokeWidth={1.75} />
              Expediente
            </span>
            <span className="font-mono text-xs font-bold text-[#163A70] numeros-tabulares">
              N° {datos.numero_contacto_sac}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <PillEstadoExpediente
              codigo={datos.estado_codigo}
              nombre={datos.estado_nombre}
            />
            {datos.requiere_respuesta_inmediata && (
              <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-[#BE123C]">
                <AlertCircle className="h-3 w-3" strokeWidth={2} />
                Rta. Inmediata
              </span>
            )}
            {datos.cantidad_reiterados > 0 && (
              <span className="inline-flex items-center rounded-full bg-amber-100 px-2 py-0.5 font-mono text-[10px] font-bold text-[#B45309]">
                +{datos.cantidad_reiterados} reiter.
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Callout puntual cuando Gemini responde una pregunta específica (ej. teléfono o qué hacer) */}
      {mostrarCalloutIa && datos.respuesta_ia_especifica && (
        <div className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-xs text-slate-800 shadow-2xs">
          <TextoWhatsAppFormateado texto={datos.respuesta_ia_especifica} />
        </div>
      )}

      {/* Grilla ordenada de datos clave */}
      <div className="grid grid-cols-1 gap-2 rounded-xl border border-slate-200 bg-[#F8FAFC] p-3 sm:grid-cols-2">
        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Categoría
          </p>
          <p className="mt-0.5 text-xs font-semibold text-slate-900">
            {datos.categoria_nombre}
          </p>
        </div>

        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Ubicación
          </p>
          <p className="mt-0.5 text-xs font-semibold text-slate-900">
            {datos.direccion} ({datos.barrio_nombre})
          </p>
        </div>

        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Teléfono de contacto
          </p>
          {datos.telefono ? (
            <a
              href={`tel:${datos.telefono}`}
              className="mt-0.5 inline-flex items-center gap-1 font-mono text-xs font-bold text-[#163A70] hover:underline"
            >
              <Phone className="h-3 w-3" strokeWidth={1.75} />
              <span>{datos.telefono}</span>
            </a>
          ) : (
            <p className="mt-0.5 text-xs font-medium text-slate-500">No informado</p>
          )}
        </div>

        {datos.notas_ubicacion && (
          <div>
            <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
              Notas de ubicación
            </p>
            <p className="mt-0.5 text-xs font-medium text-slate-700">
              {datos.notas_ubicacion}
            </p>
          </div>
        )}
      </div>

      {/* Relato ciudadano */}
      <div className="rounded-xl border border-slate-200 border-l-4 border-l-slate-400 bg-[#F8FAFC] px-3 py-2.5">
        <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
          Relato ciudadano
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-800">
          {datos.descripcion_ciudadano}
        </p>
      </div>

      {/* Protocolo operativo */}
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB]/70 px-3 py-2.5">
        <p className="flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-[#163A70]">
          <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.75} />
          <span>Protocolo operativo</span>
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-800">
          {datos.guia_protocolo}
        </p>
      </div>

      {/* Pie de acciones rápidas */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-2.5">
        {datos.enlace_google_maps ? (
          <a
            href={datos.enlace_google_maps}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1.5 text-[11px] font-semibold text-[#163A70] ring-1 ring-slate-300/80 hover:bg-slate-50"
          >
            <MapPin className="h-3.5 w-3.5" strokeWidth={1.75} />
            <span>Abrir en Maps</span>
            <ExternalLink className="h-3 w-3" strokeWidth={1.75} />
          </a>
        ) : (
          <span />
        )}

        {datos.estado_codigo !== "solucionado" && (
          <button
            type="button"
            disabled={deshabilitado}
            onClick={() => alIniciarCierre(datos.numero_contacto_sac)}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#0F2342] px-3.5 py-1.5 text-[11px] font-semibold text-white transition-colors hover:bg-[#163A70] disabled:opacity-50"
          >
            <ClipboardCheck className="h-3.5 w-3.5" strokeWidth={1.75} />
            <span>Iniciar cierre</span>
          </button>
        )}
      </div>
    </div>
  );
}

export function TarjetaPreguntaFotosChat({
  datos,
  deshabilitado,
  esPreguntaActiva,
  alSinFotos,
  alAbrirSelectorFoto,
  alCancelar,
}: {
  datos: DatosInteractivosPreguntaFotos;
  deshabilitado: boolean;
  esPreguntaActiva: boolean;
  alSinFotos: () => void;
  alAbrirSelectorFoto: () => void;
  alCancelar: () => void;
}) {
  const bloqueado = deshabilitado || datos.resuelta || !esPreguntaActiva;

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[11px] font-bold text-white">
              <Camera className="h-3 w-3" strokeWidth={1.75} />
              Fotos opcionales de cierre
            </span>
            <span className="font-mono text-xs font-bold text-[#163A70] numeros-tabulares">
              N° {datos.numero_contacto_sac}
            </span>
          </div>
          <span
            className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
              datos.resuelta
                ? "bg-emerald-100 text-[#047857]"
                : "bg-amber-100 text-[#B45309]"
            }`}
          >
            {datos.resuelta ? "Completado" : "Esperando respuesta"}
          </span>
        </div>
        <p className="mt-1.5 text-xs font-medium text-slate-700">
          {datos.categoria_nombre} · {datos.direccion} ({datos.barrio_nombre})
        </p>
      </div>

      {datos.aviso_superior && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] font-semibold text-[#B45309]">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
          <span>{datos.aviso_superior}</span>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 border-l-4 border-l-[#163A70] bg-white px-3 py-2.5">
        <p className="text-[10px] font-bold uppercase tracking-wider text-[#163A70]">
          Descripción guardada en borrador
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-900">
          {datos.descripcion_resolucion}
        </p>
      </div>

      {!datos.resuelta && esPreguntaActiva && (
        <div className="space-y-2 border-t border-slate-200 pt-2.5">
          <p className="text-xs font-semibold text-slate-800">
            ¿Tiene fotos o imágenes para adjuntar a este cierre?
          </p>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              disabled={bloqueado}
              onClick={alCancelar}
              className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1.5 text-[11px] font-semibold text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" strokeWidth={2} />
              <span>Anular</span>
            </button>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={bloqueado}
                onClick={alAbrirSelectorFoto}
                className="inline-flex items-center gap-1.5 rounded-full bg-white px-3.5 py-1.5 text-[11px] font-semibold text-[#163A70] ring-1 ring-[#163A70]/40 hover:bg-[#EFF4FB] disabled:opacity-50"
              >
                <Camera className="h-3.5 w-3.5" strokeWidth={1.75} />
                <span>Adjuntar foto</span>
              </button>
              <button
                type="button"
                disabled={bloqueado}
                onClick={alSinFotos}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#0F2342] px-3.5 py-1.5 text-[11px] font-semibold text-white transition-colors hover:bg-[#163A70] disabled:opacity-50"
              >
                <ClipboardCheck className="h-3.5 w-3.5" strokeWidth={1.75} />
                <span>No tengo fotos, armar Plan</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function TarjetaPlanEntregaChat({
  datos,
  deshabilitado,
  esCierreActivo,
  alConfirmar,
  alCorregir,
  alCancelar,
}: {
  datos: DatosInteractivosPlanEntrega;
  deshabilitado: boolean;
  esCierreActivo: boolean;
  alConfirmar: () => void;
  alCorregir: () => void;
  alCancelar: () => void;
}) {
  const estadoBadge =
    datos.estado_plan === "confirmado"
      ? {
          texto: "Confirmado · Solucionado",
          clase: "bg-emerald-100 text-[#047857]",
        }
      : datos.estado_plan === "anulado"
      ? {
          texto: "Anulado",
          clase: "bg-slate-200 text-slate-700",
        }
      : {
          texto: "Pendiente de confirmación",
          clase: "bg-amber-100 text-[#B45309]",
        };

  return (
    <div className="space-y-3">
      {/* Cabecera Plan de Entrega */}
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full bg-[#0F2342] px-2.5 py-0.5 text-[11px] font-bold text-white">
              <ClipboardCheck className="h-3 w-3" strokeWidth={1.75} />
              Plan de Entrega
            </span>
            <span className="font-mono text-xs font-bold text-[#163A70] numeros-tabulares">
              N° {datos.numero_contacto_sac}
            </span>
          </div>

          <span
            className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[10px] font-bold ${estadoBadge.clase}`}
          >
            {estadoBadge.texto}
          </span>
        </div>
      </div>

      {datos.aviso_superior && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] font-semibold text-[#B45309]">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
          <span>{datos.aviso_superior}</span>
        </div>
      )}

      {/* Grilla de resumen */}
      <div className="grid grid-cols-1 gap-2 rounded-xl border border-slate-200 bg-[#F8FAFC] p-3 sm:grid-cols-3">
        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Categoría
          </p>
          <p className="mt-0.5 text-xs font-semibold text-slate-900">
            {datos.categoria_nombre}
          </p>
        </div>

        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Ubicación
          </p>
          <p className="mt-0.5 text-xs font-semibold text-slate-900">
            {datos.direccion} ({datos.barrio_nombre})
          </p>
        </div>

        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Evidencias adjuntas
          </p>
          <p className="mt-0.5 inline-flex items-center gap-1 font-mono text-xs font-bold text-slate-800">
            <Camera className="h-3.5 w-3.5 text-[#163A70]" strokeWidth={1.75} />
            <span>{datos.cantidad_evidencias} archivo(s)</span>
          </p>
        </div>
      </div>

      {/* Resolución informada */}
      <div className="rounded-xl border border-slate-200 border-l-4 border-l-[#163A70] bg-white px-3 py-2.5">
        <p className="text-[10px] font-bold uppercase tracking-wider text-[#163A70]">
          Resolución informada
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-900">
          {datos.descripcion_resolucion}
        </p>
      </div>

      {/* Gate HITL interactivo */}
      {datos.estado_plan === "pendiente_confirmacion" && esCierreActivo && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-2.5">
          <p className="text-[11px] font-medium text-slate-600">
            Validación HITL requerida para pasar el reclamo a <strong>Solucionado</strong>.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={deshabilitado}
              onClick={alCancelar}
              className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1.5 text-[11px] font-semibold text-slate-800 ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" strokeWidth={2} />
              <span>Cancelar</span>
            </button>
            <button
              type="button"
              disabled={deshabilitado}
              onClick={alCorregir}
              className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1.5 text-[11px] font-semibold text-[#163A70] ring-1 ring-[#163A70]/40 hover:bg-[#EFF4FB] disabled:opacity-50"
            >
              <Pencil className="h-3 w-3" strokeWidth={2} />
              <span>Corregir</span>
            </button>
            <button
              type="button"
              disabled={deshabilitado}
              onClick={alConfirmar}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#047857] px-3.5 py-1.5 text-[11px] font-semibold text-white transition-colors hover:bg-[#065F46] disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5" strokeWidth={2.5} />
              <span>Confirmar y cerrar</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function TarjetaCierreResultadoChat({
  datos,
  deshabilitado = false,
  alConsultarCaso,
}: {
  datos: DatosInteractivosCierreResultado;
  deshabilitado?: boolean;
  alConsultarCaso?: (numeroSac: string) => void;
}) {
  if (datos.estado_resultado === "solucionado") {
    const siguiente = datos.siguiente_parada_sugerida;
    return (
      <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#047857]" strokeWidth={2} />
            <span className="text-xs font-bold text-[#065F46]">{datos.titulo}</span>
          </div>
          <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-[11px] font-bold text-[#047857] ring-1 ring-emerald-200">
            N° {datos.numero_contacto_sac}
          </span>
        </div>

        <p className="mt-1.5 text-xs font-medium text-slate-800">
          {datos.categoria_nombre} · {datos.direccion} ({datos.barrio_nombre})
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-700">{datos.detalle}</p>

        {siguiente && (
          <div className="mt-2.5 rounded-xl border border-[#BFDBFE] bg-white p-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1 text-[11px] font-bold text-[#163A70]">
                <MapPin className="h-3.5 w-3.5 shrink-0" strokeWidth={1.8} />
                Siguiente parada más cercana
              </span>
              <span className="font-mono text-[11px] font-bold text-slate-800 numeros-tabulares">
                {siguiente.numero_contacto_sac} · {siguiente.distancia_km.toFixed(2)} km
              </span>
            </div>
            <p className="mt-1 text-[11px] font-medium text-slate-700">
              {siguiente.categoria_nombre} · {siguiente.direccion} ({siguiente.barrio_nombre})
              {siguiente.requiere_respuesta_inmediata ? " · Rta. Inmediata" : ""}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {siguiente.enlace_google_maps && (
                <a
                  href={siguiente.enlace_google_maps}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg bg-[#EFF4FB] px-2.5 py-1 text-[11px] font-semibold text-[#163A70] ring-1 ring-[#BFDBFE] hover:bg-[#DBEAFE]"
                >
                  <MapPin className="h-3 w-3" strokeWidth={1.75} />
                  <span>Maps</span>
                </a>
              )}
              {alConsultarCaso && (
                <button
                  type="button"
                  disabled={deshabilitado}
                  onClick={() => alConsultarCaso(siguiente.numero_contacto_sac)}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#0F2342] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#163A70] disabled:opacity-50"
                >
                  <span>Ver ficha</span>
                </button>
              )}
            </div>
          </div>
        )}

        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-emerald-200/80 pt-2">
          {datos.cantidad_evidencias !== null ? (
            <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-[#047857]">
              <Camera className="h-3.5 w-3.5" strokeWidth={1.75} />
              {datos.cantidad_evidencias} evidencia(s) guardada(s)
            </span>
          ) : (
            <span />
          )}

          <Link
            href="/recepcion"
            className="inline-flex items-center gap-1.5 rounded-full bg-[#047857] px-3 py-1 text-[11px] font-semibold text-white hover:bg-[#065F46]"
          >
            <span>Ir a Recepción SAC</span>
            <ExternalLink className="h-3 w-3" strokeWidth={1.75} />
          </Link>
        </div>
      </div>
    );
  }

  if (datos.estado_resultado === "en_revision") {
    return (
      <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-indigo-700" strokeWidth={2} />
            <span className="text-xs font-bold text-indigo-950">{datos.titulo}</span>
          </div>
          <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-[11px] font-bold text-indigo-800 ring-1 ring-indigo-200">
            {datos.cantidad_casos && datos.cantidad_casos > 1
              ? `${datos.cantidad_casos} casos`
              : `N° ${datos.numero_contacto_sac}`}
          </span>
        </div>
        <p className="mt-1.5 text-xs font-medium text-slate-800">
          {datos.categoria_nombre} · {datos.direccion} ({datos.barrio_nombre})
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-700">{datos.detalle}</p>
        <div className="mt-2.5 flex justify-end border-t border-indigo-200/70 pt-2">
          <Link
            href="/recepcion"
            className="inline-flex items-center gap-1.5 rounded-full bg-indigo-700 px-3 py-1 text-[11px] font-semibold text-white hover:bg-indigo-800"
          >
            <span>Ir a Recepción SAC</span>
            <ExternalLink className="h-3 w-3" strokeWidth={1.75} />
          </Link>
        </div>
      </div>
    );
  }

  if (datos.estado_resultado === "anulado") {
    return (
      <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <RotateCcw className="h-4 w-4 shrink-0 text-slate-600" strokeWidth={2} />
            <span className="text-xs font-bold text-slate-900">{datos.titulo}</span>
          </div>
          <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-[11px] font-bold text-slate-700 ring-1 ring-slate-200">
            N° {datos.numero_contacto_sac}
          </span>
        </div>
        <p className="mt-1.5 text-xs text-slate-700">
          {datos.categoria_nombre} · {datos.direccion} ({datos.barrio_nombre})
        </p>
        <p className="mt-1 text-xs text-slate-600">{datos.detalle}</p>
      </div>
    );
  }

  if (datos.estado_resultado === "corrigiendo_descripcion") {
    return (
      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF4FB] p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Pencil className="h-4 w-4 shrink-0 text-[#163A70]" strokeWidth={2} />
            <span className="text-xs font-bold text-[#0F2342]">{datos.titulo}</span>
          </div>
          <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-[11px] font-bold text-[#163A70] ring-1 ring-[#BFDBFE]">
            N° {datos.numero_contacto_sac}
          </span>
        </div>
        <p className="mt-1.5 text-xs font-medium text-slate-800">
          {datos.categoria_nombre} · {datos.direccion} ({datos.barrio_nombre})
        </p>
        <p className="mt-1 text-xs leading-relaxed text-slate-700">{datos.detalle}</p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0 text-[#B45309]" strokeWidth={2} />
          <span className="text-xs font-bold text-[#92400E]">{datos.titulo}</span>
        </div>
        <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-[11px] font-bold text-[#B45309] ring-1 ring-amber-200">
          N° {datos.numero_contacto_sac}
        </span>
      </div>
      <p className="mt-1.5 text-xs font-medium text-slate-800">
        {datos.categoria_nombre} · {datos.direccion} ({datos.barrio_nombre})
      </p>
      <p className="mt-1 text-xs leading-relaxed text-[#92400E]">{datos.detalle}</p>
    </div>
  );
}
