"use client";
import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  X,
  ChevronDown,
  RefreshCw,
  ArrowUpRight,
  CloudRain,
  ThermometerSun,
  Sprout,
  CloudLightning,
  Waves,
  Activity,
  Mountain,
  Flame,
  Tornado,
  MapPin,
} from "lucide-react";
import type {
  FeedRegion,
  FeedLanguage,
  FeedHazard,
  LiveFeed,
} from "./feed-types";
export type Region = FeedRegion;
export type Lang = FeedLanguage;
export type Hazard = FeedHazard;
export const hazards: Hazard[] = [
  "flood",
  "earthquake",
  "cyclone",
  "landslide",
  "wildfire",
  "heat",
  "drought",
  "storm",
];
export const symbols = {
  flood: Waves,
  earthquake: Activity,
  landslide: Mountain,
  cyclone: Tornado,
  wildfire: Flame,
  heat: ThermometerSun,
  drought: Sprout,
  storm: CloudLightning,
  weather: CloudRain,
};
export type Side =
  "citizen" | "operator" | "ngo" | "responder" | "admin" | "researcher";
export type Page =
  | "home"
  | "account"
  | "messages"
  | "water"
  | "alerts"
  | "map"
  | "guide"
  | "reports"
  | "operator"
  | "responder"
  | "ngo"
  | "admin"
  | "research"
  | "facilities"
  | "settings"
  | "weather"
  | "contacts";
export type Scope = {
  region: Region;
  user: string;
  uid?: number;
  test?: boolean;
  hosted?: boolean;
  firebase?: boolean;
};
export type Notice = {
  id: number;
  created_at: string;
  message: string;
  read: boolean;
  report_id: number | null;
  alert_id: number | null;
};
export type Named = { id: number; name: string };
export type Space = Named & {
  role: Side;
  region: Region;
  language: Lang;
  consent: boolean;
  notifications: boolean;
  bookmarks: number[];
  responders: Named[];
  organizations: Named[];
  org_id: number | null;
};
export type Bulletin = {
  id: number;
  hazard: Hazard;
  title: string;
  message: string;
  translations: Partial<Record<Lang, string>>;
  region: Region;
  expires_at: string;
  status: string;
  version: number;
  created_at: string;
  updated_at: string;
};
export type Shelter = Named & {
  region: Region;
  location: string;
  lat: number;
  lng: number;
  capacity: number | null;
  verified: boolean;
  updated_at: string;
};
export class Failure extends Error {
  constructor(
    public status: number,
    detail: string,
  ) {
    super(detail);
  }
}
export async function api<T>(
  path: string,
  scope: Scope,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  key?: string,
  raw = false,
): Promise<T> {
  const headers: Record<string, string> = {
    "x-resq-user": scope.user,
    "x-resq-region": scope.region,
  };
  if (scope.uid) headers["x-resq-account"] = String(scope.uid);
  if (method !== "GET") headers["Idempotency-Key"] = key || crypto.randomUUID();
  if (body !== undefined && !(body instanceof FormData))
    headers["Content-Type"] = "application/json";
  const response = await fetch("/api/v1" + path, {
    method,
    headers,
    body: body instanceof FormData ? body : JSON.stringify(body),
    cache: "no-store",
    signal: AbortSignal.timeout(37000),
  });
  if (!response.ok) {
    const d = (await response.json().catch(() => null))?.detail;
    throw new Failure(
      response.status,
      typeof d === "string"
        ? d
        : response.status === 422
          ? "Check the form fields."
          : "Could not reach the service. Try again.",
    );
  }
  return raw ? ((await response.blob()) as T) : await response.json();
}
export const describe = (e: unknown) =>
  e instanceof Error ? e.message : "Please try again.";
