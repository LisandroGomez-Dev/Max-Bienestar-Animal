import re
import time
from dataclasses import dataclass, field

from app.aplicacion.agentes.disyuntor_ia import DisyuntorProveedorIA
from app.dominio.puertos.puerto_ia import PuertoProveedorIA
from app.infraestructura.adaptadores.adaptador_gemini_flash import (
    calcular_costo_estimado_usd,
)
from app.infraestructura.traductor_sac import normalizar_texto_clave


PATRON_NRO_SAC = re.compile(r"\b(\d{3}\.\d{3}(?:-\d{3})?|\d{6})\b")
PATRON_NUMEROS_PARADA = re.compile(r"\b(\d{1,2})\b")

PALABRAS_CIERRE_EXPLICITO = (
    "cerrar",
    "cerralo",
    "cerrar ese",
    "cierre",
    "se cerro",
    "cerro",
    "cerre",
    "cerramos",
    "solucionado",
    "solucionar",
    "finalice",
    "finalizar",
    "finalizado",
    "finalizamos",
    "terminado",
    "termine",
    "terminamos",
    "resuelto",
    "resolvimos",
    "listo el caso",
    "ya esta resuelto",
    "ha sido finalizado",
    "a sido finalizado",
    "fue finalizado",
    "fue terminado",
    "caso finalizado",
    "caso terminado",
    "termine la visita",
    "terminamos la visita",
    "visita realizada",
    "visita finalizada",
    "dar por cerrado",
    "plan de entrega",
    "ya atendimos",
    "ya resolvimos",
)

COMANDOS_DIRECTOS_FLUJO_RUTA = {
    "por barrio",
    "ruta por barrio",
    "ruta general",
    "en general",
    "por categoria",
    "solo urgencias",
    "urgencias por barrio",
    "urgencias por categoria",
    "ver barrios",
    "ver categorias",
}

INSTRUCCION_ENRUTADOR = (
    "Sos el enrutador de Max, el asistente operativo municipal de Bienestar Animal. "
    "Max siempre responde al nombre 'Max'. Clasifica el mensaje del jefe de equipo (texto o audio transcrito) en UNA sola intencion exacta: "
    "'pedir_ruta', 'tomar_casos', 'consultar_caso', 'reportar_cierre', 'gestionar_revision' o 'ayuda_general'. "
    "REGLA CLAVE: si el mensaje empieza con un saludo ('Hola Max...', 'Buen dia Max...') pero incluye un pedido concreto, clasificalo SIEMPRE por el pedido, NUNCA como saludo. "
    "Clasifica como 'gestionar_revision' cuando el jefe exprese CON CUALQUIER FORMA DE HABLAR (texto o audio) que no pueden visitar o ubicar uno, varios o todos los casos "
    "(por ejemplo: sin vehiculo, sin movilidad, sin camioneta, se rompio el movil, sin telefono, falta informacion del domicilio, no pudimos ir, "
    "pone los casos en revision, manda a revision y avisa al SAC) O cuando pida reactivar casos que estaban en revision ('ya tenemos vehiculo, reactiva los casos'). "
    "Usa 'ayuda_general' UNICAMENTE cuando es un saludo puro, agradecimiento, despedida, aviso breve de terreno, pregunta sobre que casos llegaron hoy ('que casos entraron hoy?') "
    "o pregunta analitica abierta sin pedir listado de barrios/categorias "
    "(ej. 'Hola Max', 'Ya salimos', 'Que casos llegaron hoy?', 'Que categoria tiene mas urgencias y en que barrio?', "
    "'La categoria que mas casos tiene cual es?', 'Donde conviene ir hoy para optimizar tiempo?'). "
    "Clasifica como 'tomar_casos' cuando el jefe elige o confirma que paradas/casos tomar de la ruta "
    "(ej. 'Tomamos 1', 'Tomamos 1 y 2', 'Tomamos todos', 'Vamos con la 1 y la 3', 'Agarro la 1', 'Me llevo el primero'). "
    "Clasifica como 'reportar_cierre' SIEMPRE que el jefe relate o avise (por voz o texto) que un caso ya se cerro, "
    "termino, finalizo, resolvio, visito o atendio, o envie fotos/resolucion "
    "(ej. 'el caso se cerro...', 'ya cerramos el caso...', 'terminamos la visita...', 'lo trasladamos y quedo internado', "
    "'el caso ha sido finalizado...', 'caso terminado...', 'cerralo: ...'), INCLUSO si dentro del relato menciona calles, "
    "barrios, la palabra 'ruta' o 'en general'. "
    "Clasifica como 'pedir_ruta' cuando pide armar una ruta O pide ver/listar todos los barrios o categorias filtradas "
    "(ej. 'armame la ruta', 'que ruta recomendas', 'ruta por barrio', 'ruta general', 'por categoria', 'solo urgencias', "
    "'mostrame todos los barrios que concentran esta categoria', 'quiero saber los casos de los barrios listame', "
    "'pasame la lista de esa categoria y los barrios en donde esta', 'mostrame los barrios de maltrato animal', "
    "'mostrame las categorias de Las Mil Viviendas', 'mostrame los barrios con urgencias', 'barrio: ...', 'categoria: ...'). "
    "Clasifica como 'consultar_caso' cuando pide datos o preguntas de un expediente puntual (mencione o no N° SAC cuando hay caso activo, "
    "ej. 'Hola Max quiero informacion del caso 625.013', 'Pasame el telefono del 625013', 'Que hago en ese caso?'). "
    "Extrae tambien numero_contacto_sac si aparece (ej. 625.013) y numeros_parada si elige paradas. "
    "Responde estrictamente JSON con claves: intencion, numero_contacto_sac, numeros_parada, confianza."
)


