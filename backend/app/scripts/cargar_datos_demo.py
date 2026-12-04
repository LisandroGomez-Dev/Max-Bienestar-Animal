import asyncio
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dominio.modelos.catalogos import (
    Barrio,
    CategoriaProblema,
    ConfiguracionSistema,
    EstadoReclamo,
)
from app.dominio.modelos.operacion_campo import VisitaCampo
from app.dominio.modelos.reclamo import HistorialEstadoReclamo, Reclamo
from app.nucleo.base_datos import inicializar_esquema_local, obtener_motor_y_fabrica
from app.nucleo.configuracion import obtener_configuracion


ESTADOS_BASE = [
    ("pendiente", "Pendiente", 1),
    ("en_proceso", "En proceso", 2),
    ("en_revision", "En revisión", 3),
    ("solucionado", "Solucionado", 4),
]

CATEGORIAS_BASE = [
    (
        "Razas Peligrosas",
        "razas-peligrosas",
        10,
        "Prioridad maxima. Verificar animales sueltos sin bozal ni correa en via publica, identificar propietario, labrar acta de intimacion y evaluar riesgo inmediato.",
    ),
    (
        "Animal herido en vía pública",
        "animal-herido-via-publica",
        9,
        "Evaluar estado clinico inicial, asegurar perimetro para evitar accidentes y coordinar traslado veterinario urgente.",
    ),
    (
        "Maltrato animal",
        "maltrato-animal",
        8,
        "Constatar condiciones de alojamiento, agua, alimentacion, cadena corta o lesiones visibles. Documentar con descripcion detallada y fotos opcionales segun Ley 14.346.",
    ),
    (
        "Perro mordedor / Agresión",
        "perro-mordedor-agresion",
        8,
        "Verificar situacion de mordedura o amenaza, solicitar libreta antirrabica del propietario y notificar observacion antirrabica obligatoria.",
    ),
    (
        "Abandono de animales",
        "abandono-animales",
        6,
        "Constatar presencia de animales sin resguardo ni responsables en domicilio o via publica y registrar testigos si los hubiera.",
    ),
    (
        "Venta ilegal de fauna / animales",
        "venta-ilegal-animales",
        7,
        "Verificar comercializacion irregular en via publica o domicilio, identificar especies y dar intervencion correspondiente.",
    ),
]

BARRIOS_BASE = [
    ("GALVAN", "galvan", -27.48505, -58.85161),
    ("LAS MIL VIVIENDAS", "las mil viviendas", -27.48890, -58.81850),
    ("LOMAS", "lomas", -27.47920, -58.78640),
    ("DR. MONTAÑA", "dr montana", -27.51889, -58.79011),
    ("CENTRO", "centro", -27.46921, -58.83063),
    ("SAN MARTIN", "san martin", -27.47480, -58.83650),
    ("CAMBA CUA", "camba cua", -27.46480, -58.84210),
    ("MOLINA PUNTA", "molina punta", -27.44250, -58.78890),
    ("LAGUNA SECA", "laguna seca", -27.48650, -58.80120),
    ("SAN GERONIMO", "san geronimo", -27.47120, -58.80450),
    ("17 DE AGOSTO", "17 de agosto", -27.49850, -58.80210),
    ("INDEPENDENCIA", "independencia", -27.50320, -58.82840),
]

CONFIGURACIONES_BASE = [
    (
        "base_operativa_ubicacion",
        {
            "direccion": "Base Operativa Bienestar Animal - Corrientes Capital",
            "latitud": -27.46921,
            "longitud": -58.83063,
        },
        "Punto de partida configurable por el equipo para el calculo diario de rutas",
    ),
    (
        "meta_resolucion_mensual_pct",
        {"valor": 80},
        "Porcentaje objetivo de resolucion mensual",
    ),
    (
        "sla_respuesta_inmediata_horas",
        {"valor": 24},
        "Objetivo maximo en horas para casos de Respuesta Inmediata",
    ),
    (
        "estado_suscripcion_servicio",
        {"estado": "activo", "motivo": "Servicio operativo habilitado"},
        "Interruptor de gobernanza SaaS",
    ),
]


