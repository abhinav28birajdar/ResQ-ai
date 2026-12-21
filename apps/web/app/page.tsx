"use client";
import { useState, useEffect, useCallback, useMemo, useRef } from "react";
import {
  Bell,
  BookOpen,
  Check,
  ClipboardList,
  CloudSun,
  Globe2,
  House,
  Hospital,
  Layers3,
  Map as MapIcon,
  Menu,
  Microscope,
  Moon,
  PhoneCall,
  Radio,
  Settings,
  ShieldCheck,
  Siren,
  Sun,
  Truck,
  WifiOff,
} from "lucide-react";
import {
  App,
  Modal,
  Pop,
  read,
  RegionButton,
  save,
  stamp,
  useAction,
  useApp,
  useData,
  type Bulletin,
  type Lang,
  type Notice,
  type Page,
  type Region,
  type Space,
  type Translate,
} from "./core";
import { Alerts, Forecast, Hero, Home, weatherUrl } from "./Overview";
import { districts } from "./feed-types";
import type { Contact, Facility, Guidance, LiveFeed } from "./feed-types";
import { Account, Applications, type Identity } from "./Account";
import { api } from "./core";
import { Water } from "./Water";
import { Regional, District } from "./District";
import { Droplets, MessagesSquare, UserRound } from "lucide-react";
import { SOS, Reports } from "./Reports";
import { Places } from "./GeoMap";
import { Guide, Contacts, Preferences, NotificationToggle } from "./Support";
import { Workspace } from "./Workspace";
import Research from "./Research";
import Damage from "./Damage";
import Outlook from "./Outlook";
import Impacts from "./Impacts";
import { pending, retryPending } from "./offline";
const markers = {
  home: House,
  account: UserRound,
  messages: MessagesSquare,
  water: Droplets,
  map: MapIcon,
  alerts: Bell,
  weather: CloudSun,
  guide: BookOpen,
  facilities: Hospital,
  contacts: PhoneCall,
  reports: ClipboardList,
  operator: Layers3,
  responder: Siren,
  ngo: Truck,
  admin: ShieldCheck,
  research: Microscope,
  settings: Settings,
};
const nav: Page[] = ["home", "map", "alerts", "water", "guide"],
  extra: Page[] = [
    "account",
    "messages",
    "weather",
    "facilities",
    "contacts",
    "reports",
    "settings",
  ],
  work: Page[] = ["operator", "responder", "ngo", "admin", "research"];
