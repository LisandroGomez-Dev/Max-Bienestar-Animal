import asyncio
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dominio.modelos.catalogos import Barrio, CategoriaProblema, EstadoReclamo
from app.dominio.modelos.reclamo import HistorialEstadoReclamo, Reclamo
from app.nucleo.base_datos import inicializar_esquema_local, obtener_motor_y_fabrica
from app.nucleo.cache_memoria import invalidar_prefijo_cache
from app.nucleo.configuracion import obtener_configuracion
from app.scripts.cargar_datos_demo import inicializar_catalogos_base


# Distribucion disenada para probar rutas por barrio, concentracion por categoria y urgencias:
# (barrio_nombre, categoria_nombre, total_casos, cantidad_urgentes) -> Total: 96 casos (30 urgentes)
DISTRIBUCION_CASOS_DEMO: list[tuple[str, str, int, int]] = [
    # LAS MIL VIVIENDAS (+16 casos, 7 urgentes) - foco principal en Maltrato y Animal herido
    ("LAS MIL VIVIENDAS", "Maltrato animal", 8, 3),
    ("LAS MIL VIVIENDAS", "Animal herido en vía pública", 5, 3),
    ("LAS MIL VIVIENDAS", "Razas Peligrosas", 3, 1),
    # CENTRO (+13 casos, 5 urgentes) - foco principal en Venta ilegal y Animal herido
    ("CENTRO", "Venta ilegal de fauna / animales", 6, 2),
    ("CENTRO", "Animal herido en vía pública", 4, 2),
    ("CENTRO", "Maltrato animal", 3, 1),
    # LAGUNA SECA (+10 casos, 4 urgentes) - foco en Abandono y Perro mordedor
    ("LAGUNA SECA", "Abandono de animales", 6, 1),
    ("LAGUNA SECA", "Perro mordedor / Agresión", 4, 3),
    # DR. MONTAÑA (+10 casos, 5 urgentes) - foco principal en Razas Peligrosas
    ("DR. MONTAÑA", "Razas Peligrosas", 6, 4),
    ("DR. MONTAÑA", "Perro mordedor / Agresión", 4, 1),
    # GALVAN (+10 casos, 4 urgentes)
    ("GALVAN", "Maltrato animal", 5, 2),
    ("GALVAN", "Animal herido en vía pública", 3, 2),
    ("GALVAN", "Abandono de animales", 2, 0),
    # PONCE (+7 casos, 2 urgentes)
    ("PONCE", "Abandono de animales", 3, 0),
    ("PONCE", "Maltrato animal", 2, 1),
    ("PONCE", "Razas Peligrosas", 2, 1),
    # SAN MARTIN (+6 casos, 1 urgente)
    ("SAN MARTIN", "Maltrato animal", 2, 0),
    ("SAN MARTIN", "Perro mordedor / Agresión", 2, 1),
    ("SAN MARTIN", "Venta ilegal de fauna / animales", 2, 0),
    # CAMBA CUA (+6 casos, 1 urgente)
    ("CAMBA CUA", "Venta ilegal de fauna / animales", 3, 0),
    ("CAMBA CUA", "Abandono de animales", 2, 0),
    ("CAMBA CUA", "Animal herido en vía pública", 1, 1),
    # LOMAS (+6 casos, 1 urgente)
    ("LOMAS", "Perro mordedor / Agresión", 3, 1),
    ("LOMAS", "Maltrato animal", 2, 0),
    ("LOMAS", "Razas Peligrosas", 1, 0),
    # INDEPENDENCIA (+4 casos, 0 urgentes)
    ("INDEPENDENCIA", "Abandono de animales", 2, 0),
    ("INDEPENDENCIA", "Maltrato animal", 2, 0),
    # 17 DE AGOSTO (+4 casos, 0 urgentes)
    ("17 DE AGOSTO", "Perro mordedor / Agresión", 2, 0),
    ("17 DE AGOSTO", "Razas Peligrosas", 2, 0),
    # MOLINA PUNTA (+4 casos, 0 urgentes)
    ("MOLINA PUNTA", "Abandono de animales", 2, 0),
    ("MOLINA PUNTA", "Animal herido en vía pública", 2, 0),
]