export const stamp = (
  t?: string | null,
  lang: Lang = "en",
  onlyTime = false,
) =>
  t
    ? new Date(t).toLocaleString(lang + "-IN", {
        timeZone: "Asia/Kolkata",
        ...(!onlyTime ? { month: "short", day: "numeric" } : {}),
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";
export function ago(time: string, lang: Lang) {
  const d = Math.max(0, (Date.now() - Date.parse(time)) / 60000);
  return new Intl.RelativeTimeFormat(lang + "-IN", {
    numeric: "auto",
    style: "short",
  }).format(
    -Math.floor(d < 60 ? d : d < 1440 ? d / 60 : d / 1440),
    d < 60 ? "minute" : d < 1440 ? "hour" : "day",
  );
}
export function read<T>(name: string, initial: T): T {
  try {
    return (
      JSON.parse(localStorage.getItem("resq:" + name) ?? "null") ?? initial
    );
  } catch {
    return initial;
  }
}
export function save(name: string, value: unknown) {
  try {
    localStorage.setItem("resq:" + name, JSON.stringify(value));
  } catch {}
}
export type Translate = (
  english: string,
  hindi: string,
  marathi: string,
) => string;
export type Shell = {
  lang: Lang;
  t: Translate;
  scope: Scope;
  online: boolean;
  go: (p: Page) => void;
  page: Page;
  refresh: () => void;
  revision: number;
  toast: (message: string) => void;
  sos: () => void;
  space?: Space;
  region: Region;
  live?: LiveFeed;
  alerts: Bulletin[];
  feedError: string;
  openRegion: () => void;
};
export const App = createContext<Shell | null>(null);
export function useApp() {
  return useContext(App)!;
}
export function useData<T>(
  path: string | null,
  interval = 0,
  cache = false,
  enabled = true,
) {
  const { scope, revision, online } = useApp();
  const [value, set] = useState<{
    key: string;
    data?: T;
    error?: string;
    cached?: boolean;
  }>({ key: "" });
  const key = scope.region + scope.user + (scope.uid ?? "") + path;
  const [tick, retry] = useState(0);
  useEffect(() => {
    if (!path || !enabled) return;
    let disposed = false,
      busy = false;
    const get = async () => {
      if (busy) return;
      busy = true;
      try {
        const data = await api<T>(path, scope);
        if (!disposed) {
          set({ key, data });
          if (cache) save("cache:" + key, data);
        }
      } catch (e) {
        if (!disposed)
          set((v) => ({
            key,
            data:
              v.key === key && v.data
                ? v.data
                : cache
                  ? read<T | undefined>("cache:" + key, undefined)
                  : undefined,
            error: describe(e),
            cached: true,
          }));
      } finally {
        busy = false;
      }
    };
    void get();
    const id = interval ? window.setInterval(get, interval) : undefined;
    return () => {
      disposed = true;
      clearInterval(id);
    };
  }, [path, scope, key, revision, interval, cache, online, tick, enabled]);
  return {
    ...(value.key === key
      ? value
      : { key, data: undefined, error: undefined, cached: false }),
    retry: () => retry((i) => i + 1),
  };
}
export function hazardName(h: Hazard | "weather", t: Translate) {
  return {
    flood: t("Flood", "बाढ़", "पूर"),
    earthquake: t("Earthquake", "भूकंप", "भूकंप"),
    landslide: t("Landslide", "भूस्खलन", "दरड कोसळणे"),
    cyclone: t("Cyclone", "चक्रवात", "चक्रीवादळ"),
    heat: t("Extreme heat", "भीषण गर्मी", "उष्णतेची लाट"),
    drought: t("Drought", "सूखा", "दुष्काळ"),
    storm: t("Thunderstorm", "आंधी और बिजली", "वादळ आणि वीज"),
    wildfire: t("Wildfire", "जंगल की आग", "वणवा"),
    weather: t("Weather", "मौसम", "हवामान"),
  }[h];
}
export function HazardOptions() {
  const { t } = useApp();
  return hazards.map((h) => (
    <option key={h} value={h}>
      {hazardName(h, t)}
    </option>
  ));
}
export function Modal({
  title,
  children,
  close,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  wide?: boolean;
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(o) => {
        if (!o) close();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="shade" />
        <Dialog.Content
          aria-describedby={undefined}
          className={"modal stack " + (wide ? "wide" : "")}
        >
          <div className="between">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close className="icon" aria-label="Close">
              <X />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function Pop({
  label,
  children,
  className = "",
  name,
  arrow = true,
}: {
  label: ReactNode;
  children: ReactNode;
  className?: string;
  name: string;
  arrow?: boolean;
}) {
  const [open, toggle] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    function out(e: Event) {
      if (!ref.current?.contains(e.target as Node)) toggle(false);
    }
    document.addEventListener("click", out);
    document.addEventListener("focusin", out);
    return () => {
      document.removeEventListener("click", out);
      document.removeEventListener("focusin", out);
    };
  }, [open]);
  return (
    <div
      className={"pop " + className}
      ref={ref}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          toggle(false);
          ref.current?.querySelector("button")?.focus();
        }
      }}
    >
      <button
        className="trigger"
        aria-label={name}
        aria-expanded={open}
        onClick={() => toggle(!open)}
      >
        {label}
        {arrow && <ChevronDown size={14} />}
      </button>
      {open && (
        <div
          className="popover"
          onClick={(e) => {
            if ((e.target as Element).closest("button,a")) toggle(false);
          }}
        >
          {children}
        </div>
      )}
    </div>
  );
}
export function RegionButton() {
  const { openRegion, region, t } = useApp();
  return (
    <button className="region" onClick={openRegion}>
      <MapPin size={16} />
      {region}, {t("Maharashtra", "महाराष्ट्र", "महाराष्ट्र")}
      <ChevronDown size={14} />
    </button>
  );
}
export function External({
  url,
  children,
}: {
  url: string;
  children: ReactNode;
}) {
  return (
    <a className="link" target="_blank" rel="noreferrer" href={url}>
      {children}
      <ArrowUpRight size={14} />
    </a>
  );
}
export function Retry({ error, retry }: { error?: string; retry: () => void }) {
  const { t } = useApp();
  return (
    <div className="empty" role="status">
      {error || t("Loading…", "लोड हो रहा है…", "लोड होत आहे…")}
      {error && (
        <button className="link" onClick={retry}>
          <RefreshCw />
          {t("Retry", "फिर कोशिश करें", "पुन्हा प्रयत्न करा")}
        </button>
      )}
    </div>
  );
}
export function useAction() {
  const { scope, refresh, toast, t } = useApp();
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const pending = useRef({ payload: "", key: "" });
  async function act(
    path: string,
    body: unknown,
    done?: () => void,
    method = "POST",
  ) {
    if (busy) return;
    const payload = JSON.stringify([path, scope, body, method]);
    if (pending.current.payload !== payload)
      pending.current = { payload, key: crypto.randomUUID() };
    setBusy(true);
    setError("");
    try {
      await api(path, scope, body, method, pending.current.key);
      pending.current.payload = "";
      refresh();
      done?.();
      toast(t("Saved", "सहेजा गया", "जतन केले"));
      return true;
    } catch (e) {
      setError(describe(e));
      if (e instanceof Failure && e.status === 409) refresh();
    } finally {
      setBusy(false);
    }
  }
  return {
    act,
    busy,
    error,
    problem: error ? (
      <p role="alert" className="error">
        {error}
      </p>
    ) : null,
  };
}
export function entries(form: HTMLFormElement) {
  return Object.fromEntries(
    Array.from(new FormData(form)).filter(([, v]) => v !== ""),
  ) as Record<string, string>;
}

export function useClock() {
  const [now, set] = useState(0);
  useEffect(() => {
    set(Date.now());
    const id = setInterval(() => set(Date.now()), 10000);
    return () => clearInterval(id);
  }, []);
  return now;
}