async def inicializar_catalogos_base(sesion: AsyncSession) -> None:
    """Inserta de forma idempotente estados, categorias, barrios y configuracion base."""
    for codigo, nombre, orden in ESTADOS_BASE:
        existe = await sesion.execute(
            select(EstadoReclamo).where(EstadoReclamo.codigo == codigo)
        )
        if existe.scalar_one_or_none() is None:
            sesion.add(
                EstadoReclamo(codigo=codigo, nombre_visible=nombre, orden_visual=orden)
            )

    for nombre, slug, peso, guia in CATEGORIAS_BASE:
        existe = await sesion.execute(
            select(CategoriaProblema).where(CategoriaProblema.slug == slug)
        )
        if existe.scalar_one_or_none() is None:
            sesion.add(
                CategoriaProblema(
                    nombre=nombre,
                    slug=slug,
                    peso_prioridad=peso,
                    guia_protocolo=guia,
                )
            )

    for nombre, norm, lat, lng in BARRIOS_BASE:
        existe = await sesion.execute(
            select(Barrio).where(Barrio.nombre_normalizado == norm)
        )
        if existe.scalar_one_or_none() is None:
            sesion.add(
                Barrio(
                    nombre=nombre,
                    nombre_normalizado=norm,
                    latitud_centroide=lat,
                    longitud_centroide=lng,
                )
            )

    for clave, valor, desc in CONFIGURACIONES_BASE:
        existe = await sesion.execute(
            select(ConfiguracionSistema).where(ConfiguracionSistema.clave == clave)
        )
        if existe.scalar_one_or_none() is None:
            sesion.add(
                ConfiguracionSistema(clave=clave, valor_json=valor, descripcion=desc)
            )

    await sesion.commit()


