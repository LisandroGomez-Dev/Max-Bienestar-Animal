"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  Bot,
  Camera,
  MapPin,
  Mic,
  RotateCcw,
  Send,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { TarjetaServicioSuspendido } from "@/componentes/encabezado/TarjetaServicioSuspendido";
import {
  TarjetaRutaChat,
  TextoWhatsAppFormateado,
} from "@/componentes/simulador/TarjetaRutaChat";
import {
  TarjetaCierreResultadoChat,
  TarjetaFichaReclamoChat,
  TarjetaPlanEntregaChat,
  TarjetaPreguntaFotosChat,
} from "@/componentes/simulador/TarjetasCasoYCierreChat";
import {
  TarjetaSelectorBarriosChat,
  TarjetaSelectorCategoriasChat,
  TarjetaSelectorModoRutaChat,
  TarjetaSelectorUrgenciasModoChat,
} from "@/componentes/simulador/TarjetasRutasGuiadasChat";
import { clienteAPI, ErrorClienteAPI } from "@/lib/cliente_api";
import type { HistorialSimuladorRespuesta } from "@/lib/tipos_dominio";

export default function PaginaSimuladorWhatsApp() {
  const [historial, setHistorial] = useState<HistorialSimuladorRespuesta | null>(
    null
  );
  const [texto, setTexto] = useState("");
  const [archivoFoto, setArchivoFoto] = useState<File | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [suspendido, setSuspendido] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mostrarTrazas, setMostrarTrazas] = useState(true);
  const [grabandoAudio, setGrabandoAudio] = useState(false);
  const [segundosGrabacion, setSegundosGrabacion] = useState(0);
  const finChatRef = useRef<HTMLDivElement | null>(null);
  const inputTextoRef = useRef<HTMLInputElement | null>(null);
  const inputArchivoRef = useRef<HTMLInputElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamAudioRef = useRef<MediaStream | null>(null);
  const chunksAudioRef = useRef<BlobPart[]>([]);
  const intervaloAudioRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const cancelarGrabacionRef = useRef(false);
  const envioAutoFotoRef = useRef(false);

  const cargarHistorial = useCallback(async () => {
    const cacheHist = clienteAPI.leerCacheHistorialSimulador();
    if (cacheHist) {
      setHistorial(cacheHist);
    }
    try {
      const data = await clienteAPI.obtenerHistorialSimulador();
      setHistorial(data);
      setSuspendido(null);
    } catch (err) {
      if (err instanceof ErrorClienteAPI && err.estadoHttp === 402) {
        setSuspendido(err.message);
      } else if (!cacheHist) {
        setError(err instanceof Error ? err.message : "Error cargando historial.");
      }
    }
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && window.innerWidth < 1024) {
      setMostrarTrazas(false);
    }
    cargarHistorial();
  }, [cargarHistorial]);

  useEffect(() => {
    finChatRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [historial?.mensajes.length]);

  const limpiarRecursosAudio = useCallback(() => {
    if (intervaloAudioRef.current) {
      clearInterval(intervaloAudioRef.current);
      intervaloAudioRef.current = null;
    }
    if (streamAudioRef.current) {
      streamAudioRef.current.getTracks().forEach((track) => track.stop());
      streamAudioRef.current = null;
    }
    mediaRecorderRef.current = null;
    setGrabandoAudio(false);
    setSegundosGrabacion(0);
  }, []);

  useEffect(() => {
    return () => {
      cancelarGrabacionRef.current = true;
      if (
        mediaRecorderRef.current &&
        mediaRecorderRef.current.state !== "inactive"
      ) {
        mediaRecorderRef.current.stop();
      }
      limpiarRecursosAudio();
    };
  }, [limpiarRecursosAudio]);

  async function enviarAudioBlob(blob: Blob, mime: string) {
    setEnviando(true);
    setError(null);
    try {
      const ext = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : "webm";
      await clienteAPI.enviarMensajeSimulador({
        contenido_texto: "",
        archivo: archivoFoto,
        audio: blob,
        audioNombre: `nota_voz.${ext}`,
      });
      setArchivoFoto(null);
      await cargarHistorial();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Error enviando la nota de voz."
      );
    } finally {
      setEnviando(false);
    }
  }

  async function iniciarGrabacionAudio() {
    if (enviando || grabandoAudio) return;
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setError(
        "Tu navegador no soporta grabación de audio directa. Escribí el mensaje por texto."
      );
      return;
    }

    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamAudioRef.current = stream;

      const candidatosMime = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/ogg",
        "audio/mp4",
      ];
      const mimeSoportado =
        candidatosMime.find((m) => MediaRecorder.isTypeSupported(m)) || "";

      const recorder = mimeSoportado
        ? new MediaRecorder(stream, { mimeType: mimeSoportado })
        : new MediaRecorder(stream);

      chunksAudioRef.current = [];
      cancelarGrabacionRef.current = false;
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (evento) => {
        if (evento.data && evento.data.size > 0) {
          chunksAudioRef.current.push(evento.data);
        }
      };

      recorder.onstop = () => {
        const cancelada = cancelarGrabacionRef.current;
        const mimeFinal = recorder.mimeType || mimeSoportado || "audio/webm";
        const partes = [...chunksAudioRef.current];
        chunksAudioRef.current = [];
        limpiarRecursosAudio();

        if (!cancelada && partes.length > 0) {
          const blob = new Blob(partes, { type: mimeFinal });
          if (blob.size > 0) {
            void enviarAudioBlob(blob, mimeFinal);
          }
        }
      };

      recorder.start(250);
      setGrabandoAudio(true);
      setSegundosGrabacion(0);

      intervaloAudioRef.current = setInterval(() => {
        setSegundosGrabacion((prev) => {
          const siguiente = prev + 1;
          if (siguiente >= 60) {
            if (
              mediaRecorderRef.current &&
              mediaRecorderRef.current.state !== "inactive"
            ) {
              mediaRecorderRef.current.stop();
            }
            return 60;
          }
          return siguiente;
        });
      }, 1000);
    } catch {
      limpiarRecursosAudio();
      setError(
        "No se pudo acceder al micrófono. Verificá los permisos del navegador."
      );
    }
  }

  function detenerYEnviarAudio() {
    cancelarGrabacionRef.current = false;
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state !== "inactive"
    ) {
      mediaRecorderRef.current.stop();
    } else {
      limpiarRecursosAudio();
    }
  }

  function cancelarGrabacionAudio() {
    cancelarGrabacionRef.current = true;
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state !== "inactive"
    ) {
      mediaRecorderRef.current.stop();
    } else {
      limpiarRecursosAudio();
    }
  }

  async function enviarMensaje(
    textoPersonalizado?: string,
    coords?: { lat: number; lng: number },
    archivoDirecto?: File | null
  ) {
    const archivoAEnviar = archivoDirecto !== undefined ? archivoDirecto : archivoFoto;
    const contenido = (textoPersonalizado ?? texto).trim();
    if (!contenido && !archivoAEnviar && !coords) return;

    setEnviando(true);
    setError(null);
    try {
      await clienteAPI.enviarMensajeSimulador({
        contenido_texto: contenido,
        latitud: coords?.lat ?? null,
        longitud: coords?.lng ?? null,
        archivo: archivoAEnviar,
      });
      if (!textoPersonalizado && archivoDirecto === undefined) {
        setTexto("");
      }
      if (archivoAEnviar) {
        setArchivoFoto(null);
      }
      await cargarHistorial();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error enviando mensaje.");
    } finally {
      setEnviando(false);
    }
  }

  async function manejarReiniciar() {
    if (enviando) return;
    setEnviando(true);
    setError(null);
    try {
      await clienteAPI.reiniciarSimulador();
      setArchivoFoto(null);
      setTexto("");
      await cargarHistorial();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al reiniciar el chat.");
    } finally {
      setEnviando(false);
    }
  }

  const etiquetaEstadoHitl: Record<string, { texto: string; clase: string }> = {
    sin_cierre: {
      texto: "Conversación libre",
      clase: "bg-slate-100 text-slate-700",
    },
    recolectando_evidencia: {
      texto: "Esperando descripción obligatoria",
      clase: "bg-amber-50 text-[#B45309] ring-1 ring-amber-200",
    },
    preguntando_fotos: {
      texto: "¿Adjunta fotos opcionales?",
      clase: "bg-amber-50 text-[#B45309] ring-1 ring-amber-200",
    },
    esperando_confirmacion_jefe: {
      texto: "Esperando confirmación del Jefe (HITL)",
      clase: "bg-[#EFF4FB] text-[#163A70] ring-1 ring-[#BFDBFE]",
    },
    corrigiendo_descripcion: {
      texto: "Corrigiendo descripción de cierre",
      clase: "bg-[#EFF4FB] text-[#163A70] ring-1 ring-[#BFDBFE]",
    },
  };

  const estadoActual =
    etiquetaEstadoHitl[historial?.estado_cierre_activo || "sin_cierre"] ||
    etiquetaEstadoHitl.sin_cierre;

  return (
    <>
      {suspendido ? (
        <TarjetaServicioSuspendido detalle={suspendido} />
      ) : (
        <>
          <div className="mb-3 flex flex-col gap-2 sm:mb-5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:gap-3">
            <div className="hidden sm:block">
              <span className="inline-flex items-center rounded-full bg-[#EFF4FB] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.12em] text-[#163A70] ring-1 ring-[#BFDBFE]">
                Demo Interactiva · Canal Desacoplado (Simulador / Meta Cloud API)
              </span>
              <h2 className="mt-2 text-xl font-bold tracking-tight text-slate-900">
                Simulador WhatsApp del Jefe de Equipo &amp; Observabilidad Multi-Agente
              </h2>
            </div>

            <div className="flex items-center justify-between gap-2 sm:flex-wrap sm:justify-end">
              <span
                className={`inline-flex min-w-0 items-center gap-1.5 truncate rounded-full px-2.5 py-1 text-[11px] font-semibold sm:px-3 sm:text-xs ${estadoActual.clase}`}
              >
                <ShieldCheck className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
                <span className="truncate">{estadoActual.texto}</span>
              </span>
              <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
                <button
                  type="button"
                  onClick={() => setMostrarTrazas((v) => !v)}
                  aria-label={mostrarTrazas ? "Ocultar Trazas" : "Ver Trazas"}
                  className="inline-flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-800 ring-1 ring-slate-300/80 shadow-xs transition-[transform,background-color] duration-150 ease-out hover:bg-slate-50 active:scale-95 sm:px-3.5 sm:text-xs"
                >
                  <Activity className="h-3.5 w-3.5 shrink-0 text-[#163A70]" strokeWidth={1.75} />
                  <span className="hidden sm:inline">
                    {mostrarTrazas ? "Ocultar Trazas" : "Ver Trazas"}
                  </span>
                  <span className="sm:hidden">Trazas</span>
                </button>
                <button
                  type="button"
                  disabled={enviando}
                  onClick={manejarReiniciar}
                  aria-label="Reiniciar Chat"
                  className="inline-flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-800 ring-1 ring-slate-300/80 shadow-xs transition-[transform,background-color] duration-150 ease-out hover:bg-slate-50 active:scale-95 disabled:opacity-50 sm:px-3.5 sm:text-xs"
                >
                  <RotateCcw className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
                  <span className="hidden sm:inline">Reiniciar Chat</span>
                  <span className="sm:hidden">Reiniciar</span>
                </button>
              </div>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-[#BE123C]">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Ventana de Chat Estilo WhatsApp */}
            <section
              className={`overflow-hidden rounded-2xl bg-white ring-1 ring-slate-300/80 shadow-xs ${
                mostrarTrazas ? "lg:col-span-7" : "lg:col-span-12"
              }`}
            >
              <div className="flex h-[calc(100dvh-10.5rem)] min-h-[460px] flex-col sm:h-[620px]">
                {/* Cabecera Chat */}
                <div className="flex items-center justify-between bg-[#0F2342] px-4 py-3 text-white sm:px-5">
                  <div className="flex items-center gap-3">
                    <div className="flex h-9 w-9 items-center justify-center rounded-full bg-white/15">
                      <Bot className="h-4 w-4" strokeWidth={1.75} />
                    </div>
                    <div>
                      <p className="text-sm font-semibold">
                        Max · Bienestar Animal
                      </p>
                      <p className="text-[11px] text-slate-200">
                        Chat operativo · Texto, notas de voz y fotos
                      </p>
                    </div>
                  </div>
                </div>

                {/* Mensajes */}
                <div className="flex-1 space-y-3 overflow-y-auto bg-[#EFEAE2]/70 p-4">
                  {!historial || historial.mensajes.length === 0 ? (
                    <div className="mx-auto my-12 max-w-md rounded-2xl bg-white p-5 text-center text-xs leading-relaxed text-slate-700 shadow-xs ring-1 ring-slate-200">
                      Salude a <strong>Max</strong> por texto o nota de voz para pedir la
                      ruta del día (por barrio, categoría, urgencias o general), consultar
                      expedientes o reportar el cierre de visitas.
                    </div>
                  ) : (
                    (() => {
                      const ultimoIdPorTipo: Record<string, number> = {};
                      for (const msg of historial.mensajes) {
                        const tCard =
                          msg.direccion === "saliente" ? msg.datos_interactivos?.tipo : undefined;
                        if (tCard) {
                          ultimoIdPorTipo[tCard] = msg.id;
                        }
                      }
                      return historial.mensajes.map((m) => {
                        const esEntrante = m.direccion === "entrante";
                        const datosCard = !esEntrante ? m.datos_interactivos : null;
                        const esTarjetaInteractiva = Boolean(datosCard);
                        const esUltimaDeSuTipo = Boolean(
                          datosCard?.tipo && ultimoIdPorTipo[datosCard.tipo] === m.id
                        );
                        const esRutaActiva = Boolean(
                          datosCard?.tipo === "tarjetas_ruta" &&
                            esUltimaDeSuTipo &&
                            (historial.ultimo_plan_ruta_id === null ||
                              datosCard.plan_id === historial.ultimo_plan_ruta_id)
                        );
                        return (
                          <div
                            key={m.id}
                            className={`flex ${
                              esEntrante ? "justify-end" : "justify-start"
                            }`}
                          >
                            <div
                              className={`rounded-2xl px-4 py-2.5 text-xs shadow-xs ${
                                esTarjetaInteractiva ? "w-full max-w-[95%]" : "max-w-[85%]"
                              } ${
                                esEntrante
                                  ? "rounded-br-xs bg-[#D9FDD3] text-slate-900"
                                  : "rounded-bl-xs bg-white text-slate-900 ring-1 ring-slate-200"
                              }`}
                            >
                              {!esEntrante && (
                                <p className="mb-1 text-[11px] font-bold text-[#163A70]">
                                  Max
                                </p>
                              )}
                              {esEntrante &&
                                (m.tipo_contenido === "audio" ||
                                  m.tipo_contenido === "audio_imagen") && (
                                  <p className="mb-1 inline-flex items-center gap-1 rounded-full bg-emerald-900/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-950">
                                    <Mic className="h-3 w-3" strokeWidth={2} />
                                    Nota de voz transcrita
                                  </p>
                                )}
                              {m.referencia_media && m.tipo_contenido !== "audio" && (
                                <p className="mb-1 inline-flex items-center gap-1 rounded bg-black/5 px-2 py-0.5 text-[10px] font-medium">
                                  <Camera className="h-3 w-3" /> {m.referencia_media}
                                </p>
                              )}
                              {datosCard?.saludo_del_dia && (
                                <p className="mb-2 rounded-lg bg-[#EFF4FB] px-3 py-1.5 text-[11px] font-semibold text-[#163A70] ring-1 ring-[#BFDBFE]">
                                  {datosCard.saludo_del_dia}
                                </p>
                              )}
                              {datosCard?.tipo === "tarjetas_ruta" ? (
                                <TarjetaRutaChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  esTarjetaActiva={esRutaActiva}
                                  alTomarParadas={(paradas) =>
                                    enviarMensaje(
                                      paradas === "todos"
                                        ? "Tomamos todos"
                                        : `Tomamos ${paradas.join(", ")}`
                                    )
                                  }
                                  alConsultarCaso={(nroSac) =>
                                    enviarMensaje(
                                      `Pasame los datos del ${nroSac} y qué recomendación hay`
                                    )
                                  }
                                />
                              ) : datosCard?.tipo === "tarjeta_selector_modo_ruta" ? (
                                <TarjetaSelectorModoRutaChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  esTarjetaActiva={esUltimaDeSuTipo}
                                  alElegirModo={(cmd) => enviarMensaje(cmd)}
                                />
                              ) : datosCard?.tipo === "tarjeta_selector_barrios" ? (
                                <TarjetaSelectorBarriosChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  esTarjetaActiva={esUltimaDeSuTipo}
                                  alElegirBarrio={(cmd) => enviarMensaje(cmd)}
                                />
                              ) : datosCard?.tipo === "tarjeta_selector_categorias" ? (
                                <TarjetaSelectorCategoriasChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  esTarjetaActiva={esUltimaDeSuTipo}
                                  alElegirCategoria={(cmd) => enviarMensaje(cmd)}
                                />
                              ) : datosCard?.tipo === "tarjeta_selector_urgencias_modo" ? (
                                <TarjetaSelectorUrgenciasModoChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  esTarjetaActiva={esUltimaDeSuTipo}
                                  alElegirModoUrgencias={(cmd) => enviarMensaje(cmd)}
                                />
                              ) : datosCard?.tipo === "tarjeta_ficha_reclamo" ? (
                                <TarjetaFichaReclamoChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  alIniciarCierre={(nroSac) => {
                                    setTexto(`Cerrar caso ${nroSac}: `);
                                    inputTextoRef.current?.focus();
                                  }}
                                />
                              ) : datosCard?.tipo === "tarjeta_pregunta_fotos" ? (
                                <TarjetaPreguntaFotosChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  esPreguntaActiva={
                                    historial.estado_cierre_activo === "preguntando_fotos"
                                  }
                                  alSinFotos={() => enviarMensaje("No tengo fotos")}
                                  alAbrirSelectorFoto={() => {
                                    envioAutoFotoRef.current = true;
                                    inputArchivoRef.current?.click();
                                  }}
                                  alCancelar={() => enviarMensaje("CANCELAR")}
                                />
                              ) : datosCard?.tipo === "tarjeta_plan_entrega" ? (
                                <TarjetaPlanEntregaChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  esCierreActivo={
                                    historial.estado_cierre_activo === "esperando_confirmacion_jefe"
                                  }
                                  alConfirmar={() => enviarMensaje("CONFIRMO")}
                                  alCorregir={() => enviarMensaje("CORREGIR")}
                                  alCancelar={() => enviarMensaje("CANCELAR")}
                                />
                              ) : datosCard?.tipo === "tarjeta_cierre_resultado" ? (
                                <TarjetaCierreResultadoChat
                                  datos={datosCard}
                                  deshabilitado={enviando}
                                  alConsultarCaso={(nroSac) =>
                                    enviarMensaje(`Pasame los datos del ${nroSac}`)
                                  }
                                />
                              ) : (
                                <TextoWhatsAppFormateado texto={m.contenido_texto} />
                              )}
                            </div>
                          </div>
                        );
                      });
                    })()
                  )}
                  <div ref={finChatRef} />
                </div>

                {/* Input de Mensaje + Foto opcional + GPS simulado */}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    enviarMensaje();
                  }}
                  className="space-y-2 border-t border-slate-200 bg-white p-2.5 sm:p-3"
                >
                  {archivoFoto && (
                    <div className="flex items-center justify-between gap-2 rounded-xl bg-slate-100 px-3 py-1.5 text-xs text-slate-800">
                      <span className="min-w-0 truncate">
                        Foto opcional adjunta: <strong>{archivoFoto.name}</strong>
                      </span>
                      <button
                        type="button"
                        onClick={() => setArchivoFoto(null)}
                        className="shrink-0 text-slate-600 hover:text-slate-900"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}

                  {grabandoAudio ? (
                    <div className="flex items-center justify-between gap-2 rounded-full border border-rose-200 bg-rose-50 px-2.5 py-1.5 sm:px-3">
                      <div className="flex min-w-0 items-center gap-1.5 text-xs font-semibold text-[#BE123C] sm:gap-2">
                        <span className="h-2.5 w-2.5 shrink-0 animate-pulse rounded-full bg-[#BE123C]" />
                        <span className="hidden truncate sm:inline">Grabando nota de voz para Max</span>
                        <span className="truncate sm:hidden">Grabando</span>
                        <span className="shrink-0 font-mono numeros-tabulares text-[11px]">
                          {Math.floor(segundosGrabacion / 60)}:
                          {String(segundosGrabacion % 60).padStart(2, "0")}
                        </span>
                      </div>

                      <div className="flex shrink-0 items-center gap-1.5">
                        <button
                          type="button"
                          onClick={cancelarGrabacionAudio}
                          aria-label="Cancelar grabación"
                          className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 ring-1 ring-slate-300 transition-[transform,background-color] duration-150 ease-out hover:bg-slate-100 active:scale-95 sm:px-3"
                        >
                          <Trash2 className="h-3.5 w-3.5" strokeWidth={1.75} />
                          <span className="hidden sm:inline">Cancelar</span>
                        </button>
                        <button
                          type="button"
                          onClick={detenerYEnviarAudio}
                          className="inline-flex items-center gap-1.5 rounded-full bg-[#047857] px-3 py-1.5 text-[11px] font-semibold text-white transition-[transform,background-color] duration-150 ease-out hover:bg-[#065F46] active:scale-95 sm:px-3.5"
                        >
                          <Send className="h-3.5 w-3.5" strokeWidth={1.75} />
                          <span className="hidden sm:inline">Enviar audio</span>
                          <span className="sm:hidden">Enviar</span>
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center gap-1.5 sm:gap-2">
                      <label
                        title="Adjuntar foto opcional de visita"
                        aria-label="Adjuntar foto"
                        className="flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-full bg-slate-100 text-slate-700 transition-[transform,background-color] duration-150 ease-out hover:bg-slate-200 active:scale-95 sm:h-10 sm:w-10"
                      >
                        <Camera className="h-4 w-4" strokeWidth={1.75} />
                        <input
                          ref={inputArchivoRef}
                          type="file"
                          accept="image/*"
                          disabled={enviando}
                          onChange={(e) => {
                            const archivo = e.target.files?.[0] || null;
                            e.target.value = "";
                            if (!archivo) return;
                            const esAutoDesdeTarjeta =
                              envioAutoFotoRef.current ||
                              historial?.estado_cierre_activo === "preguntando_fotos";
                            envioAutoFotoRef.current = false;
                            if (esAutoDesdeTarjeta && !grabandoAudio) {
                              void enviarMensaje("", undefined, archivo);
                            } else {
                              setArchivoFoto(archivo);
                            }
                          }}
                          className="hidden"
                        />
                      </label>

                      <button
                        type="button"
                        disabled={enviando}
                        title="Compartir ubicación GPS simulada"
                        aria-label="Compartir ubicación GPS"
                        onClick={() =>
                          enviarMensaje("", { lat: -27.4792, lng: -58.7864 })
                        }
                        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-[#047857] ring-1 ring-emerald-200 transition-[transform,background-color] duration-150 ease-out hover:bg-emerald-100 active:scale-95 disabled:opacity-50 sm:h-10 sm:w-10"
                      >
                        <MapPin className="h-4 w-4" strokeWidth={1.75} />
                      </button>

                      <button
                        type="button"
                        disabled={enviando}
                        title="Grabar nota de voz para Max"
                        aria-label="Grabar nota de voz"
                        onClick={iniciarGrabacionAudio}
                        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#EFF4FB] text-[#163A70] ring-1 ring-[#BFDBFE] transition-[transform,background-color] duration-150 ease-out hover:bg-[#DBEAFE] active:scale-95 disabled:opacity-50 sm:h-10 sm:w-10"
                      >
                        <Mic className="h-4 w-4" strokeWidth={1.75} />
                      </button>

                      <input
                        ref={inputTextoRef}
                        type="text"
                        value={texto}
                        onChange={(e) => setTexto(e.target.value)}
                        placeholder="Mensaje o nota de voz..."
                        className="min-w-0 flex-1 rounded-full border border-slate-300 bg-[#F8FAFC] px-3.5 py-2 text-base text-slate-900 placeholder:text-slate-500 focus:border-[#163A70] focus:bg-white focus:outline-none sm:px-4 sm:text-xs"
                      />

                      <button
                        type="submit"
                        disabled={enviando}
                        aria-label="Enviar mensaje"
                        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#0F2342] px-0 text-xs font-semibold text-white transition-[transform,background-color] duration-150 ease-out hover:bg-[#163A70] active:scale-95 disabled:opacity-50 sm:h-10 sm:w-auto sm:gap-1.5 sm:px-4"
                      >
                        <Send className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
                        <span className="hidden sm:inline">
                          {enviando ? "Procesando..." : "Enviar"}
                        </span>
                      </button>
                    </div>
                  )}
                </form>
              </div>
            </section>

            {/* Panel Lateral de Observabilidad Multi-Agente */}
            {mostrarTrazas && (
              <aside className="flex h-[620px] flex-col rounded-2xl bg-white p-5 ring-1 ring-slate-300/80 shadow-xs lg:col-span-5">
                <div className="mb-4 flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">
                      Observabilidad Multi-Agente en Vivo
                    </h3>
                    <p className="text-xs font-medium text-slate-600">
                      Trazabilidad de tokens, latencia y costo real por agente
                    </p>
                  </div>
                </div>

                {historial && (
                  <div className="mb-4 grid grid-cols-3 gap-2">
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5 ring-1 ring-slate-200">
                      <p className="text-[11px] font-medium text-slate-600">Ejecuciones</p>
                      <p className="font-mono text-sm font-bold numeros-tabulares text-slate-900">
                        {historial.resumen_consumo.total_ejecuciones}
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5 ring-1 ring-slate-200">
                      <p className="text-[11px] font-medium text-slate-600">Tokens Totales</p>
                      <p className="font-mono text-sm font-bold numeros-tabulares text-[#163A70]">
                        {historial.resumen_consumo.tokens_entrada_total +
                          historial.resumen_consumo.tokens_salida_total}
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#F8FAFC] p-2.5 ring-1 ring-slate-200">
                      <p className="text-[11px] font-medium text-slate-600">Costo USD</p>
                      <p className="font-mono text-sm font-bold numeros-tabulares text-[#047857]">
                        ${historial.resumen_consumo.costo_estimado_total_usd.toFixed(5)}
                      </p>
                    </div>
                  </div>
                )}

                <div className="flex-1 space-y-2.5 overflow-y-auto pr-1">
                  {!historial || historial.trazas.length === 0 ? (
                    <p className="py-12 text-center text-xs font-medium text-slate-600">
                      Aún no hay trazas registradas en esta sesión.
                    </p>
                  ) : (
                    historial.trazas.map((t) => (
                      <div
                        key={t.id}
                        className="rounded-xl border border-slate-200 p-3 text-[11px]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-bold text-[#163A70]">
                            {t.nombre_agente}
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              t.estado === "exito"
                                ? "bg-emerald-50 text-[#047857]"
                                : t.estado === "bloqueado_hitl"
                                ? "bg-amber-50 text-[#B45309]"
                                : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {t.estado}
                          </span>
                        </div>
                        <p className="mt-1 font-mono text-[10px] font-medium text-slate-600">
                          Modelo: {t.modelo_ia} · {t.latencia_ms} ms
                        </p>
                        <div className="mt-1.5 flex items-center justify-between font-mono text-[10px] text-slate-700">
                          <span>
                            In {t.tokens_entrada} / Out {t.tokens_salida} tok
                          </span>
                          <span>${t.costo_estimado_usd.toFixed(6)}</span>
                        </div>
                        {t.herramientas_usadas.length > 0 && (
                          <p className="mt-1 text-[10px] font-medium text-slate-600">
                            Tools: {t.herramientas_usadas.join(", ")}
                          </p>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </aside>
            )}
          </div>
        </>
      )}
    </>
  );
}
