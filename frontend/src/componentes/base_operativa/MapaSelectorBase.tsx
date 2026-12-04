"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";

interface PropsMapaSelector {
  latitud: number;
  longitud: number;
  alSeleccionar: (lat: number, lng: number) => void;
}

export default function MapaSelectorBase({
  latitud,
  longitud,
  alSeleccionar,
}: PropsMapaSelector) {
  const contenedorRef = useRef<HTMLDivElement | null>(null);
  const mapaRef = useRef<L.Map | null>(null);
  const marcadorRef = useRef<L.CircleMarker | null>(null);

  useEffect(() => {
    if (!contenedorRef.current || mapaRef.current) return;

    const mapa = L.map(contenedorRef.current).setView([latitud, longitud], 13);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap",
    }).addTo(mapa);

    const marcador = L.circleMarker([latitud, longitud], {
      radius: 10,
      color: "#1B3B6F",
      weight: 3,
      fillColor: "#1B3B6F",
      fillOpacity: 0.35,
    }).addTo(mapa);

    mapa.on("click", (ev: L.LeafletMouseEvent) => {
      alSeleccionar(
        Number(ev.latlng.lat.toFixed(6)),
        Number(ev.latlng.lng.toFixed(6))
      );
    });

    mapaRef.current = mapa;
    marcadorRef.current = marcador;

    return () => {
      mapa.remove();
      mapaRef.current = null;
      marcadorRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (marcadorRef.current && mapaRef.current) {
      marcadorRef.current.setLatLng([latitud, longitud]);
      mapaRef.current.panTo([latitud, longitud]);
    }
  }, [latitud, longitud]);

  return (
    <div
      ref={contenedorRef}
      className="h-64 w-full rounded-xl ring-1 ring-slate-200 overflow-hidden z-0"
    />
  );
}