async def cargar_dataset_demo_realista(sesion: AsyncSession, cantidad_historicos: int = 356) -> int:
    """Genera 6 meses de datos realistas + los 4 casos reales de las capturas del SAC."""
    await inicializar_catalogos_base(sesion)

    total_actual = int(
        (await sesion.execute(select(func.count(Reclamo.id)))).scalar_one() or 0
    )
    if total_actual > 0:
        return 0

    estados = {
        e.codigo: e
        for e in (await sesion.execute(select(EstadoReclamo))).scalars().all()
    }
    categorias = list((await sesion.execute(select(CategoriaProblema))).scalars().all())
    cat_por_nombre = {c.nombre: c for c in categorias}
    barrios = list((await sesion.execute(select(Barrio))).scalars().all())
    barrio_por_nombre = {b.nombre: b for b in barrios}

    ahora = datetime.now(timezone.utc)

    # 1. Los 4 casos exactos visibles en las capturas del sistema SAC
    casos_reales_capturas = [
        {
            "numero_contacto_sac": "623.419",
            "fecha_hora_contacto": ahora - timedelta(days=13),
            "categoria": cat_por_nombre["Maltrato animal"],
            "descripcion_ciudadano": "La ciudadana manifiesta la venta de loros en mal estado, desnutridos.",
            "barrio": barrio_por_nombre["GALVAN"],
            "calle": "PAGO LARGO",
            "altura": "2576",
            "datos_adicionales_ubicacion": "-27.485053612048947, -58.8516106558240 teléfono: 5493794115076",
            "telefono_extraido": "5493794115076",
            "latitud": -27.4850536,
            "longitud": -58.8516106,
            "precision_ubicacion": "exacta_sac",
            "requiere_respuesta_inmediata": True,
            "cantidad_reiterados": 0,
            "estado": estados["pendiente"],
        },
        {
            "numero_contacto_sac": "625.714",
            "fecha_hora_contacto": ahora - timedelta(days=1, hours=2),
            "categoria": cat_por_nombre["Maltrato animal"],
            "descripcion_ciudadano": "Perro que llora y vive encerrado no le dan comida, observo que esta en mal estado.",
            "barrio": barrio_por_nombre["LAS MIL VIVIENDAS"],
            "calle": "CALINGASTA",
            "altura": "2200",
            "datos_adicionales_ubicacion": "mz n casa 16",
            "telefono_extraido": None,
            "latitud": barrio_por_nombre["LAS MIL VIVIENDAS"].latitud_centroide,
            "longitud": barrio_por_nombre["LAS MIL VIVIENDAS"].longitud_centroide,
            "precision_ubicacion": "centroide_barrio",
            "requiere_respuesta_inmediata": True,
            "cantidad_reiterados": 0,
            "estado": estados["pendiente"],
        },
        {
            "numero_contacto_sac": "625.650",
            "fecha_hora_contacto": ahora - timedelta(days=1, hours=4),
            "categoria": cat_por_nombre["Maltrato animal"],
            "descripcion_ciudadano": "Perro mordedor robusto color oscuro mestizo en la via publica.",
            "barrio": barrio_por_nombre["LOMAS"],
            "calle": "MIGUEL SUSSINI",
            "altura": "S/N",
            "datos_adicionales_ubicacion": "SRA MARIA ROMERO 3795328687. pablo sexto y sussini barrio lomas. perro mordedor.",
            "telefono_extraido": "3795328687",
            "latitud": barrio_por_nombre["LOMAS"].latitud_centroide,
            "longitud": barrio_por_nombre["LOMAS"].longitud_centroide,
            "precision_ubicacion": "centroide_barrio",
            "requiere_respuesta_inmediata": True,
            "cantidad_reiterados": 1,
            "estado": estados["pendiente"],
        },
        {
            "numero_contacto_sac": "625.619",
            "fecha_hora_contacto": ahora - timedelta(days=1, hours=6),
            "categoria": cat_por_nombre["Razas Peligrosas"],
            "descripcion_ciudadano": "El ciudadano manifiesta que hay duenos de perros pitbull irresponsables y los dejan salir sin bozal ni correa corta; atacaron a otro perro en via publica.",
            "barrio": barrio_por_nombre["DR. MONTAÑA"],
            "calle": "CALLE N° 518",
            "altura": "S/N",
            "datos_adicionales_ubicacion": "calle 518 y Roberto Giusti del Barrio Dr. Montana -27.5188889, -58.7901135",
            "telefono_extraido": None,
            "latitud": -27.5188889,
            "longitud": -58.7901135,
            "precision_ubicacion": "exacta_sac",
            "requiere_respuesta_inmediata": True,
            "cantidad_reiterados": 2,
            "estado": estados["pendiente"],
        },
    ]

    insertados = 0
    for c in casos_reales_capturas:
        rec = Reclamo(
            numero_contacto_sac=c["numero_contacto_sac"],
            fecha_hora_contacto=c["fecha_hora_contacto"],
            categoria_problema_id=c["categoria"].id,
            descripcion_ciudadano=c["descripcion_ciudadano"],
            barrio_id=c["barrio"].id,
            calle=c["calle"],
            altura=c["altura"],
            datos_adicionales_ubicacion=c["datos_adicionales_ubicacion"],
            telefono_extraido=c["telefono_extraido"],
            latitud=c["latitud"],
            longitud=c["longitud"],
            precision_ubicacion=c["precision_ubicacion"],
            requiere_respuesta_inmediata=c["requiere_respuesta_inmediata"],
            cantidad_reiterados=c["cantidad_reiterados"],
            estado_reclamo_id=c["estado"].id,
        )
        sesion.add(rec)
        await sesion.flush()
        sesion.add(
            HistorialEstadoReclamo(
                reclamo_id=rec.id,
                estado_anterior_id=None,
                estado_nuevo_id=c["estado"].id,
                origen_cambio="importacion_sac",
                observacion="Caso real de muestra SAC.",
                cambiado_en=c["fecha_hora_contacto"],
            )
        )
        insertados += 1

    # 2. Historico de 6 meses (~356 casos adicionales)
    rng = random.Random(2026)
    calles_ejemplo = [
        "Av. Maipu",
        "Av. Independencia",
        "Av. 3 de Abril",
        "Av. Cazadores Correntinos",
        "Av. Armenia",
        "Av. Pedro Ferre",
        "Junin",
        "San Lorenzo",
        "Av. Raul Alfonsin",
        "Las Heras",
    ]
    descripciones_ejemplo = [
        "Animal atado con cadena corta sin sombra ni agua visible.",
        "Can suelto agresivo en esquina escolar sin bozal.",
        "Perro atropellado con dificultad para caminar en vereda.",
        "Vecino denuncia falta de alimento y resguardo ante lluvias.",
        "Presunta tenencia irresponsable de dos perros de raza peligrosa.",
    ]

    for i in range(cantidad_historicos):
        dias_atras = rng.randint(0, 175)
        fecha_contacto = ahora - timedelta(days=dias_atras, hours=rng.randint(0, 12))
        barrio = rng.choice(barrios)
        categoria = rng.choices(
            categorias, weights=[20, 15, 38, 12, 10, 5], k=1
        )[0]
        lat = (barrio.latitud_centroide or -27.47) + rng.uniform(-0.006, 0.006)
        lng = (barrio.longitud_centroide or -58.82) + rng.uniform(-0.006, 0.006)

        if dias_atras > 20:
            cod_estado = rng.choices(["solucionado", "pendiente", "en_revision"], weights=[82, 13, 5], k=1)[0]
        elif dias_atras > 4:
            cod_estado = rng.choices(["solucionado", "en_proceso", "pendiente"], weights=[68, 16, 16], k=1)[0]
        else:
            cod_estado = rng.choices(["pendiente", "en_proceso", "solucionado"], weights=[55, 25, 20], k=1)[0]

        estado_obj = estados[cod_estado]
        nro_sac = f"62{1000 + i}"
        nro_formateado = f"{nro_sac[:3]}.{nro_sac[3:]}"
        enviado_sac = None
        if cod_estado == "solucionado" and dias_atras > 3:
            enviado_sac = fecha_contacto + timedelta(hours=rng.randint(8, 48))

        rec = Reclamo(
            numero_contacto_sac=f"{nro_formateado}-{i:03d}" if i > 0 else "620.999",
            fecha_hora_contacto=fecha_contacto,
            categoria_problema_id=categoria.id,
            descripcion_ciudadano=rng.choice(descripciones_ejemplo),
            barrio_id=barrio.id,
            calle=rng.choice(calles_ejemplo),
            altura=str(rng.randint(100, 3900)),
            datos_adicionales_ubicacion=f"{lat:.6f}, {lng:.6f}",
            telefono_extraido=f"3794{rng.randint(100000, 999999)}",
            latitud=lat,
            longitud=lng,
            precision_ubicacion="exacta_sac",
            requiere_respuesta_inmediata=rng.random() < 0.25,
            cantidad_reiterados=rng.choices([0, 1, 2, 3], weights=[72, 18, 7, 3], k=1)[0],
            estado_reclamo_id=estado_obj.id,
            enviado_a_sac_en=enviado_sac,
        )
        sesion.add(rec)
        await sesion.flush()

        sesion.add(
            HistorialEstadoReclamo(
                reclamo_id=rec.id,
                estado_anterior_id=None,
                estado_nuevo_id=estados["pendiente"].id,
                origen_cambio="importacion_sac",
                observacion="Ingreso historico SAC.",
                cambiado_en=fecha_contacto,
            )
        )
        if cod_estado == "solucionado":
            fecha_cierre = fecha_contacto + timedelta(hours=rng.randint(4, 36))
            sesion.add(
                HistorialEstadoReclamo(
                    reclamo_id=rec.id,
                    estado_anterior_id=estados["pendiente"].id,
                    estado_nuevo_id=estado_obj.id,
                    origen_cambio="agente_whatsapp",
                    observacion="Cierre confirmado por el jefe de equipo.",
                    cambiado_en=fecha_cierre,
                )
            )
            sesion.add(
                VisitaCampo(
                    reclamo_id=rec.id,
                    iniciada_en=fecha_contacto + timedelta(hours=2),
                    finalizada_en=fecha_cierre,
                    descripcion_resolucion="Se realizo inspeccion presencial en domicilio, constatando situacion y labrando acta de seguimiento.",
                    resumen_plan_entrega=f"PLAN DE ENTREGA - RECLAMO N° {rec.numero_contacto_sac}",
                    confirmado_por_jefe_en=fecha_cierre,
                    mensaje_confirmacion_jefe="Confirmado",
                    estado_visita="confirmada",
                )
            )
        insertados += 1

    await sesion.commit()
    return insertados


async def _ejecutar_cli() -> None:
    config = obtener_configuracion()
    motor, fabrica = obtener_motor_y_fabrica()
    if not config.es_postgresql:
        await inicializar_esquema_local(motor)
    async with fabrica() as sesion:
        cantidad = await cargar_dataset_demo_realista(sesion)
        print(f"Datos demo cargados correctamente. Registros creados: {cantidad}")
    await motor.dispose()


if __name__ == "__main__":
    asyncio.run(_ejecutar_cli())