function current(): Page {
  const h = location.hash.slice(1);
  return Object.hasOwn(markers, h) ? (h as Page) : "home";
}
function titles(t: Translate) {
  return {
    water: t("Water", "जल", "पाणी"),
    messages: t("District help", "जिला सहायता", "जिल्हा मदत"),
    account: t("Account", "खाता", "खाते"),
    home: t("Home", "मुखपृष्ठ", "मुख्यपृष्ठ"),
    map: t("Live map", "लाइव नक्शा", "थेट नकाशा"),
    alerts: t("Alerts", "अलर्ट", "इशारे"),
    weather: t("Weather forecast", "मौसम पूर्वानुमान", "हवामान अंदाज"),
    guide: t("Safety guide", "सुरक्षा गाइड", "सुरक्षा मार्गदर्शक"),
    facilities: t("Nearby facilities", "पास की सुविधाएँ", "जवळच्या सुविधा"),
    contacts: t("Emergency helplines", "आपात हेल्पलाइन", "आपत्कालीन हेल्पलाइन"),
    reports: t("My reports", "मेरी रिपोर्ट", "माझे अहवाल"),
    settings: t("Settings & privacy", "सेटिंग्स और गोपनीयता", "सेटिंग्ज व गोपनीयता"),
    operator: "Command centre",
    responder: "Field response",
    ngo: "Relief partners",
    admin: "Administration",
    research: "Flood research",
  };
}
const locale: Record<Lang, string> = {
  en: "English",
  hi: "हिन्दी",
  mr: "मराठी",
};
export default function PageRoot() {
  const [identity, setIdentity] = useState<Identity | null>(null);
  useEffect(() => {
    let active = true;
    function sync() {
      fetch("/api/v1/auth/me", { cache: "no-store" })
        .then(async (r) => {
          if (!active) return;
          const data: Identity = r.ok
            ? await r.json()
            : { user: null, test: false, hosted: false, firebase: false };
          if (!active) return;
          setIdentity(data);
          save(
            "identity",
            data.test || data.hosted
              ? data
              : {
                  ...data,
                  user: data.user ? { ...data.user, name: "" } : null,
                },
          );
        })
        .catch(() => {
          if (active) setIdentity(read<Identity | null>("identity", null));
        });
    }
    sync();
    window.addEventListener("online", sync);
    window.addEventListener("focus", sync);
    return () => {
      active = false;
      window.removeEventListener("online", sync);
      window.removeEventListener("focus", sync);
    };
  }, []);
  const [page, change] = useState<Page>("home"),
    [region, area] = useState<Region>("Pune"),
    [lang, language] = useState<Lang>("en"),
    [dark, theme] = useState(false),
    [online, connect] = useState(true),
    [revision, bump] = useState(0),
    [dialog, open] = useState(""),
    [message, toast] = useState(""),
    [alt, other] = useState(false);
  const refresh = useCallback(() => bump((c) => c + 1), []);
  useEffect(() => {
    function route() {
      change(current());
      other(false);
      open("");
      window.scrollTo({ top: 0 });
    }
    function status() {
      connect(navigator.onLine);
    }
    route();
    status();
    area(read("region", "Pune"));
    language(read("lang", "en"));
    theme(read("dark", false));
    const display = read("display", { contrast: false, largeText: false });
    document.documentElement.classList.toggle(
      "high-contrast",
      display.contrast,
    );
    document.documentElement.classList.toggle("large-type", display.largeText);
    window.addEventListener("hashchange", route);
    window.addEventListener("online", status);
    window.addEventListener("offline", status);
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator)
      void navigator.serviceWorker.register("/sw.js").catch(() => {});
    return () => {
      window.removeEventListener("hashchange", route);
      window.removeEventListener("online", status);
      window.removeEventListener("offline", status);
    };
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark, lang]);
  useEffect(() => {
    const id = setTimeout(() => toast(""), 5500);
    return () => clearTimeout(id);
  }, [message]);
  const scope = useMemo(
    () => ({
      region,
      uid: identity?.user?.id,
      test: identity?.test,
      hosted: process.env.NEXT_PUBLIC_RESQ_DEMO === "1" || identity?.hosted,
      firebase: identity?.firebase,
      user:
        identity?.user?.role ??
        (!identity?.test
          ? "citizen"
          : work.includes(page)
            ? page === "research"
              ? "researcher"
              : page + (alt ? "2" : "")
            : "citizen"),
    }),
    [region, page, alt, identity],
  );
  const t: Translate = (a, b, c) => (lang === "hi" ? b : lang === "mr" ? c : a);
  function go(p: Page) {
    open("");
    if (page !== p) {
      location.hash = p;
      change(p);
      other(false);
    }
    window.scrollTo(0, 0);
  }
  function selectLang(l: Lang) {
    save("lang", l);
    language(l);
  }
  function selectTheme() {
    save("dark", !dark);
    theme(!dark);
  }
  return (
    <App.Provider
      value={{
        lang,
        t,
        scope,
        region,
        online,
        page,
        go,
        revision,
        refresh,
        toast,
        sos: () => open("sos"),
        alerts: [],
        feedError: "",
        openRegion: () => open("region"),
      }}
    >
      <Site
        key={region + scope.user + (scope.uid ?? "")}
        selectLang={selectLang}
        dark={dark}
        selectTheme={selectTheme}
        open={open}
        alt={alt}
        other={other}
      />
      {dialog === "region" && (
        <Modal
          title={t("Choose your area", "अपना क्षेत्र चुनें", "तुमचा भाग निवडा")}
          close={() => open("")}
        >
          <p>
            {t(
              "The local exercise covers three cities in Maharashtra.",
              "स्थानीय अभ्यास में महाराष्ट्र के तीन शहर हैं।",
              "स्थानिक सरावात महाराष्ट्रातील तीन शहरे आहेत.",
            )}
          </p>
          {districts.map((city) => (
            <button
              key={city}
              className="btn"
              aria-pressed={region === city}
              onClick={() => {
                area(city);
                save("region", city);
                open("");
              }}
            >
              {city}, Maharashtra {region === city && <Check />}
            </button>
          ))}
        </Modal>
      )}
      {dialog === "sos" && scope.hosted && (
        <Modal
          title={t("Simulate a report", "रिपोर्ट का अभ्यास", "अहवालाचा सराव")}
          close={() => open("")}
        >
          <p>
            {t(
              "This private exercise sends a predefined fictional flood report. No rescue service will be contacted.",
              "इस अभ्यास में बाढ़ की एक काल्पनिक रिपोर्ट भेजी जाएगी। किसी भी आपात सेवा से संपर्क नहीं होगा।",
              "या सरावात पुराचा काल्पनिक अहवाल पाठवला जाईल. कोणत्याही आपत्कालीन सेवेशी संपर्क साधला जाणार नाही.",
            )}
          </p>
          <button
            className="btn primary"
            onClick={() =>
              api("/demo/report", scope, {})
                .then(() => {
                  go("reports");
                  refresh();
                })
                .catch(() =>
                  toast(
                    t(
                      "Exercise unavailable",
                      "अभ्यास उपलब्ध नहीं है",
                      "सराव उपलब्ध नाही",
                    ),
                  ),
                )
            }
          >
            {t("Submit sample", "नमूना भेजें", "नमुना पाठवा")}
          </button>
        </Modal>
      )}
      {dialog === "sos" &&
        !scope.hosted &&
        (scope.uid || scope.test ? (
          <SOS close={() => open("")} />
        ) : (
          <Modal
            title={t("Emergency help", "आपात सहायता", "आपत्कालीन मदत")}
            close={() => open("")}
          >
            <p>
              {t(
                "This app runs drills only. For emergency assistance in India, call 112.",
                "यह केवल अभ्यास है। भारत में आपात सेवा के लिए 112 पर कॉल करें।",
                "हे फक्त सरावासाठी आहे. भारतात आपत्कालीन सेवेसाठी 112 वर कॉल करा.",
              )}
            </p>
            <a href="tel:112" className="btn danger">
              112
            </a>
            <button className="btn" onClick={() => go("contacts")}>
              {t("Other contacts", "अन्य संपर्क", "इतर संपर्क")}
            </button>
            <button className="btn primary" onClick={() => go("account")}>
              {t(
                "Sign in for a drill",
                "अभ्यास के लिए लॉग इन",
                "सरावासाठी प्रवेश करा",
              )}
            </button>
          </Modal>
        ))}
      {dialog === "bell" && <Notifications close={() => open("")} />}
      {message && (
        <div className="toast" role="status">
          {message}
        </div>
      )}
    </App.Provider>
  );
}
function Site({
  selectLang,
  dark,
  selectTheme,
  open,
  alt,
  other,
}: {
  selectLang: (l: Lang) => void;
  dark: boolean;
  selectTheme: () => void;
  open: (s: string) => void;
  alt: boolean;
  other: (v: boolean) => void;
}) {
  const app = useApp(),
    { scope, lang, t, page, region, go, online, refresh, toast, sos } = app;
  const names = titles(t),
    home = page === "home";
  const live = useData<LiveFeed>(
    "/live?region=" + region + "&language=" + lang,
    120000,
    true,
  );
  const alerts = useData<Bulletin[]>("/alerts?region=" + region, 12000);
  const signed = Boolean(scope.uid || scope.test || scope.hosted);
  const space = useData<Space>(signed ? "/workspace" : null, 30000);
  const notices = useData<Notice[]>(signed ? "/notifications" : null, 8000);
  const [queued, count] = useState(0);
  useData<Guidance>("/guidance?language=" + lang, 0, true, home);
  useData<Contact[]>(
    "/contacts?region=" + region + "&language=" + lang,
    0,
    true,
    home,
  );
  useData<Facility[]>("/facilities?region=" + region, 0, true, home);
  useEffect(() => {
    if (!signed || scope.hosted) return;
    const check = () =>
      pending(scope)
        .then((v) => count(v.length))
        .catch(() => {});
    const flush = () =>
      retryPending(scope)
        .then((v) => {
          if (v) refresh();
        })
        .catch(() => {});
    void check();
    void flush();
    const id = setInterval(flush, 12000);
    window.addEventListener("resq-sync", check);
    let ws: WebSocket | undefined;
    let active = true;
    if (online) {
      void fetch("/api/connection")
        .then((r) => r.json())
        .then(({ wsBase }) => {
          if (!active || !wsBase) return;
          ws = new WebSocket(
            wsBase +
              "/api/v1/events?workspace=" +
              scope.user +
              "&region=" +
              scope.region,
          );
          let started = false;
          ws.onmessage = () => {
            if (started) refresh();
            started = true;
          };
        })
        .catch(() => {});
    }
    return () => {
      active = false;
      clearInterval(id);
      window.removeEventListener("resq-sync", check);
      ws?.close();
    };
  }, [scope, online, refresh, signed]);
  const latest = useRef({ notice: "", feed: "", weather: "" });
  const recent = live.data?.events.find((e) => !e.stale),
    weather = live.data?.weather;
  const unread = notices.data?.some((n) => !n.read);
  useEffect(() => {
    const changes = {
      notice: notices.data ? String(notices.data[0]?.id ?? 0) : "",
      feed: live.data
        ? live.data.events
            .filter((e) => !e.stale)
            .map((e) => e.id + e.updated_at)
            .sort()
            .join("|") || "none"
        : "",
      weather: weather?.source.status === "fresh" ? weather.time : "",
    };
    const updates = (Object.keys(changes) as (keyof typeof changes)[]).filter(
      (k) =>
        changes[k] &&
        changes[k] !== "0" &&
        changes[k] !== "none" &&
        latest.current[k] &&
        latest.current[k] !== changes[k],
    );
    latest.current = changes;
    if (!updates.length || !online) return;
    const labels = [];
    for (const updated of updates) {
      const label =
        updated === "notice"
          ? t("New drill notification", "नई अभ्यास सूचना", "नवीन सराव सूचना")
          : updated === "weather"
            ? t("Weather updated", "मौसम अपडेट", "हवामान अद्यतन")
            : t("New disaster update", "नई आपदा जानकारी", "नवीन आपत्ती माहिती");
      labels.push(label);
      if (
        space.data?.notifications &&
        "Notification" in window &&
        Notification.permission === "granted"
      ) {
        try {
          new Notification("ResQ AI", {
            body: label,
            tag: "resq-" + updated,
            icon: "/mark.svg",
          });
        } catch {
          labels.push(
            t(
              "Browser notifications unavailable. See the inbox.",
              "सूचना के लिए इनबॉक्स देखें।",
              "सूचना इनबॉक्समध्ये पहा.",
            ),
          );
        }
      }
    }
    toast(labels.join(" · "));
  }, [notices.data, weather, live.data, online, space.data, toast, t]);
  function item(p: Page, icon = true) {
    const Icon = markers[p];
    return (
      <button
        key={p}
        aria-current={page === p ? "page" : undefined}
        onClick={() => go(p)}
      >
        {icon && <Icon />}
        {names[p]}
      </button>
    );
  }
  const more = (
    <>
      {extra
        .filter((p) => !scope.hosted || p !== "settings")
        .map((p) => item(p))}
      <div className="menu-label">
        {t("Workspaces", "कार्यस्थान", "कार्यक्षेत्र")}
      </div>
      {work
        .filter((p) => scope.test || p === "research" || p === scope.user)
        .map((p) => item(p))}
      <button onClick={selectTheme}>
        {dark ? <Sun /> : <Moon />}
        {dark
          ? t("Light mode", "लाइट मोड", "प्रकाश मोड")
          : t("Dark mode", "डार्क मोड", "गडद मोड")}
      </button>
    </>
  );
  const role = work.includes(page) && page !== "research";
  return (
    <App.Provider
      value={{
        ...app,
        live: live.data,
        feedError: live.error || "",
        space: space.data,
        alerts: alerts.data || [],
      }}
    >
      <a
        className="skip"
        href="#content"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("content")?.focus();
        }}
      >
        Skip to content
      </a>
      <div className={home ? "landscape" : "inner-top"}>
        <header className="wrap mast">
          <button className="brand" onClick={() => go("home")}>
            <img src="/mark.svg" alt="" />
            ResQ AI
          </button>
          <nav>
            {nav.map((p) => item(p, false))}
            <Pop name={t("More", "और", "अधिक")} label={t("More", "और", "अधिक")}>
              {more}
            </Pop>
          </nav>
          <div className="tools">
            <Pop
              name={"Language " + lang.toUpperCase()}
              className="lang"
              label={
                <>
                  <Globe2 />
                  {lang.toUpperCase()}
                </>
              }
            >
              {(Object.keys(locale) as Lang[]).map((l) => (
                <button key={l} lang={l} onClick={() => selectLang(l)}>
                  {locale[l]}
                  {lang === l && <Check />}
                </button>
              ))}
            </Pop>
            <button
              className="bell icon"
              aria-label={t("Notifications", "सूचनाएँ", "सूचना")}
              onClick={() => open("bell")}
            >
              <Bell />
              {(unread ||
                (recent &&
                  read("seen-" + region, "") !==
                    recent.id + recent.updated_at)) && <i />}
            </button>
            {!signed ? (
              <button
                className="btn primary top-button"
                onClick={() => go("account")}
              >
                {t("Sign in", "लॉग इन", "प्रवेश करा")}
              </button>
            ) : home ? (
              <button
                className="btn primary top-button"
                onClick={() => go("reports")}
              >
                <ClipboardList />
                {names.reports}
                {queued ? " (" + queued + ")" : ""}
              </button>
            ) : (
              <button className="btn danger top-button" onClick={sos}>
                <Radio />
                {scope.hosted
                  ? t("Try SOS drill", "SOS अभ्यास", "SOS सराव")
                  : t("Send SOS", "SOS भेजें", "SOS पाठवा")}
              </button>
            )}
            <Pop
              name="Menu"
              className="mobile-nav"
              arrow={false}
              label={<Menu />}
            >
              {nav.map((p) => item(p))}
              {more}
            </Pop>
          </div>
        </header>
        {(!online || queued > 0) && (
          <button
            className="sync-note"
            onClick={() => go(scope.user === "citizen" ? "reports" : page)}
          >
            {!online && (
              <>
                <WifiOff />
                {t("Offline", "ऑफ़लाइन", "ऑफलाइन")}
              </>
            )}{" "}
            {queued > 0 && queued + " " + t("pending", "बाकी", "बाकी")}
          </button>
        )}
        {scope.hosted && (
          <div className="sync-note">
            {t(
              "Temporary public demo · Synthetic records only · May sleep or reset · External emergency delivery unavailable",
              "सार्वजनिक अभ्यास · केवल काल्पनिक रिकॉर्ड · सेवा रुक सकती है या डेटा मिट सकता है · आपात सेवाओं को सूचना नहीं भेजी जाती",
              "सार्वजनिक सराव · केवळ काल्पनिक नोंदी · सेवा थांबू शकते किंवा नोंदी मिटू शकतात · आपत्कालीन सेवांना सूचना पाठवल्या जात नाहीत",
            )}
          </div>
        )}
        {home && <Hero />}
      </div>
      <main
        className={"wrap " + (home ? "home-main" : "inner stack")}
        id="content"
        tabIndex={-1}
      >
        {!home && (
          <div className="between title">
            <h1>{names[page]}</h1>
            <RegionButton />
          </div>
        )}
        {role && (
          <div className="between">
            <small>
              Local exercise · {space.data?.name || "Workspace"} · simulated
              dispatch
            </small>
            {scope.test && page !== "admin" && (
              <button className="btn light" onClick={() => other(!alt)}>
                Switch to {alt ? "first" : "second"}{" "}
                {page === "ngo" ? "partner" : page}
              </button>
            )}
          </div>
        )}
        {(page === "operator" ||
          page === "admin" ||
          page === "reports" ||
          page === "guide") && (
          <button className="btn light" onClick={() => go("messages")}>
            <MessagesSquare />
            {names.messages}
          </button>
        )}
        {page === "water" ? (
          <Water />
        ) : page === "messages" ? (
          <District key={region} />
        ) : page === "account" ||
          (page === "settings" && scope.hosted) ||
          (!signed && (["reports", "settings"].includes(page) || role)) ? (
          <Account />
        ) : role && !scope.test && page !== scope.user ? (
          <p>This workspace requires approved district membership.</p>
        ) : role && space.error && (online || page !== "responder") ? (
          <RetryWorkspace error={space.error} retry={space.retry} />
        ) : role ? (
          <>
            {page === "admin" && scope.uid && <Applications />}
            <Workspace key={page} />
          </>
        ) : page === "home" ? (
          <Home />
        ) : page === "alerts" ? (
          <>
            <Alerts />
            {signed && !scope.hosted && <Regional />}
          </>
        ) : page === "weather" ? (
          <Forecast />
        ) : page === "reports" ? (
          <Reports />
        ) : page === "map" || page === "facilities" ? (
          <Places key={page} facilities={page === "facilities"} />
        ) : page === "guide" ? (
          <Guide />
        ) : page === "contacts" ? (
          <Contacts />
        ) : page === "research" ? (
          <>
            <Research />
            <Damage />
            <Outlook />
            <Impacts />
          </>
        ) : (
          <Preferences dark={dark} theme={selectTheme} />
        )}
      </main>
      <footer className="wrap between">
        <div>
          <b>ResQ AI</b>
          <small>
            {t(
              "Local drill · No emergency dispatch",
              "स्थानीय अभ्यास · कोई बचाव सेवा नहीं",
              "स्थानिक सराव · आपत्कालीन सेवा नाही",
            )}{" "}
            · <a href="tel:112">112</a>
          </small>
        </div>
        <div className="row">
          <a
            href={weather?.source.url || weatherUrl}
            target="_blank"
            rel="noreferrer"
          >
            {weather?.window === "UTC"
              ? "MET Norway · adapted forecast"
              : "Weather by Open-Meteo"}
          </a>
          {weather?.window === "UTC" && (
            <a
              href="https://creativecommons.org/licenses/by/4.0/"
              target="_blank"
              rel="noreferrer"
            >
              CC BY 4.0
            </a>
          )}
          <button onClick={() => go("contacts")}>{names.contacts}</button>
          <button onClick={() => go(scope.hosted ? "account" : "settings")}>
            {scope.hosted
              ? t("Demo controls", "अभ्यास सेटिंग", "सराव सेटिंग्ज")
              : names.settings}
          </button>
        </div>
      </footer>
    </App.Provider>
  );
}
function RetryWorkspace({
  error,
  retry,
}: {
  error: string;
  retry: () => void;
}) {
  return (
    <div className="panel stack">
      {error}
      <button className="btn" onClick={retry}>
        Retry
      </button>
    </div>
  );
}
function Notifications({ close }: { close: () => void }) {
  const { region, t, go, lang, scope, page } = useApp();
  const space = useData<Space>("/workspace");
  const { data, error } = useData<Notice[]>("/notifications", 5000);
  const live = useData<LiveFeed>(
    "/live?region=" + region + "&language=" + lang,
    120000,
    true,
  );
  const { act, problem } = useAction();
  const w = live.data?.weather,
    events = live.data?.events.filter((e) => !e.stale) || [],
    recent = events[0];
  useEffect(() => {
    if (recent) save("seen-" + region, recent.id + recent.updated_at);
  }, [region, recent]);
  return (
    <Modal title={t("Notifications", "सूचनाएँ", "सूचना")} close={close}>
      <div className="between">
        {!scope.hosted && <NotificationToggle space={space.data} />}
        {data?.some((n) => !n.read) && (
          <button
            className="link"
            onClick={() => act("/notifications/read", {})}
          >
            {t("Mark all read", "पढ़ा हुआ चिह्नित करें", "वाचले म्हणून नोंदवा")}
          </button>
        )}
      </div>
      {error || problem}
      {data?.slice(0, 20).map((n) => (
        <button
          className="inbox"
          key={n.id}
          onClick={() =>
            go(
              /Message #|New reply on #/.test(n.message)
                ? "messages"
                : n.alert_id
                  ? "alerts"
                  : scope.user === "citizen"
                    ? "reports"
                    : page,
            )
          }
        >
          <b>
            {!n.read && "● "}
            {n.message}
          </b>
          <small>{stamp(n.created_at, lang)}</small>
        </button>
      ))}
      {w && (
        <button className="inbox" onClick={() => go("weather")}>
          <b>
            {region} · {w.condition} · {Math.round(w.temperature)}°C
          </b>
          <small>
            {stamp(w.time, lang)} · {w.source.name}
          </small>
        </button>
      )}
      {events.slice(0, 4).map((e) => (
        <button className="inbox" key={e.id} onClick={() => go("alerts")}>
          <b>{e.title}</b>
          <small>
            {e.scope} · {e.source} · {stamp(e.time, lang)}
          </small>
        </button>
      ))}
      {!w && !events.length && !data?.length && (
        <small>
          {t("No recent updates", "कोई नई जानकारी नहीं", "नवीन माहिती नाही")}
        </small>
      )}
    </Modal>
  );
}