CALLES_POR_BARRIO: dict[str, list[str]] = {
    "LAS MIL VIVIENDAS": ["Calingasta", "Av. Cosquin", "Av. Paysandu", "Av. Patagonia", "El Maestro"],
    "CENTRO": ["Junin", "San Lorenzo", "9 de Julio", "Salta", "Catamarca", "Irigoien"],
    "LAGUNA SECA": ["Av. Medrano", "Av. Cazadores Correntinos", "Larrea", "Sussini"],
    "DR. MONTAÑA": ["Calle N° 518", "Roberto Giusti", "Av. Maipu", "Larratea"],
    "GALVAN": ["Pago Largo", "Hernandarias", "Gobernador Velazco", "Lamadrid"],
    "PONCE": ["Cesar Alvarez", "Av. Libertad", "Los Horneros", "R. P. 5"],
    "SAN MARTIN": ["San Martin", "Bolivar", "Av. Teniente Ibanez", "Guemes"],
    "CAMBA CUA": ["Costanera General San Martin", "Pellegrini", "25 de Mayo", "Chaco"],
    "LOMAS": ["Miguel Sussini", "Pablo Sexto", "Av. Centenario", "Rio Negro"],
    "INDEPENDENCIA": ["Av. Independencia", "Las Piedras", "Irala", "Chacabuco"],
    "17 DE AGOSTO": ["Av. Cazadores Correntinos", "Sanchez de Bustamante", "Milan", "Madrid"],
    "MOLINA PUNTA": ["Las Margaritas", "Los Tulipanes", "Av. Pedro Benjamin Serrano", "Las Camelias"],
}

RELATOS_POR_CATEGORIA: dict[str, list[str]] = {
    "Maltrato animal": [
        "Perro atado todo el día con cadena corta al rayo del sol y sin recipiente de agua.",
        "Denuncian encierro prolongado en balcón con signos visibles de desnutrición.",
        "Vecinos reportan golpes reiterados y animal herido en el patio delantero.",
        "Dos canes sin refugio ante lluvias, en estado de abandono sanitario.",
    ],
    "Animal herido en vía pública": [
        "Perro atropellado sobre el cordón de la vereda, no puede apoyar una pata trasera.",
        "Can lesionado con corte profundo cerca de la plaza, asustado pero dócil.",
        "Animal caído en zanja con posible fractura, vecinos lo resguardan temporalmente.",
    ],
    "Razas Peligrosas": [
        "Dos perros tipo pitbull salen a la vía pública cada vez que abren el portón sin bozal.",
        "Dogo suelto en la esquina sin correa ni supervisión, generó temor en transeúntes.",
        "Denuncia por tenencia de rottweiler sin cerco seguro frente a escuela primaria.",
    ],
    "Perro mordedor / Agresión": [
        "Can mestizo de porte grande mordió a un repartidor en la vereda.",
        "Perro agresivo persigue bicicletas y peatones al pasar por la cuadra.",
        "Incidente de mordedura a otro animal mientras paseaban con correa.",
    ],
    "Abandono de animales": [
        "Caja con tres cachorros dejada frente a un comercio desde la madrugada.",
        "Vivienda deshabitada hace una semana con un perro adentro sin alimento.",
        "Perra adulta abandonada en terreno baldío con signos de debilidad.",
    ],
    "Venta ilegal de fauna / animales": [
        "Denuncian comercialización irregular de aves silvestres en jaulas sobre la vereda.",
        "Publicación y entrega de loros y tortugas sin autorización en domicilio particular.",
        "Venta callejera de cachorros sin libreta sanitaria en esquina concurrida.",
    ],
}


