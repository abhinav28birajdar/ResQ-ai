"use client";
import { useEffect, useRef, useState } from "react";
import type { Map as MapInstance, Marker } from "maplibre-gl";
import { Bookmark, ChevronRight, Hospital, MapPin, Tent } from "lucide-react";
import {
  External,
  HazardOptions,
  read,
  Retry,
  save,
  stamp,
  useApp,
  useData,
  type Shelter,
} from "./core";
import type { Facility } from "./feed-types";
import { EventDetail, EventIcon, useEvents } from "./Overview";
type Point = {
  id: string;
  lat: number;
  lng: number;
  title: string;
  kind: string;
};
export function GeoMap({
  points,
  onPick,
  focus,
  world = false,
}: {
  points: Point[];
  onPick: (id: string) => void;
  focus?: string;
  world?: boolean;
}) {
  const { region, t } = useApp(),
    box = useRef<HTMLDivElement>(null),
    [error, fail] = useState(false),
    [map, set] = useState<MapInstance>();
  const latest = useRef(onPick);
  useEffect(() => {
    latest.current = onPick;
  }, [onPick]);
  useEffect(() => {
    let stop = false,
      m: MapInstance | undefined;
    fail(false);
    import("maplibre-gl")
      .then((lib) => {
        if (stop || !box.current) return;
        m = new lib.Map({
          container: box.current,
          center: region === "Pune" ? [73.8567, 18.5204] : [72.8777, 19.076],
          zoom: world ? 1.6 : 10.4,
          maxZoom: 18,
          attributionControl: false,
          style: {
            version: 8,
            sources: {
              osm: {
                type: "raster",
                tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
                tileSize: 256,
                maxzoom: 19,
              },
            },
            layers: [
              {
                id: "osm",
                type: "raster",
                source: "osm",
                paint: { "raster-saturation": -0.48 },
              },
            ],
          },
        });
        m.addControl(
          new lib.NavigationControl({ showCompass: false }),
          "top-right",
        );
        m.on("error", () => {
          if (!stop) fail(true);
        });
        set(m);
      })
      .catch(() => fail(true));
    return () => {
      stop = true;
      m?.remove();
      set(undefined);
    };
  }, [region, world]);
  const pins = useRef(new Map<string, Marker>());
  useEffect(() => {
    if (!map) return;
    let stop = false;
    const list = pins.current;
    import("maplibre-gl").then(({ Marker }) => {
      if (stop) return;
      const ids = new Set(points.map((p) => p.id));
      list.forEach((m, key) => {
        if (!ids.has(key)) {
          m.remove();
          list.delete(key);
        }
      });
      points.forEach((p) => {
        let pin = list.get(p.id);
        if (!pin) {
          const el = document.createElement("button");
          el.type = "button";
          el.addEventListener("click", () => latest.current(p.id));
          pin = new Marker({ element: el })
            .setLngLat([p.lng, p.lat])
            .addTo(map);
          list.set(p.id, pin);
        }
        const el = pin.getElement();
        el.title = p.title;
        el.setAttribute("aria-label", p.title);
        el.className =
          "maplibregl-marker maplibregl-marker-anchor-center map-pin " +
          p.kind +
          (p.id === focus ? " focused" : "");
        pin.setLngLat([p.lng, p.lat]);
      });
    });
    return () => {
      stop = true;
    };
  }, [points, map, focus]);
  useEffect(() => {
    const list = pins.current;
    return () => {
      list.forEach((p) => p.remove());
      list.clear();
    };
  }, [map]);
  const p = points.find((p) => p.id === focus),
    lng = p?.lng,
    lat = p?.lat;
  useEffect(() => {
    if (lng != null && lat != null)
      map?.easeTo({ center: [lng, lat], zoom: world ? 6 : 14, duration: 320 });
  }, [map, lat, lng, world]);
  return (
    <div className="geo">
      <div ref={box} className="map" aria-label="Location map" />
      {error && (
        <span className="tile-warning">
          {t(
            "Map unavailable. Use the list below.",
            "नक्शा उपलब्ध नहीं। सूची देखें।",
            "नकाशा उपलब्ध नाही. यादी पहा.",
          )}
        </span>
      )}
      <a
        href="https://www.openstreetmap.org/copyright"
        target="_blank"
        rel="noreferrer"
        className="credit"
      >
        © OpenStreetMap contributors
      </a>
    </div>
  );
}
type Place = Facility & { drill?: boolean };
export function Places({ facilities = false }: { facilities?: boolean }) {
  const { region, t, live, lang } = useApp(),
    events = useEvents();
  const [layer, choose] = useState(facilities ? "places" : "events"),
    [q, search] = useState(""),
    [kind, filter] = useState(""),
    [focus, pick] = useState(""),
    [detail, show] = useState("");
  const [saved, mark] = useState<string[]>([]),
    [sort, order] = useState("distance");
  useEffect(() => mark(read("places", [])), []);
  const fac = useData<Facility[]>("/facilities?region=" + region, 0, true),
    shelters = useData<Shelter[]>("/shelters?region=" + region, 30000);
  const distance = (p: Place) =>
    p.lat == null || p.lng == null || !live
      ? Infinity
      : Math.hypot(111 * (p.lat - live.lat), 105 * (p.lng - live.lng));
  const locations: Place[] = [
    ...(fac.data || []),
    ...(shelters.data || [])
      .filter((s) => s.verified)
      .map((s) => ({
        ...s,
        id: "drill-" + s.id,
        kind: "shelter" as const,
        drill: true,
        publisher: "ResQ · Drill",
        url: "",
        reviewed_at: s.updated_at,
      })),
  ];
  const locationList = locations
    .filter(
      (p) =>
        (!kind ||
          kind === p.kind ||
          (kind === "saved" && saved.includes(p.id))) &&
        (p.name + " " + p.location).toLowerCase().includes(q.toLowerCase()),
    )
    .sort((a, b) =>
      sort === "name"
        ? a.name.localeCompare(b.name)
        : distance(a) - distance(b),
    );
  const eventList = events.filter(
    (e) =>
      (!kind || kind === e.hazard) &&
      (e.title + " " + e.place).toLowerCase().includes(q.toLowerCase()),
  );
  const places = layer === "places";
  const points = places
    ? locationList.flatMap((p) =>
        p.lat != null && p.lng != null
          ? [{ id: p.id, lat: p.lat, lng: p.lng, title: p.name, kind: p.kind }]
          : [],
      )
    : eventList
        .filter((e) => e.url && e.source !== "NDMA SACHET")
        .map((e) => ({ ...e, kind: e.hazard }));
  const event = events.find((e) => e.id === detail);
  function select(id: string) {
    pick(id);
    if (places)
      document
        .getElementById("place-" + id)
        ?.scrollIntoView({ block: "nearest" });
    else show(id);
  }
  return (
    <section className="stack">
      <div className="row filters">
        <select
          aria-label="Layer"
          value={layer}
          onChange={(e) => {
            choose(e.target.value);
            filter("");
            search("");
            pick("");
          }}
        >
          <option value="events">
            {t("Disaster events", "आपदाएँ", "आपत्ती")}
          </option>
          <option value="places">{t("Facilities", "सुविधाएँ", "सुविधा")}</option>
        </select>
        <select
          value={kind}
          onChange={(e) => filter(e.target.value)}
          aria-label="Filter map"
        >
          <option value="">{t("All types", "सभी प्रकार", "सर्व प्रकार")}</option>
          {places ? (
            <>
              <option value="hospital">Hospitals</option>
              <option value="shelter">Shelters</option>
              <option value="saved">Saved</option>
            </>
          ) : (
            <>
              <HazardOptions />
              <option value="weather">Weather</option>
            </>
          )}
        </select>
        <input
          type="search"
          aria-label="Search map"
          placeholder={t(
            "Search by name or area",
            "नाम या जगह खोजें",
            "नाव किंवा ठिकाण शोधा",
          )}
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        {places && (
          <select
            aria-label="Sort"
            value={sort}
            onChange={(e) => order(e.target.value)}
          >
            <option value="distance">Distance from centre</option>
            <option value="name">Name</option>
          </select>
        )}
      </div>
      <GeoMap
        key={layer}
        world={!places}
        points={points}
        onPick={select}
        focus={focus}
      />
      <small>
        {places
          ? t(
              "Approximate locations and distances from the city centre. Confirm availability directly.",
              "शहर के केंद्र से अनुमानित दूरी। उपलब्धता की पुष्टि करें।",
              "शहराच्या मध्यापासून अंदाजे अंतर. उपलब्धता तपासा.",
            )
          : t(
              "Only events with point coordinates appear on the map. Regional bulletins are listed below.",
              "केवल बिंदु वाली घटनाएँ नक्शे पर हैं। क्षेत्रीय सूचना नीचे देखें।",
              "बिंदू असलेल्या घटनाच नकाशावर आहेत. विभागीय सूचना खाली पहा.",
            )}
      </small>
      {places ? (
        <div className="stack">
          {!fac.data && <Retry error={fac.error} retry={fac.retry} />}
          {fac.data && !locationList.length && (
            <div className="panel empty">
              {t(
                "No matching facilities listed.",
                "कोई सुविधा सूचीबद्ध नहीं।",
                "जुळणाऱ्या सुविधा नाहीत.",
              )}
            </div>
          )}
          {locationList.map((p) => (
            <div
              key={p.id}
              id={"place-" + p.id}
              className={"panel between " + (focus === p.id ? "selected" : "")}
            >
              <div className="row">
                {p.kind === "hospital" ? <Hospital /> : <Tent />}
                <div className="stack tight">
                  <h3>{p.name}</h3>
                  <p>{p.location}</p>
                  <small>
                    {p.drill ? "Drill · " : ""}
                    {p.capacity == null
                      ? t("Capacity unknown", "क्षमता अज्ञात", "क्षमता अज्ञात")
                      : p.capacity + " beds"}{" "}
                    · {stamp(p.reviewed_at, lang)}
                  </small>
                  {p.url && <External url={p.url}>{p.publisher}</External>}
                </div>
              </div>
              <div className="row">
                {Number.isFinite(distance(p)) && (
                  <button
                    className="link"
                    onClick={() => {
                      pick(p.id);
                      window.scrollTo(0, 0);
                    }}
                  >
                    <MapPin />
                    {distance(p).toFixed(1)} km
                  </button>
                )}
                <button
                  className="icon"
                  aria-label={"Save " + p.name}
                  aria-pressed={saved.includes(p.id)}
                  onClick={() => {
                    const value = saved.includes(p.id)
                      ? saved.filter((id) => id !== p.id)
                      : [...saved, p.id];
                    mark(value);
                    save("places", value);
                  }}
                >
                  <Bookmark
                    fill={saved.includes(p.id) ? "currentColor" : "none"}
                  />
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="panel list">
          {eventList.map((e) => (
            <button
              key={e.id}
              className="event-row"
              onClick={() => select(e.id)}
            >
              <EventIcon kind={e.hazard} />
              <span className="event-content">
                <b>{e.title}</b>
                <small>
                  {e.source} · {e.place}
                </small>
              </span>
              <small>{stamp(e.time, lang)}</small>
              <ChevronRight />
            </button>
          ))}
          {!eventList.length && (
            <div className="empty">
              {live ? "No matching events" : "Waiting for updates"}
            </div>
          )}
        </div>
      )}
      {event && <EventDetail event={event} close={() => show("")} />}
    </section>
  );
}