@dataclass
class ResultadoEnrutamiento:
    """Salida estructurada del AgenteEnrutadorDeMensajes."""

    intencion: str
    numero_contacto_sac: str | None = None
    numeros_parada: list[str] = field(default_factory=list)
    modelo_ia: str = "deterministico"
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    latencia_ms: int = 0
    estado_traza: str = "exito"
    mensaje_error: str | None = None


class AgenteEnrutadorDeMensajes:
    """Agente 1: clasifica intencion con minimo presupuesto de tokens y respaldo deterministico."""

    NOMBRE_AGENTE = "AgenteEnrutadorDeMensajes"
    INTENCIONES_VALIDAS = {
        "pedir_ruta",
        "tomar_casos",
        "consultar_caso",
        "reportar_cierre",
        "gestionar_revision",
        "ayuda_general",
    }

    def __init__(
        self,
        proveedor_ia: PuertoProveedorIA,
        disyuntor: DisyuntorProveedorIA,
    ) -> None:
        self.proveedor_ia = proveedor_ia
        self.disyuntor = disyuntor

    async def clasificar(
        self,
        contenido_texto: str,
        tiene_media: bool = False,
        tiene_ubicacion: bool = False,
        tiene_ruta_reciente: bool = False,
        tiene_caso_activo: bool = False,
        caso_activo_sac: str | None = None,
        flujo_ruta_activo: bool = False,
    ) -> ResultadoEnrutamiento:
        inicio = time.perf_counter()

        # Si el mensaje trae foto o ubicacion sin ambiguedad, resolvemos en 0 tokens
        if tiene_media:
            sac = self._extraer_nro_sac(contenido_texto)
            return ResultadoEnrutamiento(
                intencion="reportar_cierre",
                numero_contacto_sac=sac,
                modelo_ia="regla_directa_media_0_tokens",
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        if tiene_ubicacion and not contenido_texto.strip():
            return ResultadoEnrutamiento(
                intencion="pedir_ruta",
                modelo_ia="regla_directa_ubicacion_0_tokens",
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        texto_norm_directo = normalizar_texto_clave(contenido_texto).strip(" .!¡¿?")
        palabras_directo = texto_norm_directo.split()
        contiene_cierre_explicito = self._contiene_palabra_cierre(texto_norm_directo)
        sac_directo = self._extraer_nro_sac(contenido_texto)
        paradas_directo = self._extraer_numeros_parada(contenido_texto, sac_directo)

        # Regla directa 0-tokens para 'tomar_casos' (evita fallos LLM en 'Tomamos 1', 'Tomamos todos', etc.)
        if (
            not contiene_cierre_explicito
            and re.search(
                r"\b(tomamos|tomo|agarro|agarramos|tomar todos|asigname)\b",
                texto_norm_directo,
            )
            and (
                bool(paradas_directo)
                or "todos" in texto_norm_directo
                or sac_directo is not None
                or "parada" in texto_norm_directo
            )
        ):
            paradas_final = (
                ["TODOS"]
                if "todos" in texto_norm_directo and not paradas_directo
                else paradas_directo
            )
            return ResultadoEnrutamiento(
                intencion="tomar_casos",
                numero_contacto_sac=sac_directo,
                numeros_parada=paradas_final,
                modelo_ia="regla_directa_tomar_casos_0_tokens",
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        # Regla directa 0-tokens para consulta puntual cuando hay un N° SAC explicito sin cierre ni revision
        if sac_directo is not None and not contiene_cierre_explicito and not self._contiene_senal_revision(texto_norm_directo):
            return ResultadoEnrutamiento(
                intencion="consultar_caso",
                numero_contacto_sac=sac_directo,
                modelo_ia="regla_directa_consulta_sac_0_tokens",
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        es_comando_corto_flujo = (
            flujo_ruta_activo
            and not contiene_cierre_explicito
            and 1 <= len(palabras_directo) <= 5
            and (
                texto_norm_directo in COMANDOS_DIRECTOS_FLUJO_RUTA
                or any(
                    texto_norm_directo.startswith(cmd)
                    for cmd in COMANDOS_DIRECTOS_FLUJO_RUTA
                )
            )
        )
        es_pedido_listado_filtrado = (
            not contiene_cierre_explicito
            and sac_directo is None
            and any(
                v in texto_norm_directo
                for v in (
                    "mostrame",
                    "listame",
                    "listar",
                    "pasame la lista",
                    "lista de",
                    "ver todos los barrios",
                    "todos los barrios",
                )
            )
            and any(
                o in texto_norm_directo
                for o in ("barrios", "categorias", "esta categoria", "esa categoria", "ese barrio", "este barrio")
            )
        )
        if texto_norm_directo.startswith(("barrio:", "categoria:")) or es_comando_corto_flujo or es_pedido_listado_filtrado:
            return ResultadoEnrutamiento(
                intencion="pedir_ruta",
                modelo_ia="regla_directa_flujo_ruta_0_tokens",
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
            )

        respuesta_ia, degradado, error_msg = await self.disyuntor.ejecutar_con_respaldo(
            lambda: self.proveedor_ia.generar_json_estructurado(
                instruccion_sistema=INSTRUCCION_ENRUTADOR,
                mensaje_usuario=(
                    f"Mensaje del jefe: {contenido_texto}\n"
                    f"Contexto: ruta_reciente={'si' if tiene_ruta_reciente else 'no'}, "
                    f"flujo_ruta_activo={'si' if flujo_ruta_activo else 'no'}, "
                    f"caso_activo={caso_activo_sac or 'ninguno'}"
                ),
            )
        )

        if not degradado and respuesta_ia is not None:
            datos = respuesta_ia.datos_estructurados
            intencion = str(datos.get("intencion") or "").strip()
            if intencion in self.INTENCIONES_VALIDAS:
                sac_ia = datos.get("numero_contacto_sac")
                paradas_ia = datos.get("numeros_parada") or []
                return ResultadoEnrutamiento(
                    intencion=intencion,
                    numero_contacto_sac=str(sac_ia).strip() if sac_ia else self._extraer_nro_sac(contenido_texto),
                    numeros_parada=[str(x).strip() for x in paradas_ia if str(x).strip()],
                    modelo_ia=respuesta_ia.modelo_utilizado,
                    tokens_entrada=respuesta_ia.tokens_entrada,
                    tokens_salida=respuesta_ia.tokens_salida,
                    costo_usd=calcular_costo_estimado_usd(
                        respuesta_ia.tokens_entrada, respuesta_ia.tokens_salida
                    ),
                    latencia_ms=respuesta_ia.latencia_ms,
                    estado_traza="exito",
                )

        # Respaldo deterministico (0 tokens o modo degradado)
        latencia_ms = int((time.perf_counter() - inicio) * 1000)
        fallback = self.clasificar_deterministico(
            contenido_texto=contenido_texto,
            tiene_ruta_reciente=tiene_ruta_reciente,
            tiene_caso_activo=tiene_caso_activo,
            caso_activo_sac=caso_activo_sac,
            flujo_ruta_activo=flujo_ruta_activo,
        )
        fallback.latencia_ms = latencia_ms
        fallback.estado_traza = "degradado" if degradado else "exito"
        fallback.mensaje_error = error_msg
        return fallback

    @staticmethod
    def _contiene_palabra_cierre(texto_norm: str) -> bool:
        return any(
            re.search(rf"\b{re.escape(frase)}\b", texto_norm)
            for frase in PALABRAS_CIERRE_EXPLICITO
        )

    @staticmethod
    def _contiene_senal_revision(texto_norm: str) -> bool:
        senales = (
            "revision",
            "sin vehiculo",
            "sin movilidad",
            "sin movil",
            "sin camioneta",
            "sin auto",
            "no tenemos vehiculo",
            "no tenemos movilidad",
            "no tenemos camioneta",
            "no tenemos movil",
            "andamos sin",
            "sin telefono",
            "falta de telefono",
            "falta telefono",
            "no pudimos ubicar",
            "no se pudo ubicar",
            "inubicable",
            "direccion inexistente",
            "no existe la direccion",
            "domicilio inexistente",
            "caso duplicado",
            "reclamo duplicado",
            "reactivar",
            "reactiva",
        )
        return any(s in (texto_norm or "") for s in senales)

    @classmethod
    def clasificar_deterministico(
        cls,
        contenido_texto: str,
        tiene_ruta_reciente: bool = False,
        tiene_caso_activo: bool = False,
        caso_activo_sac: str | None = None,
        flujo_ruta_activo: bool = False,
    ) -> ResultadoEnrutamiento:
        texto_norm = normalizar_texto_clave(contenido_texto)
        sac = cls._extraer_nro_sac(contenido_texto)
        numeros_parada = cls._extraer_numeros_parada(contenido_texto, sac)

        if cls._contiene_senal_revision(texto_norm):
            return ResultadoEnrutamiento(
                intencion="gestionar_revision",
                numero_contacto_sac=sac,
                modelo_ia="respaldo_deterministico",
            )

        if sac is None and any(
            f in texto_norm
            for f in (
                "llegaron hoy",
                "entraron hoy",
                "ingresaron hoy",
                "cargaron hoy",
                "subieron hoy",
                "casos de hoy",
                "casos hoy",
                "casos llegaron",
                "casos entraron",
                "casos ingresaron",
                "cuantos casos",
                "que casos entraron",
                "que casos llegaron",
                "que casos ingresaron",
                "que llego hoy",
                "que entro hoy",
                "que ingreso hoy",
            )
        ):
            return ResultadoEnrutamiento(
                intencion="ayuda_general",
                modelo_ia="respaldo_deterministico",
            )

        if cls._contiene_palabra_cierre(texto_norm):
            return ResultadoEnrutamiento(
                intencion="reportar_cierre",
                numero_contacto_sac=sac,
                modelo_ia="respaldo_deterministico",
            )

        palabras_consulta = (
            "consulta",
            "consultar",
            "datos",
            "detalle",
            "detalles",
            "telefono",
            "direccion",
            "ubicacion",
            "mapa",
            "barrio",
            "protocolo",
            "recomendacion",
            "recomendas",
            "que hago",
            "como procedo",
            "urgente",
            "urgencia",
            "relato",
            "denuncia",
            "ficha",
            "info ",
            "informacion",
            "expediente",
            "caso",
        )

        palabras_tomar = (
            "tomo",
            "tomamos",
            "agarro",
            "llevo",
            "vamos con",
            "asigname",
            "en proceso",
            "parada",
            "todos los casos",
            "tomar todos",
        )
        if any(p in texto_norm for p in palabras_tomar) or (
            tiene_ruta_reciente
            and (numeros_parada or "todos" in texto_norm)
            and len(texto_norm) <= 45
            and "?" not in contenido_texto
            and not any(p in texto_norm for p in palabras_consulta)
            and not flujo_ruta_activo
        ):
            if "todos" in texto_norm and not numeros_parada:
                numeros_parada = ["TODOS"]
            return ResultadoEnrutamiento(
                intencion="tomar_casos",
                numero_contacto_sac=sac,
                numeros_parada=numeros_parada,
                modelo_ia="respaldo_deterministico",
            )

        frases_analisis_operativo = (
            "tiene mas",
            "tienen mas",
            "mas urgencias",
            "mas casos",
            "mas afectado",
            "mas afectada",
            "mas concentrado",
            "mas concentrada",
            "mas demanda",
            "mas demandado",
            "donde conviene",
            "donde me conviene",
            "que zona esta",
            "que barrio esta",
            "que barrio conviene",
            "cual barrio",
            "cual categoria",
            "que categoria tiene",
            "optimizar tiempo",
            "abarcar mas",
            "abarcar mayor",
            "en que barrio hay",
            "donde hay mas",
        )
        comandos_ruta_directa = (
            "armame",
            "ruta",
            "recorrido",
            "itinerario",
            "barrio:",
            "categoria:",
            "solo urgencias",
            "ver barrios",
            "ver categorias",
            "por barrio",
            "por categoria",
            "todos los barrios",
            "lista de esa categoria",
            "lista de esta categoria",
            "barrios que concentran",
            "barrios donde esta",
            "barrios en donde esta",
            "mostrame los barrios",
            "mostrame todos los barrios",
            "mostrame las categorias",
            "listame",
            "listar barrios",
            "listar categorias",
            "categorias de ese barrio",
            "categorias de este barrio",
            "barrios con mas urgencias",
            "barrios con urgencias",
        )
        if (
            sac is None
            and any(f in texto_norm for f in frases_analisis_operativo)
            and not any(k in texto_norm for k in comandos_ruta_directa)
        ):
            return ResultadoEnrutamiento(
                intencion="ayuda_general",
                modelo_ia="respaldo_deterministico_analisis",
            )

        palabras_ruta = (
            "ruta",
            "recorrido",
            "casos hoy",
            "casos tenemos",
            "que tenemos",
            "que casos hay",
            "armame",
            "itinerario",
            "agenda de hoy",
            "orden de visita",
            "por barrio",
            "ruta general",
            "por categoria",
            "solo urgencias",
            "urgencias por barrio",
            "urgencias por categoria",
            "urgencias hoy",
            "ver barrios",
            "ver categorias",
            "todos los barrios",
            "lista de esa categoria",
            "lista de esta categoria",
            "barrios que concentran",
            "barrios donde esta",
            "barrios en donde esta",
            "mostrame los barrios",
            "mostrame todos los barrios",
            "mostrame las categorias",
            "listame",
            "listar barrios",
            "listar categorias",
            "categorias de ese barrio",
            "categorias de este barrio",
            "barrios con mas urgencias",
            "barrios con urgencias",
        )
        if texto_norm.startswith(("barrio:", "categoria:")) or any(
            p in texto_norm for p in palabras_ruta
        ):
            return ResultadoEnrutamiento(
                intencion="pedir_ruta",
                numero_contacto_sac=sac,
                modelo_ia="respaldo_deterministico",
            )

        if sac is not None or any(p in texto_norm for p in palabras_consulta) or re.search(
            r"\binfo\b", texto_norm
        ):
            return ResultadoEnrutamiento(
                intencion="consultar_caso",
                numero_contacto_sac=sac,
                modelo_ia="respaldo_deterministico",
            )

        saludos_o_ayuda = (
            "hola",
            "buen dia",
            "buenas tardes",
            "buenas noches",
            "buenas",
            "gracias",
            "muchas gracias",
            "chau",
            "adios",
            "nos vemos",
            "hasta manana",
            "listo por hoy",
            "como estas",
            "todo bien",
            "ya salimos",
            "en camino",
            "estoy saliendo",
            "ya llegamos",
            "lluvia",
            "llueve",
            "suspendemos",
            "ayuda",
            "menu",
            "como te llamas",
            "tu nombre",
            "quien sos",
            "que podes hacer",
            "que haces",
        )
        if texto_norm in {"max", "max?"}:
            return ResultadoEnrutamiento(
                intencion="ayuda_general",
                modelo_ia="respaldo_deterministico",
            )
        # En flujo_ruta_activo solo interpretar respuestas breves tipo nombre de barrio/categoria,
        # nunca relatos o mensajes largos de terreno.
        if (
            flujo_ruta_activo
            and len(texto_norm) >= 3
            and len(texto_norm.split()) <= 4
            and not any(s in texto_norm for s in saludos_o_ayuda)
        ):
            return ResultadoEnrutamiento(
                intencion="pedir_ruta",
                numero_contacto_sac=sac,
                modelo_ia="respaldo_deterministico_flujo_ruta",
            )

        if (
            tiene_caso_activo
            and len(texto_norm) >= 4
            and not any(s in texto_norm for s in saludos_o_ayuda)
        ):
            return ResultadoEnrutamiento(
                intencion="consultar_caso",
                numero_contacto_sac=sac or caso_activo_sac,
                modelo_ia="respaldo_deterministico_contexto_activo",
            )

        return ResultadoEnrutamiento(
            intencion="ayuda_general",
            modelo_ia="respaldo_deterministico",
        )

    @staticmethod
    def _extraer_nro_sac(texto: str) -> str | None:
        coincidencia = PATRON_NRO_SAC.search(texto or "")
        if not coincidencia:
            return None
        valor = coincidencia.group(1)
        if len(valor) == 6 and valor.isdigit():
            return f"{valor[:3]}.{valor[3:]}"
        return valor

    @staticmethod
    def _extraer_numeros_parada(texto: str, sac_encontrado: str | None) -> list[str]:
        limpio = texto or ""
        if sac_encontrado:
            limpio = limpio.replace(sac_encontrado, " ")
        return PATRON_NUMEROS_PARADA.findall(limpio)