async def ampliar_casos_demo_pendientes(sesion: AsyncSession) -> int:
    """Agrega 96 casos pendientes idempotentes (rango 710.001-710.096) conservando datos previos."""
    await inicializar_catalogos_base(sesion)

    estados = {
        e.codigo: e
        for e in (await sesion.execute(select(EstadoReclamo))).scalars().all()
    }
    estado_pendiente = estados.get("pendiente")
    if estado_pendiente is None:
        return 0

    categorias = {
        c.nombre: c
        for c in (await sesion.execute(select(CategoriaProblema))).scalars().all()
    }
    barrios = {
        b.nombre: b
        for b in (await sesion.execute(select(Barrio))).scalars().all()
    }

    existentes = set(
        (
            await sesion.execute(
                select(Reclamo.numero_contacto_sac).where(
                    Reclamo.numero_contacto_sac.like("710.%")
                )
            )
        )
        .scalars()
        .all()
    )

    rng = random.Random(202612)
    ahora = datetime.now(timezone.utc)
    correlativo = 1
    insertados = 0

    for barrio_nombre, cat_nombre, cantidad, cant_urgentes in DISTRIBUCION_CASOS_DEMO:
        barrio = barrios.get(barrio_nombre)
        categoria = categorias.get(cat_nombre)
        if barrio is None or categoria is None:
            continue

        calles = CALLES_POR_BARRIO.get(barrio_nombre, ["Av. Maipu", "Junin"])
        relatos = RELATOS_POR_CATEGORIA.get(
            cat_nombre,
            ["Reclamo vecinal registrado desde SAC para verificación territorial."],
        )

        for idx in range(cantidad):
            nro_sac = f"710.{correlativo:03d}"
            correlativo += 1
            if nro_sac in existentes:
                continue

            es_urgente = idx < cant_urgentes
            lat_base = barrio.latitud_centroide or -27.479
            lng_base = barrio.longitud_centroide or -58.815
            # Dispersion acotada alrededor del centroide para crear rutas densas y realistas
            lat = round(lat_base + rng.uniform(-0.0052, 0.0052), 6)
            lng = round(lng_base + rng.uniform(-0.0052, 0.0052), 6)
            calle = calles[idx % len(calles)]
            altura = str(rng.randint(150, 3200))
            telefono = (
                f"3794{rng.randint(200000, 999999)}" if rng.random() < 0.72 else None
            )
            fecha_contacto = ahora - timedelta(
                days=rng.randint(0, 11),
                hours=rng.randint(1, 20),
            )
            reiterados = rng.choices([0, 1, 2, 3], weights=[60, 22, 12, 6], k=1)[0]

            reclamo = Reclamo(
                numero_contacto_sac=nro_sac,
                fecha_hora_contacto=fecha_contacto,
                categoria_problema_id=categoria.id,
                descripcion_ciudadano=relatos[idx % len(relatos)],
                barrio_id=barrio.id,
                calle=calle,
                altura=altura,
                datos_adicionales_ubicacion=(
                    f"{calle} {altura}, B° {barrio_nombre}"
                    + (f" tel: {telefono}" if telefono else "")
                ),
                telefono_extraido=telefono,
                latitud=lat,
                longitud=lng,
                precision_ubicacion="exacta_sac",
                requiere_respuesta_inmediata=es_urgente,
                cantidad_reiterados=reiterados,
                estado_reclamo_id=estado_pendiente.id,
            )
            sesion.add(reclamo)
            await sesion.flush()
            sesion.add(
                HistorialEstadoReclamo(
                    reclamo_id=reclamo.id,
                    estado_anterior_id=None,
                    estado_nuevo_id=estado_pendiente.id,
                    origen_cambio="importacion_sac",
                    observacion="Ampliacion de escenario demo realista para pruebas operativas.",
                    cambiado_en=fecha_contacto,
                )
            )
            insertados += 1

    await sesion.commit()
    invalidar_prefijo_cache("metricas:", "reclamos:", "rutas:")
    return insertados


async def _ejecutar_cli() -> None:
    config = obtener_configuracion()
    motor, fabrica = obtener_motor_y_fabrica()
    if not config.es_postgresql:
        await inicializar_esquema_local(motor)
    async with fabrica() as sesion:
        creados = await ampliar_casos_demo_pendientes(sesion)
        print(f"Ampliacion demo completada. Casos nuevos insertados: {creados}")
    await motor.dispose()


if __name__ == "__main__":
    asyncio.run(_ejecutar_cli())
