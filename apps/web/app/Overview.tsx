"use client";
import { useState } from "react";
import {
  ArrowRight,
  ChevronRight,
  CloudRain,
  Wind,
  Droplets,
  Thermometer,
  ArrowUpRight,
  Map as MapIcon,
  Radio,
  Hospital,
  PhoneCall,
  BookOpen,
  ClipboardList,
  RotateCw,
  Bookmark,
} from "lucide-react";
import {
  ago,
  External,
  hazardName,
  hazards,
  Modal,
  read,
  RegionButton,
  save,
  stamp,
  symbols,
  useClock,
  useApp,
} from "./core";
import type { FeedEvent, Weather } from "./feed-types";

function WeatherArt({ weather: w }: { weather?: Weather | null }) {
  const rain = w && w.code > 49,
    night = w && !w.is_day,
    clear = w && w.code === 0;
  return (
    <svg aria-hidden className="weather-art" viewBox="0 0 100 86">
      <defs>
        <radialGradient id="sun" cx=".38" cy=".24" r=".8">
          <stop stopColor="#ffdf5d" />
          <stop offset="1" stopColor="#ff9906" />
        </radialGradient>
        <linearGradient id="cloud" x1=".3" x2=".6" y2="1">
          <stop stopColor="white" />
          <stop offset=".44" stopColor={rain ? "#d3dfec" : "#f3f8ff"} />
          <stop offset="1" stopColor={rain ? "#7795bb" : "#a7c5de"} />
        </linearGradient>
        <linearGradient id="moon" x1="0" x2="1" y2=".9">
          <stop stopColor="#83a8f6" />
          <stop offset="1" stopColor="#425da6" />
        </linearGradient>
        <filter id="cloudshadow" x="-40%" width="180%" height="180%" y="-40%">
          <feDropShadow
            dx="0"
            dy="4"
            stdDeviation="3"
            floodColor="#37587b"
            floodOpacity=".22"
          />
        </filter>
      </defs>
      <g transform={clear ? "translate(13 5)" : "translate(0 0)"}>
        {!w || w.code < 3 ? (
          night ? (
            <g>
              <path
                d="M42 8a28 28 0 1 0 22 43A33 33 0 0 1 42 8"
                fill="url(#moon)"
              />
              <path
                fill="#ffb428"
                d="M58 6l3 9 9 3-9 3-3 9-3-9-9-3 9-3zM77 26l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"
              />
            </g>
          ) : (
            <g>
              {Array.from({ length: 12 }, (_, i) => (
                <path
                  key={i}
                  d="M37 3v6"
                  stroke="#ffb72b"
                  strokeWidth="4"
                  strokeLinecap="round"
                  transform={"rotate(" + i * 30 + " 37 37)"}
                />
              ))}
              <circle cx="37" cy="37" r="23" fill="url(#sun)" />
            </g>
          )
        ) : (
          <path
            d="M28 58a17 17 0 1 1-2-34 23 23 0 0 1 44 8q20 4 13 26"
            fill="#a7bdd4"
          />
        )}
      </g>
      {!clear && (
        <path
          d="M34 72a15 15 0 1 1 3-30 23 23 0 0 1 45 2 14.2 14.2 0 0 1-1 28Z"
          transform={rain ? "translate(0 -9)" : ""}
          fill="url(#cloud)"
          filter="url(#cloudshadow)"
        />
      )}
      {rain &&
        [38, 56, 74].map((x) => (
          <path
            key={x}
            d={"M" + x + " 70l-4 10"}
            stroke="#6095cd"
            strokeWidth="5"
            strokeLinecap="round"
          />
        ))}
    </svg>
  );
}
export const weatherUrl = "https://open-meteo.com/";
export function WeatherCard() {
  const { live, go, region, lang, t, feedError, refresh, page } = useApp();
  const w = live?.weather;
  return (
    <section
      className="weather panel"
      aria-label={t("Local weather", "स्थानीय मौसम", "स्थानिक हवामान")}
    >
      <div className="condition">
        <WeatherArt weather={w} />
        {w ? (
          <div>
            <div className="row">
              <strong>{Math.round(w.temperature)}°C</strong>
              <span>{w.condition}</span>
            </div>
            <small>
              {w.source.status !== "fresh" || feedError
                ? t("Cached", "सहेजा गया", "साठवलेले")
                : t("Updated", "अपडेट", "अद्यतन")}{" "}
              {stamp(
                w.source.observed_at || w.time,
                lang,
                w.source.status === "fresh" && !feedError,
              )}{" "}
              IST
            </small>
          </div>
        ) : (
          <div>
            <h3>{region}</h3>
            <small>
              {live || feedError
                ? t(
                    "Weather unavailable",
                    "मौसम उपलब्ध नहीं",
                    "हवामान उपलब्ध नाही",
                  )
                : t(
                    "Checking weather…",
                    "मौसम लोड हो रहा है…",
                    "हवामान लोड होत आहे…",
                  )}
            </small>
          </div>
        )}
      </div>
      <div className="measure">
        <Thermometer />
        <div>
          <small>{t("Feels like", "अनुभव", "जाणवते")}</small>
          <b>{w?.feels_like != null ? Math.round(w.feels_like) + "°C" : "—"}</b>
        </div>
      </div>
      <div className="measure">
        <Droplets />
        <div>
          <small>{t("Humidity", "नमी", "आर्द्रता")}</small>
          <b>{w ? w.humidity + "%" : "—"}</b>
        </div>
      </div>
      <div className="measure">
        <Wind />
        <div>
          <small>{t("Wind speed", "हवा की गति", "वाऱ्याचा वेग")}</small>
          <b>{w ? w.wind_kph + " km/h" : "—"}</b>
        </div>
      </div>
      {page === "weather" ? (
        <button className="btn light" onClick={refresh}>
          <RotateCw />
          {t("Refresh", "अपडेट करें", "अद्यतन करा")}
        </button>
      ) : (
        <button className="btn light" onClick={() => go("weather")}>
          {t("View forecast", "पूर्वानुमान", "अंदाज पहा")}
          <ArrowUpRight size={17} />
        </button>
      )}
    </section>
  );
}
export function Forecast() {
  const { live, feedError, t, lang } = useApp();
  const w = live?.weather;
  return (
    <div className="stack">
      <WeatherCard />
      {w ? (
        <>
          <div className="panel stack">
            <div className="between">
              <h2>{t("Next 24 hours", "अगले 24 घंटे", "पुढील 24 तास")}</h2>
              <External url={w.source.url}>{w.source.name}</External>
            </div>
            <div className="hourly">
              {w.hourly.map((h) => (
                <div key={h.time}>
                  <small>{stamp(h.time, lang, true)}</small>
                  <b>{Math.round(h.temperature)}°</b>
                  <span>{h.condition}</span>
                  <small>
                    <Droplets />
                    {h.rain_chance == null
                      ? `${h.rain_mm} mm`
                      : `${h.rain_chance}%`}
                  </small>
                </div>
              ))}
            </div>
          </div>
          <div className="panel stack">
            {w.window === "UTC" ? (
              <>
                <h2>{t("Daily forecast", "दैनिक पूर्वानुमान", "दैनिक अंदाज")}</h2>
                <small>
                  {t(
                    "24 hours from 05:30 IST. Rain totals and temperature ranges use six-hour intervals.",
                    "सुबह 05:30 IST से 24 घंटे। वर्षा और तापमान छह घंटे के अंतराल से।",
                    "पहाटे 05:30 IST पासून 24 तास. पाऊस आणि तापमान सहा तासांच्या अंतराने.",
                  )}
                </small>
              </>
            ) : (
              <h2>
                {t("7-day outlook", "7 दिन का पूर्वानुमान", "7 दिवसांचा अंदाज")}
              </h2>
            )}
            {w.daily.map((d) => (
              <div className="forecast-date" key={d.date}>
                <b>
                  {new Date(d.date).toLocaleDateString(lang + "-IN", {
                    weekday: "short",
                    day: "numeric",
                    month: "short",
                    timeZone: "Asia/Kolkata",
                  })}
                </b>
                <span>{d.condition}</span>
                <small>
                  <CloudRain />
                  {d.rain_chance != null && `${d.rain_chance}% · `}
                  {d.rain_mm} mm
                </small>
                <span>
                  {Math.round(d.low)}° – {Math.round(d.high)}°
                </span>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="panel">
          {live || feedError
            ? t(
                "No forecast is available.",
                "पूर्वानुमान उपलब्ध नहीं।",
                "अंदाज उपलब्ध नाही.",
              )
            : t("Updating…", "अपडेट हो रहा है…", "अद्यतन होत आहे…")}
        </div>
      )}
      <Sources />
    </div>
  );
}
export function Sources() {
  const { live, lang, t } = useApp();
  return (
    <section className="panel stack">
      <h2>{t("Data sources", "डेटा स्रोत", "माहितीचे स्रोत")}</h2>
      {live?.sources.map((s) => (
        <div className="between" key={s.name}>
          <External url={s.url}>{s.name}</External>
          <small>
            {s.status} · {t("Retrieved", "प्राप्त", "मिळाले")}{" "}
            {stamp(s.fetched_at, lang)}
            <br />
            {t("Source time", "स्रोत समय", "स्रोत वेळ")} ·{" "}
            {s.observed_at
              ? stamp(s.observed_at, lang)
              : t("Unknown", "अज्ञात", "अज्ञात")}
          </small>
        </div>
      ))}
      <p className="muted">
        {t(
          "Observations and forecasts are for awareness. Check official warnings for your area.",
          "जानकारी के लिए अवलोकन और पूर्वानुमान। स्थानीय आधिकारिक चेतावनियाँ देखें।",
          "निरीक्षणे आणि अंदाज माहितीसाठी आहेत. स्थानिक अधिकृत इशारे तपासा.",
        )}
      </p>
      <small>Global Disaster Awareness and Coordination System (GDACS)</small>
      <External url="https://sachet.ndma.gov.in/">NDMA SACHET</External>
    </section>
  );
}
export function useEvents() {
  const { live, alerts, lang, region } = useApp();
  const now = useClock();
  const drills: FeedEvent[] = alerts
    .filter((a) => a.status === "published" && Date.parse(a.expires_at) > now)
    .map((a) => ({
      id: "drill-" + a.id,
      hazard: a.hazard,
      title: a.title,
      description: a.translations?.[lang] || a.message,
      place: region,
      time: a.updated_at,
      updated_at: a.updated_at,
      lat: live?.lat || 0,
      lng: live?.lng || 0,
      distance_km: 0,
      scope: "local",
      severity: "info",
      url: "",
      source: "ResQ · Drill",
      stale: false,
    }));
  return [...drills, ...(live?.events || [])];
}
export function EventIcon({ kind }: { kind: FeedEvent["hazard"] }) {
  const Icon = symbols[kind] || symbols.weather;
  return (
    <span className={"badge " + kind}>
      <Icon />
    </span>
  );
}
export function EventDetail({
  event: e,
  close,
}: {
  event: FeedEvent;
  close: () => void;
}) {
  const { lang, t, go } = useApp();
  const [star, toggle] = useState(() =>
    read<string[]>("star", []).includes(e.id),
  );
  return (
    <Modal title={hazardName(e.hazard, t)} close={close}>
      <div className="row">
        <EventIcon kind={e.hazard} />
        <h3>{e.title}</h3>
      </div>
      <span className="muted">
        {e.place} · {stamp(e.time, lang)} IST
      </span>
      {!e.url && (
        <p className="warning">
          {t("Local drill only", "केवल स्थानीय अभ्यास", "फक्त स्थानिक सराव")}
        </p>
      )}
      <p>{e.description}</p>
      <div className="between">
        {e.url ? <External url={e.url}>{e.source}</External> : e.source}
        <span className="chip">
          {e.scope} {e.stale ? " · cached" : ""}
        </span>
      </div>
      <div className="row">
        <button className="btn primary" onClick={() => go("guide")}>
          <BookOpen />
          {t("Safety guide", "सुरक्षा गाइड", "सुरक्षा मार्गदर्शक")}
        </button>
        <button
          className="btn"
          aria-pressed={star}
          onClick={() => {
            const ids = read<string[]>("star", []);
            save(
              "star",
              star ? ids.filter((id) => id !== e.id) : [...ids, e.id],
            );
            toggle(!star);
          }}
        >
          <Bookmark fill={star ? "currentColor" : "none"} />
          {star
            ? t("Saved", "सहेजा गया", "जतन केले")
            : t("Save", "सहेजें", "जतन करा")}
        </button>
      </div>
    </Modal>
  );
}
export function Alerts({ compact = false }: { compact?: boolean }) {
  const { go, t, lang, feedError, live, refresh, online } = useApp();
  const events = useEvents();
  const [detail, select] = useState<FeedEvent | null>(null),
    [area, filter] = useState("all"),
    [kind, choose] = useState("all"),
    [q, search] = useState("");
  const shown = events.filter(
    (e) =>
      (kind === "all" || e.hazard === kind) &&
      (area === "all" ||
        (area === "star"
          ? read<string[]>("star", []).includes(e.id)
          : area === "near"
            ? e.scope !== "global"
            : !e.url)) &&
      (e.title + " " + e.place + " " + e.source)
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  const fresh =
    online && !feedError && live?.sources.some((s) => s.status === "fresh");
  return (
    <section className="stack">
      {compact ? (
        <div className="between">
          <div className="row">
            <h2>{t("Latest alerts", "ताज़ा अलर्ट", "ताजे इशारे")}</h2>
            {fresh && (
              <span className="live">
                <i />
                {t("Live", "लाइव", "थेट")}
              </span>
            )}
          </div>
          <button className="link" onClick={() => go("alerts")}>
            {t("View all", "सभी देखें", "सर्व पहा")}
            <ArrowRight />
          </button>
        </div>
      ) : (
        <div className="row filters">
          <input
            type="search"
            aria-label="Search alerts"
            placeholder={t("Search alerts", "अलर्ट खोजें", "इशारे शोधा")}
            value={q}
            onChange={(e) => search(e.target.value)}
          />
          <select
            aria-label="Area"
            value={area}
            onChange={(e) => filter(e.target.value)}
          >
            <option value="all">
              {t("All locations", "सभी स्थान", "सर्व ठिकाणे")}
            </option>
            <option value="near">
              {t("Local & regional", "स्थानीय और क्षेत्रीय", "स्थानिक आणि प्रादेशिक")}
            </option>
            <option value="star">{t("Saved", "सहेजे गए", "जतन केलेले")}</option>
            <option value="drill">
              {t("Local exercises", "स्थानीय अभ्यास", "स्थानिक सराव")}
            </option>
          </select>
          <select
            aria-label="Hazard"
            value={kind}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="all">
              {t("All hazards", "सभी खतरे", "सर्व धोके")}
            </option>
            {[...hazards, "weather" as const].map((h) => (
              <option key={h} value={h}>
                {hazardName(h, t)}
              </option>
            ))}
          </select>
          <button aria-label="Refresh" className="icon" onClick={refresh}>
            <RotateCw />
          </button>
        </div>
      )}
      {(feedError || !online) && (
        <p className="warning">
          {t(
            "Updates interrupted. Check source times.",
            "अपडेट रुके हैं। समय देखें।",
            "अद्यतने थांबली आहेत. वेळ तपासा.",
          )}
        </p>
      )}
      <div className="panel list">
        {shown.slice(0, compact ? 3 : undefined).map((e) => (
          <button className="event-row" key={e.id} onClick={() => select(e)}>
            <EventIcon kind={e.hazard} />
            <span className="event-content">
              <b>{e.title}</b>
              <small>
                {e.source} <em>·</em>{" "}
                {e.scope === "global"
                  ? t("Global", "वैश्विक", "जागतिक")
                  : e.place}
                {e.stale ? " · " + t("Cached", "सहेजा गया", "साठवलेले") : ""}
              </small>
            </span>
            <small>{ago(e.updated_at, lang)}</small>
            <ChevronRight size={17} />
          </button>
        ))}
        {!shown.length && (
          <div className="empty">
            {!live && !feedError
              ? t("Checking for updates…", "अलर्ट देख रहे हैं…", "इशारे तपासत आहोत…")
              : t(
                  "No matching updates available.",
                  "कोई अलर्ट उपलब्ध नहीं।",
                  "संबंधित इशारे उपलब्ध नाहीत.",
                )}{" "}
            <External url="https://sachet.ndma.gov.in/">NDMA SACHET</External>
          </div>
        )}
      </div>
      {!compact && <Sources />}
      {detail && <EventDetail event={detail} close={() => select(null)} />}
    </section>
  );
}
export function Hero() {
  const { t, go, sos, scope } = useApp();
  return (
    <div className="hero-copy">
      <RegionButton />
      <h1>
        {t("Stay informed.", "जानकारी रखें।", "माहिती ठेवा.")}{" "}
        <em>{t("Stay safe.", "सुरक्षित रहें।", "सुरक्षित रहा.")}</em>
      </h1>
      <p>
        {t(
          "Real-time disaster alerts, local weather, and SOS drills.",
          "आपदा अलर्ट, स्थानीय मौसम और SOS अभ्यास।",
          "आपत्ती इशारे, स्थानिक हवामान आणि SOS सराव.",
        )}
      </p>
      <div className="hero-actions">
        <button className="btn danger" onClick={sos}>
          <Radio />
          {scope.hosted
            ? t("Try SOS drill", "SOS अभ्यास", "SOS सराव")
            : t("Send SOS", "SOS भेजें", "SOS पाठवा")}
        </button>
        <button className="btn primary" onClick={() => go("map")}>
          <MapIcon />
          {t("View live map", "लाइव नक्शा देखें", "थेट नकाशा पहा")}
        </button>
      </div>
    </div>
  );
}
export function Home() {
  const { t, go } = useApp();
  const actions = [
    {
      page: "facilities",
      Icon: Hospital,
      title: t("Nearby facilities", "पास की सुविधाएँ", "जवळच्या सुविधा"),
    },
    {
      page: "contacts",
      Icon: PhoneCall,
      title: t("Helplines", "हेल्पलाइन", "हेल्पलाइन"),
    },
    {
      page: "guide",
      Icon: BookOpen,
      title: t("Safety guide", "सुरक्षा गाइड", "सुरक्षा मार्गदर्शक"),
    },
    {
      page: "reports",
      Icon: ClipboardList,
      title: t("My reports", "मेरी रिपोर्ट", "माझे अहवाल"),
    },
  ] as const;
  return (
    <div className="overview">
      <WeatherCard />
      <div className="dashboard">
        <Alerts compact />
        <section className="stack">
          <h2>{t("Quick actions", "त्वरित कार्य", "जलद कृती")}</h2>
          <div className="quick">
            {actions.map(({ Icon, title, page }) => (
              <button className="panel" key={page} onClick={() => go(page)}>
                <Icon />
                <span>{title}</span>
                <ArrowUpRight size={16} />
              </button>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
