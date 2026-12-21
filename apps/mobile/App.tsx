import { Water } from "./Water";
import { District } from "./District";
import type { Hub } from "./controls";
import React, { useState, useEffect, useRef } from "react";
import {
  Platform,
  ScrollView,
  View,
  Text,
  TextInput,
  Pressable,
  Linking,
  Alert,
  useColorScheme,
  StatusBar,
} from "react-native";
import {
  useAudioRecorder,
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
} from "expo-audio";
import * as Location from "expo-location";
import * as Images from "expo-image-picker";
import { randomUUID } from "expo-crypto";
import { File, Paths } from "expo-file-system";
import { base64 } from "@scure/base";
import MapView, { Marker } from "react-native-maps";
import {
  vault,
  restore,
  saveSession,
  type Session,
  type Journal,
  type Job,
  type Report,
} from "./storage";
import type { LiveFeed, Guidance, Contact } from "../web/app/feed-types";
const base =
  process.env.EXPO_PUBLIC_RESQ_API ||
  "http://" +
    (Platform.OS === "android" ? "10.0.2.2" : "127.0.0.1") +
    ":8181/api/v1";
if (
  !/^https:\/\//.test(base) &&
  !/^http:\/\/(127\.0\.0\.1|10\.0\.2\.2):\d+\//.test(base)
)
  throw Error("Use HTTPS");
const cloud = process.env.EXPO_PUBLIC_FIREBASE === "1";
const initial: Journal = { jobs: [], reports: [] };
type Vault = Awaited<ReturnType<typeof vault>>;
class SessionChanged extends Error {}
const retryable = (code?: string) =>
  !code ||
  code === "retry" ||
  code === "408" ||
  code === "429" ||
  Number(code) >= 500;
export default function App() {
  const [routineEnabled, setRoutineEnabled] = useState(false);
  const [auth, sign] = useState<Session | null>(null),
    [lang, select] = useState("en"),
    [region, area] = useState("Pune"),
    [menu, page] = useState("home"),
    [message, tell] = useState(""),
    [disconnected, disconnect] = useState(false),
    [loading, busy] = useState(false);
  const [form, change] = useState<Record<string, string>>({}),
    [journal, show] = useState<Journal>(initial),
    [feed, live] = useState<LiveFeed>(),
    [contacts, directory] = useState<Contact[]>([]),
    [guide, help] = useState<Guidance>(),
    [notes, inbox] = useState<{ id: number; message: string }[]>([]);
  const [voice, attach] = useState<string>(),
    [recording, mark] = useState(false);
  const recordingOwner = useRef<Vault | null>(null);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY, (status) => {
    if (!status.isFinished && !status.hasError) return;
    mark(false);
    void setAudioModeAsync({ allowsRecording: false }).catch(() => {});
    const audio = status.url ? new File(status.url) : null;
    try {
      if (!recordingOwner.current || recordingOwner.current !== store.current)
        return;
      if (
        status.hasError ||
        !audio?.exists ||
        !audio.size ||
        audio.size > 5 * 1024 * 1024
      )
        throw Error();
      attach(base64.encode(audio.bytesSync()));
    } catch {
      tell(
        t(
          "Voice unavailable. Continue with text.",
          "आवाज़ उपलब्ध नहीं। लिखकर भेजें।",
          "आवाज उपलब्ध नाही. मजकूर पाठवा.",
        ),
      );
    } finally {
      recordingOwner.current = null;
      if (audio?.exists) audio.delete();
    }
  });
  const [photo, image] = useState<string>(),
    [gps, fix] = useState<Record<string, number | string>>({}),
    [editing, edit] = useState<string | null>(null),
    [mode, switchMode] = useState("login");
  const [map, display] = useState(false);
  const store = useRef<Vault | null>(null),
    current = useRef<Session | null>(null),
    cleanup = useRef(Promise.resolve()),
    lock = useRef(false),
    sync = useRef<Vault | null>(null),
    detach = useRef<(() => void) | null>(null);
  const dark = useColorScheme() === "dark",
    bg = dark ? "#111e17" : "#eff5f1",
    paper = dark ? "#21392b" : "white",
    ink = dark ? "#f8fbf8" : "#143524";
  const t = (en: string, hi: string, mr: string) =>
    lang === "mr" ? mr : lang === "hi" ? hi : en;
  const tr = {
    home: t("Home", "घर", "मुख्यपृष्ठ"),
    reports: t("Reports", "रिपोर्ट", "अहवाल"),
    guide: t("Help", "सहायता", "मदत"),
    water: t("Water", "जल", "पाणी"),
    account: t("Account", "खाता", "खाते"),
  };
  function line(text: string, bold = false) {
    return (
      <Text
        selectable
        style={{
          color: ink,
          fontWeight: bold ? "700" : "400",
          fontSize: bold ? 21 : 16,
          lineHeight: bold ? 30 : 24,
        }}
      >
        {text}
      </Text>
    );
  }
  function button(title: string, tap: () => void, kind = false) {
    return (
      <Pressable
        key={title}
        accessibilityRole="button"
        disabled={loading}
        style={{
          minHeight: 46,
          justifyContent: "center",
          paddingHorizontal: 14,
          paddingVertical: 10,
          borderRadius: 13,
          backgroundColor: kind ? "#ad302a" : "#20472e",
        }}
        onPress={tap}
      >
        <Text style={{ color: "white", fontSize: 16, fontWeight: "600" }}>
          {title}
        </Text>
      </Pressable>
    );
  }
  function field(key: string, title: string, secret = false) {
    return (
      <View key={key}>
        {line(title)}
        <TextInput
          accessibilityLabel={title}
          autoCapitalize="none"
          secureTextEntry={secret}
          style={{
            backgroundColor: paper,
            borderColor: "#758e7d",
            borderWidth: 1,
            color: ink,
            padding: 13,
            borderRadius: 12,
            fontSize: 17,
          }}
          value={form[key] || ""}
          onChangeText={(s) => change({ ...form, [key]: s })}
        />
      </View>
    );
  }
  async function api<T>(
    path: string,
    body?: unknown,
    id = randomUUID() as string,
    session = auth,
    method?: "DELETE",
  ): Promise<T> {
    if (session && session !== current.current) throw new SessionChanged();
    const file = body instanceof FormData;
    const res = await fetch(base + path, {
      method: method ?? (body ? "POST" : "GET"),
      headers: {
        "x-resq-region": region,
        "Idempotency-Key": id,
        ...(session
          ? {
              Authorization: "Bearer " + session.token,
              "x-resq-account": String(session.user.id),
            }
          : {}),
        ...(!file && body ? { "Content-Type": "application/json" } : {}),
      },
      body: file ? body : body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(18000),
    });
    const checkSession = () => {
      if (session && session !== current.current) throw new SessionChanged();
    };
    checkSession();
    if (!res.ok) {
      const detail = await res.json().catch(() => ({}));
      checkSession();
      if (
        session &&
        (res.status === 401 ||
          (res.status === 403 && detail.detail === "Membership suspended"))
      ) {
        closeSession(false);
        throw new SessionChanged();
      }
      throw Error(res.status + " " + (detail.detail || "Retry later"));
    }
    const result = await res.json();
    checkSession();
    return result;
  }
  async function run(fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    busy(true);
    tell("");
    try {
      await fn();
    } catch (e) {
      if (e instanceof SessionChanged) return;
      tell(
        /fetch failed|network request|java\.net|timeout/i.test(String(e))
          ? t(
              "Connection unavailable. Check your network and try again.",
              "कनेक्शन उपलब्ध नहीं है। नेटवर्क जाँचकर फिर कोशिश करें।",
              "कनेक्शन उपलब्ध नाही. नेटवर्क तपासून पुन्हा प्रयत्न करा.",
            )
          : String(e),
      );
    } finally {
      busy(false);
      lock.current = false;
    }
  }
  function closeSession(discard: boolean) {
    const v = store.current;
    current.current = null;
    store.current = null;
    recordingOwner.current = null;
    detach.current?.();
    detach.current = null;
    setRoutineEnabled(false);
    sign(null);
    inbox([]);
    show(initial);
    change({});
    fix({});
    image(undefined);
    attach(undefined);
    edit(null);

    display(false);
    disconnect(false);
    switchMode("login");
    page(discard ? "home" : "account");
    tell(
      discard
        ? ""
        : t(
            "Session ended. Sign in again to resume pending changes.",
            "सत्र समाप्त हुआ। बाकी बदलाव भेजने के लिए फिर लॉग इन करें।",
            "सत्र संपले. प्रलंबित बदल पाठवण्यासाठी पुन्हा प्रवेश करा.",
          ),
    );
    cleanup.current = Promise.allSettled([
      saveSession(base, cloud, null),
      ...(cloud ? [require("./push").withdraw()] : []),
      (async () => {
        if (discard) await v?.clear();
        else v?.lock();
      })(),
      (async () => {
        if (!cloud) return;
        const { getAuth, signOut } =
          await import("@react-native-firebase/auth");
        await signOut(getAuth());
      })(),
    ]).then((results) => {
      if (results.some((r) => r.status === "rejected")) {
        tell(
          t(
            "Device cleanup incomplete. Keep this device private.",
            "डिवाइस का डेटा पूरी तरह नहीं मिटा। डिवाइस निजी रखें।",
            "फोनवरील माहिती पूर्णपणे पुसली नाही. फोन सुरक्षित ठेवा.",
          ),
        );
      }
    });
    return cleanup.current;
  }
  async function logout() {
    if (!auth || auth !== current.current) return;
    // Initiate server revocation with the current token. A slow or unavailable
    // server must not block removing access to private data on this device.
    const revocation = Promise.resolve()
      .then(() =>
        fetch(base + "/auth/logout", {
          method: "POST",
          headers: {
            Authorization: "Bearer " + auth.token,
            "x-resq-account": String(auth.user.id),
            "x-resq-region": auth.user.region,
            "Idempotency-Key": randomUUID(),
          },
          signal: AbortSignal.timeout(18000),
        }),
      )
      .then((r) => r.ok || r.status === 401)
      .catch(() => false);
    await closeSession(true);
    void revocation.then((done) => {
      if (!done && !current.current)
        tell(
          (prev) =>
            prev ||
            t(
              "Signed out here. Server revocation unconfirmed. Review devices when online.",
              "यहाँ लॉग आउट हुआ। सर्वर की पुष्टि बाकी है। ऑनलाइन होने पर डिवाइस जाँचें।",
              "येथे सत्र बंद केले. सर्व्हरची पुष्टी बाकी आहे. ऑनलाइन झाल्यावर उपकरणे तपासा.",
            ),
        );
    });
  }
  async function enter(s: Session) {
    await cleanup.current;
    if (
      !Number.isFinite(Date.parse(s.expires)) ||
      Date.parse(s.expires) <= Date.now()
    ) {
      await closeSession(false);
      return;
    }
    const v = await vault(base, cloud, s.user.id);
    const snapshot = v.read();
    await saveSession(base, cloud, s);
    current.current = s;
    store.current = v;
    show(snapshot);
    tell("");
    disconnect(false);
    area(s.user.region);
    sign(s);
    change({});
    page("home");
  }
  function save(v: Vault, j: Journal) {
    if (v !== store.current) throw Error("Session changed");
    v.save(j);
    show(j);
  }
  async function flush(force = false) {
    const v = store.current;
    if (!v || !auth || auth !== current.current || sync.current === v) return;
    sync.current = v;
    try {
      for (const item of v.read().jobs) {
        if (v !== store.current) return;
        if ((!force && item.next > Date.now()) || !retryable(item.error))
          continue;
        let temp: File | undefined;
        try {
          if (!item.receipt) {
            const r = await api<Report>(item.path, item.payload, item.id);
            item.receipt = r.id;
            const j = v.read();
            save(v, {
              ...j,
              jobs: j.jobs.map((a) => (a.id === item.id ? item : a)),
            });
          }
          for (const field of ["photo", "voice"] as const) {
            const content = item[field];
            if (!content) continue;
            const ext = field === "photo" ? ".jpg" : ".m4a";
            temp = new File(Paths.cache, item.id + ext);
            temp.create({ overwrite: true });
            await temp.write(base64.decode(content));
            const body = new FormData();
            body.append("file", {
              uri: temp.uri,
              type: field === "photo" ? "image/jpeg" : "audio/mp4",
              name: field + ext,
            } as unknown as Blob);
            await api(
              "/reports/" + item.receipt + "/media",
              body,
              item.id + "-" + field,
            );
            if (temp.exists) temp.delete();
            delete item[field];
          }
          const j = v.read();
          save(v, { ...j, jobs: j.jobs.filter((a) => a.id !== item.id) });
        } catch (e) {
          if (v !== store.current) return;
          item.tries++;
          item.error = /^Error: (\d{3})\b/.exec(String(e))?.[1] || "retry";
          item.next = Date.now() + Math.min(300000, 2000 * 2 ** item.tries);
          const j = v.read();
          save(v, {
            ...j,
            jobs: j.jobs.map((a) => (a.id === item.id ? item : a)),
          });
        } finally {
          if (temp?.exists) temp.delete();
        }
      }
      const reports = await api<Report[]>("/reports");
      save(v, { ...v.read(), reports });
      const messages =
        await api<{ id: number; message: string }[]>("/notifications");
      if (v === store.current) {
        inbox(messages);
        disconnect(false);
        const synced = v.read().jobs.length === 0;
        tell((prev) =>
          prev === t("Saved on device", "डिवाइस में सहेजा", "फोनवर जतन केले") &&
          synced
            ? t("Synced", "सिंक पूरा", "सिंक झाले")
            : prev,
        );
      }
    } finally {
      if (sync.current === v) sync.current = null;
    }
  }
  function enqueue(
    path: string,
    payload: Record<string, unknown>,
    file?: string,
    audio?: string,
  ) {
    const v = store.current;
    if (!v || auth !== current.current) return;
    const job: Job = {
      id: randomUUID(),
      path,
      payload,
      photo: file,
      voice: audio,
      tries: 0,
      next: 0,
    };
    try {
      const j = v.read();
      const replacing = path === "/reports" ? editing : null;
      if (
        replacing &&
        !j.jobs.some(
          (a) =>
            a.id === replacing &&
            !a.receipt &&
            ["413", "422"].includes(a.error || ""),
        )
      ) {
        tell(
          t(
            "Reopen the pending report.",
            "बाकी रिपोर्ट फिर खोलें।",
            "प्रलंबित अहवाल पुन्हा उघडा.",
          ),
        );
        return;
      }
      save(v, {
        ...j,
        jobs: [...j.jobs.filter((a) => a.id !== replacing), job],
      });
    } catch {
      tell(
        t(
          "Unable to save. Check device storage and retry.",
          "सहेजा नहीं गया। स्टोरेज जाँचें और फिर कोशिश करें।",
          "जतन करता आले नाही. साठवण जागा तपासा आणि पुन्हा प्रयत्न करा.",
        ),
      );
      return;
    }
    image(undefined);
    attach(undefined);
    edit(null);
    fix({});
    change({});
    page("reports");
    tell(t("Saved on device", "डिवाइस में सहेजा", "फोनवर जतन केले"));
    void flush().catch(() => {
      if (v === store.current) disconnect(true);
    });
  }
  function revise(item: Job) {
    const {
      description,
      location,
      needs,
      people,
      hazard,
      lat,
      lng,
      accuracy,
      captured_at,
    } = item.payload;
    change({
      description: String(description || ""),
      location: String(location || ""),
      people: people == null ? "" : String(people),
      needs: Array.isArray(needs) ? needs.join(", ") : "",
      hazard: String(hazard || "flood"),
    });
    fix(
      typeof lat === "number" && typeof lng === "number"
        ? {
            lat,
            lng,
            ...(typeof accuracy === "number" ? { accuracy } : {}),
            ...(typeof captured_at === "string" ? { captured_at } : {}),
          }
        : {},
    );
    image(item.photo);
    attach(item.voice);
    edit(item.id);
    page("sos");
  }
  function discardJob(item: Job, dropMedia = false) {
    const v = store.current;
    if (!v || auth !== current.current) return;
    try {
      const j = v.read();
      const target = j.jobs.find((a) => a.id === item.id);
      if (!target || retryable(target.error)) return;
      if (dropMedia && target.receipt) {
        if (target.photo) delete target.photo;
        else delete target.voice;
        target.next = 0;
        target.tries = 0;
        delete target.error;
      }
      const hasMore = dropMedia && (target.photo || target.voice);
      save(v, {
        ...j,
        jobs: hasMore ? j.jobs : j.jobs.filter((a) => a.id !== target.id),
      });
      if (editing === target.id) {
        edit(null);
        change({});
        fix({});
        image(undefined);
        attach(undefined);
      }
      if (hasMore)
        void flush().catch(() => {
          if (v === store.current) disconnect(true);
        });
    } catch {
      tell(
        t(
          "Could not update the queue.",
          "कतार नहीं बदली।",
          "रांग बदलता आली नाही.",
        ),
      );
    }
  }
  useEffect(() => {
    if (menu !== "sos" && recording) {
      recordingOwner.current = null;
      void recorder.stop().catch(() => mark(false));
    }
  }, [menu, recording, recorder]);
  useEffect(() => {
    if (!auth) return;
    const expire = () => {
      if (auth !== current.current || Date.parse(auth.expires) > Date.now())
        return;
      void closeSession(false);
    };
    const timer = setInterval(expire, 5000);
    return () => clearInterval(timer);
  }, [auth]);
  useEffect(() => {
    let active = true;
    busy(true);
    void restore(base, cloud)
      .then((s) => (active && s ? enter(s) : undefined))
      .catch((e) => {
        if (active) tell(String(e));
      })
      .finally(() => {
        if (active) busy(false);
      });
    return () => {
      active = false;
      detach.current?.();
    };
  }, []);
  useEffect(() => {
    let active = true;
    const check = () =>
      void flush().catch(() => {
        if (active) disconnect(true);
      });
    check();
    const timer = setInterval(check, 20000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [auth, region, lang]);
  useEffect(() => {
    let active = true;
    live(undefined);
    directory([]);
    help(undefined);
    async function load<T>(
      path: string,
      apply: (v: T) => void,
      cache: boolean,
    ) {
      const f = new File(
        Paths.document,
        "public-" + path.replace(/[^a-z0-9]/gi, "_"),
      );
      try {
        const data = await api<T>(path, undefined, randomUUID(), null);
        if (active) apply(data);
        if (cache) {
          f.create({ overwrite: true });
          await f.write(JSON.stringify(data));
        }
      } catch {
        if (
          active &&
          cache &&
          f.exists &&
          Date.now() - (f.modificationTime ?? 0) < 86400000
        ) {
          apply(JSON.parse(f.textSync()));
          tell("Offline · cached");
        } else if (active)
          tell(t("Data unavailable", "डेटा उपलब्ध नहीं", "माहिती उपलब्ध नाही"));
      }
    }
    const query = "?region=" + region + "&language=" + lang;
    const refresh = () => void load<LiveFeed>("/live" + query, live, false);
    refresh();
    void load<Contact[]>("/contacts" + query, directory, true);
    void load<Guidance>("/guidance?language=" + lang, help, true);
    const timer = setInterval(refresh, 300000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [region, lang]);
  useEffect(() => {
    if (!cloud || !auth) return;
    let active = true;
    const push: typeof import("./push") = require("./push");
    void push
      .enrolled(auth)
      .then(async (enabled) => {
        if (!enabled || !active || current.current !== auth || detach.current)
          return;
        setRoutineEnabled(true);
        const cancel = await push.enable(
          (token) =>
            api("/routine/register", { token, language: lang, consent: true }),
          auth,
          true,
          () => {
            if (active) tell("Could not refresh routine notifications.");
          },
        );
        if (active && current.current === auth) detach.current = cancel;
        else cancel();
      })
      .catch(() => {
        if (active)
          tell(
            "Check notification permissions or reconnect to resume updates.",
          );
      });
    const open = async (ref: string) => {
      try {
        const receipt = await api<{ kind: string }>(
          "/routine/" + ref + "/observe",
          {},
        );
        if (!active) return;
        // Authorize again after a tap, even if the notification arrived before logout.
        page(
          ["tank_check", "farm_plan", "water_budget"].includes(receipt.kind)
            ? "water"
            : receipt.kind === "account_update"
              ? "account"
              : "home",
        );
        void flush().catch(() => {});
      } catch {
        if (active) tell("Update unavailable for this session.");
      }
    };
    const stop = require("./push").listen(open);
    return () => {
      active = false;
      stop();
    };
  }, [auth]);
  const staff = auth?.user.role === "responder";
  const mapsEnabled =
    Platform.OS !== "android" || !!process.env.EXPO_PUBLIC_MAPS_ANDROID;
  const row = {
    flexDirection: "row" as const,
    flexWrap: "wrap" as const,
    gap: 8,
  };
  const card = {
    backgroundColor: paper,
    borderRadius: 20,
    padding: 16,
    gap: 12,
  };
  const hub: Hub = {
    auth,
    region,
    lang,
    ink,
    paper,
    card,
    row,
    t,
    button,
    line,
    tell,
    run,
    call: (path, body, id, method) => api(path, body, id, auth, method),
    help: () => page("guide"),
    signedIn: () => !!auth && current.current === auth,
  };
  return (
    <ScrollView
      contentContainerStyle={{
        padding: 18,
        paddingTop: 58,
        paddingBottom: 90,
        gap: 16,
        backgroundColor: bg,
        flexGrow: 1,
      }}
      keyboardShouldPersistTaps="handled"
    >
      <StatusBar barStyle={dark ? "light-content" : "dark-content"} />
      {line("✳  ResQ AI     /     " + region, true)}
      {line(
        t(
          "Drill only · No emergency dispatch",
          "केवल अभ्यास · बचाव सेवा नहीं",
          "फक्त सराव · बचाव सेवा नाही",
        ),
      )}
      <View style={row}>
        {["en", "hi", "mr"].map((l, i) =>
          button(["English", "हिन्दी", "मराठी"][i], () => select(l)),
        )}
        {!auth &&
          ["Pune", "Mumbai", "Nagpur"]
            .filter((city) => city !== region)
            .map((city) => button(city, () => area(city)))}
      </View>
      <View style={row}>
        {auth?.user.role === "citizen" &&
          button(t("District help", "जिला सहायता", "जिल्हा मदत"), () =>
            page("messages"),
          )}
        {Object.entries(tr).map(([key, title]) =>
          button(title, () => page(key)),
        )}
      </View>
      {message ? line(message) : null}
      {auth &&
        disconnected &&
        line(
          t(
            "Sync unavailable. Check your connection or session.",
            "सिंक नहीं हो सका। कनेक्शन या सत्र जाँचें।",
            "सिंक करता आले नाही. कनेक्शन किंवा सत्र तपासा.",
          ),
        )}
      {loading ? line("…") : null}
      {menu === "home" && (
        <>
          {button(
            staff ? tr.reports : "SOS · " + t("Report", "रिपोर्ट", "अहवाल"),
            () => page(auth ? (staff ? "reports" : "sos") : "account"),
            true,
          )}
          {button(t("Emergency contacts", "आपात संपर्क", "आपत्कालीन संपर्क"), () =>
            page("guide"),
          )}
          <View style={card}>
            {line(t("Weather", "मौसम", "हवामान"), true)}
            {feed?.weather ? (
              <>
                {line(
                  feed.weather.temperature + " °C · " + feed.weather.condition,
                  true,
                )}
                {line(
                  feed.weather.source.name +
                    " · " +
                    feed.weather.source.status +
                    " · " +
                    (feed.weather.source.observed_at || feed.weather.time),
                )}
                {feed.weather.window === "UTC" &&
                  line(
                    "05:30 – 05:30 IST · MET Norway · 6 h · CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/",
                  )}
                {feed.weather.daily.map((d) => (
                  <View key={d.date}>
                    {line(
                      d.date +
                        " · " +
                        d.rain_mm +
                        " mm" +
                        (d.rain_chance == null
                          ? ""
                          : " · " + d.rain_chance + "%"),
                    )}
                  </View>
                ))}
              </>
            ) : (
              line("—")
            )}
          </View>
          {feed?.events.slice(0, 10).map((e) => (
            <View key={e.id} style={card}>
              {line(e.title, true)}
              {line(
                e.source + " · " + e.updated_at + (e.stale ? " · stale" : ""),
              )}
            </View>
          ))}
          {notes.map((n) => (
            <View key={n.id} style={card}>
              {line(n.message)}
            </View>
          ))}
        </>
      )}
      {menu === "guide" && (
        <>
          {contacts.map((c) =>
            button(
              c.name + " · " + c.number,
              () => void Linking.openURL("tel:" + c.number),
            ),
          )}
          {guide?.guides.map((g) => (
            <View style={card} key={g.title}>
              {line(g.title, true)}
              {line(g.text)}
              {button(g.publisher, () => void Linking.openURL(g.url))}
            </View>
          ))}
        </>
      )}
      {menu === "messages" && auth?.user.role === "citizen" && (
        <District
          key={JSON.stringify([auth.user.id, region, lang])}
          hub={hub}
          queue={enqueue}
          water={() => page("water")}
        />
      )}
      {menu === "water" && (
        <Water
          key={JSON.stringify([auth?.user.id, region, lang])}
          weather={feed?.region === region ? feed.weather : null}
          hub={hub}
        />
      )}
      {menu === "account" &&
        (auth ? (
          <View style={card}>
            {line(auth.user.name + " · " + auth.user.role)}
            {cloud && (
              <>
                {line(
                  t(
                    "Optional reminders only. No emergency warnings. Delivery is restricted to authorized test devices.",
                    "केवल वैकल्पिक अनुस्मारक। आपात चेतावनी नहीं। केवल अधिकृत परीक्षण उपकरण।",
                    "फक्त ऐच्छिक स्मरणपत्रे. आपत्कालीन इशारे नाहीत. फक्त अधिकृत चाचणी उपकरणे.",
                  ),
                )}
                {button(
                  routineEnabled
                    ? t(
                        "Refresh routine notifications",
                        "सूचनाएँ रीफ़्रेश करें",
                        "सूचना पुन्हा तपासा",
                      )
                    : t(
                        "Enable routine notifications",
                        "नियमित सूचनाएँ चालू करें",
                        "नियमित सूचना सुरू करा",
                      ),
                  () =>
                    void run(async () => {
                      detach.current?.();
                      detach.current = null;
                      const push: typeof import("./push") = require("./push");
                      const stop = await push.enable(
                        (token) =>
                          api("/routine/register", {
                            token,
                            language: lang,
                            consent: true,
                          }),
                        auth,
                        false,
                        () => {
                          if (current.current === auth)
                            tell("Could not refresh routine notifications.");
                        },
                      );
                      if (current.current !== auth) {
                        stop();
                        return;
                      }
                      detach.current = stop;
                      setRoutineEnabled(true);
                      tell(
                        t(
                          "Registered for routine updates",
                          "सूचनाएँ पंजीकृत हुईं",
                          "सूचना नोंदवल्या",
                        ),
                      );
                    }),
                )}
                {button(
                  t(
                    "Turn off routine notifications",
                    "नियमित सूचनाएँ बंद करें",
                    "नियमित सूचना बंद करा",
                  ),
                  () =>
                    void run(async () => {
                      detach.current?.();
                      detach.current = null;
                      setRoutineEnabled(false);
                      await require("./push").withdraw(() =>
                        api(
                          "/routine/register",
                          undefined,
                          undefined,
                          auth,
                          "DELETE",
                        ),
                      );
                      tell(
                        t(
                          "Routine notifications off",
                          "नियमित सूचनाएँ बंद हैं",
                          "नियमित सूचना बंद आहेत",
                        ),
                      );
                    }),
                )}
              </>
            )}
            {button(t("Sign out", "लॉग आउट", "बाहेर पडा"), () =>
              Alert.alert(
                t("Sign out?", "लॉग आउट करें?", "बाहेर पडायचे?"),
                t(
                  "This clears local reports and unsent changes.",
                  "स्थानीय रिपोर्ट और अनभेजे बदलाव मिट जाएँगे।",
                  "फोनवरील अहवाल आणि न पाठवलेले बदल हटतील.",
                ),
                [
                  { text: t("Cancel", "रद्द करें", "रद्द करा") },
                  {
                    text: t("Sign out", "लॉग आउट", "बाहेर पडा"),
                    onPress: () => void run(logout),
                  },
                ],
              ),
            )}
          </View>
        ) : (
          <View style={card}>
            <View style={row}>
              {["login", "register", "verify", "recover", "reset"].map((m) =>
                button(
                  (
                    {
                      login: t("Sign in", "लॉग इन", "प्रवेश"),
                      register: t("Register", "पंजीकरण", "नोंदणी"),
                      verify: t("Verify", "सत्यापन", "पडताळा"),
                      recover: t("Recover", "खाता वापस पाएँ", "खाते पुनर्प्राप्ती"),
                      reset: t("Reset", "पासवर्ड बदलें", "पासवर्ड बदला"),
                    } as Record<string, string>
                  )[m],
                  () => {
                    change({});
                    switchMode(m);
                  },
                ),
              )}
            </View>
            {mode === "register" && field("name", t("Name", "नाम", "नाव"))}
            {["login", "register", "recover"].includes(mode)
              ? field("email", t("Email", "ईमेल", "ईमेल"))
              : field(
                  "code",
                  t("Local mailbox code", "स्थानीय मेल कोड", "स्थानिक मेल कोड"),
                )}
            {["login", "register", "reset"].includes(mode) &&
              field("password", t("Password", "पासवर्ड", "पासवर्ड"), true)}
            {mode === "login" &&
              field(
                "otp",
                t("Authenticator code", "प्रमाणीकरण कोड", "प्रमाणीकरण कोड"),
              )}
            {button(
              t("Continue", "आगे", "पुढे"),
              () =>
                void run(async () => {
                  const { name, password, email, otp, code } = form;
                  if (mode === "login") {
                    await enter(
                      await api("/auth/login", {
                        email,
                        password,
                        otp: otp || "",
                        device: Platform.OS,
                        native: true,
                      }),
                    );
                    return;
                  }
                  if (mode === "register")
                    await api("/auth/register", {
                      name,
                      password,
                      email,
                      region,
                    });
                  else if (mode === "recover")
                    await api("/auth/recover", { email });
                  else
                    await api("/auth/redeem", {
                      code,
                      password: mode === "reset" ? password : undefined,
                    });
                  switchMode(
                    mode === "register"
                      ? "verify"
                      : mode === "recover"
                        ? "reset"
                        : "login",
                  );
                  tell(
                    "Check the private local mailbox for verification or reset codes.",
                  );
                }),
            )}
            {cloud &&
              button(
                "Firebase sign in",
                () =>
                  void run(async () => {
                    const { getAuth, signInWithEmailAndPassword } =
                      await import("@react-native-firebase/auth");
                    const { user } = await signInWithEmailAndPassword(
                      getAuth(),
                      form.email,
                      form.password,
                    );
                    await enter(
                      await api("/auth/exchange", {
                        provider: "firebase",
                        token: await user.getIdToken(true),
                        native: true,
                        region,
                      }),
                    );
                  }),
              )}
          </View>
        ))}
      {menu === "sos" && auth && !staff && (
        <View style={card}>
          {line("SOS · " + region, true)}
          {editing &&
            line(
              t(
                "Editing a rejected drill report",
                "अस्वीकृत अभ्यास रिपोर्ट में बदलाव",
                "नाकारलेल्या सराव अहवालात बदल",
              ),
            )}
          {field("description", t("What happened?", "क्या हुआ?", "काय झाले?"))}
          {field("location", t("Landmark", "स्थान", "ठिकाण"))}
          {field("people", t("People affected", "प्रभावित लोग", "बाधित व्यक्ती"))}
          {field("needs", t("Needs", "ज़रूरतें", "गरजा"))}
          <View style={row}>
            {[
              "flood",
              "cyclone",
              "wildfire",
              "landslide",
              "earthquake",
              "heat",
              "drought",
              "storm",
            ].map((h) => button(h, () => change({ ...form, hazard: h })))}
          </View>
          {button(
            gps.lat ? "✓ GPS" : "GPS",
            () =>
              void run(async () => {
                if (
                  !(await Location.requestForegroundPermissionsAsync()).granted
                )
                  return tell(
                    t(
                      "GPS unavailable. Enter a landmark.",
                      "GPS उपलब्ध नहीं। स्थान लिखें।",
                      "GPS उपलब्ध नाही. ठिकाण लिहा.",
                    ),
                  );
                if (auth !== current.current) return;
                const p = await Location.getCurrentPositionAsync({
                  accuracy: Location.Accuracy.Balanced,
                });
                if (auth !== current.current) return;
                fix({
                  lat: p.coords.latitude,
                  lng: p.coords.longitude,
                  accuracy: p.coords.accuracy || 0,
                  captured_at: new Date(p.timestamp).toISOString(),
                });
              }),
          )}
          {gps.lat != null &&
            button(t("Remove GPS", "GPS हटाएँ", "GPS काढा"), () => fix({}))}
          {button(
            photo
              ? t("Remove photo", "फ़ोटो हटाएँ", "फोटो काढा")
              : t("Add photo", "फ़ोटो जोड़ें", "फोटो जोडा"),
            () =>
              void run(async () => {
                if (photo) return image(undefined);
                const r = await Images.launchImageLibraryAsync({
                  base64: true,
                  quality: 0.55,
                  mediaTypes: ["images"],
                });
                if (auth !== current.current) return;
                if (!r.canceled && r.assets[0].base64) {
                  if (r.assets[0].base64.length > 6500000)
                    throw Error("Select a smaller photo");
                  image(r.assets[0].base64);
                }
              }),
          )}
          {button(
            recording
              ? t("Stop recording", "रिकॉर्डिंग रोकें", "रेकॉर्डिंग थांबवा")
              : voice
                ? t("Remove voice note", "आवाज़ हटाएँ", "आवाज काढा")
                : t(
                    "Record voice · up to 45 s",
                    "आवाज़ रिकॉर्ड करें · 45 सेकंड",
                    "आवाज नोंदवा · 45 सेकंद",
                  ),
            () =>
              void run(async () => {
                if (recording) {
                  await recorder.stop();
                  return;
                }
                if (voice) return attach(undefined);
                if (!(await requestRecordingPermissionsAsync()).granted)
                  return tell(
                    t(
                      "Microphone denied. You can still type.",
                      "माइक की अनुमति नहीं। लिखकर भेजें।",
                      "माइकची परवानगी नाही. मजकूर पाठवा.",
                    ),
                  );
                if (auth !== current.current) return;
                await setAudioModeAsync({
                  allowsRecording: true,
                  playsInSilentMode: true,
                });
                await recorder.prepareToRecordAsync();
                if (auth !== current.current) {
                  await recorder.stop();
                  return;
                }
                recordingOwner.current = store.current;
                recorder.record({ forDuration: 45 });
                mark(true);
              }),
          )}
          {button(
            t("Confirm drill · ", "अभ्यास की पुष्टि · ", "सरावाची पुष्टी · ") +
              (form.hazard || "flood"),
            () => {
              if (recording)
                return tell(
                  t(
                    "Stop recording first",
                    "पहले रिकॉर्डिंग रोकें",
                    "आधी रेकॉर्डिंग थांबवा",
                  ),
                );
              if (!form.description?.trim())
                return tell(t("Add a description", "विवरण लिखें", "वर्णन लिहा"));
              const count = form.people?.trim();
              if (count && (!/^\d+$/.test(count) || Number(count) > 100000))
                return tell(
                  t(
                    "Enter 0–100000 people.",
                    "लोगों की संख्या 0–100000 लिखें।",
                    "व्यक्तींची संख्या 0–100000 लिहा.",
                  ),
                );
              if (
                form.description.length > 2400 ||
                (form.location?.length || 0) > 400 ||
                (form.needs?.length || 0) > 120
              )
                return tell(
                  t(
                    "Limits: description 2400, landmark 400, needs 120 characters.",
                    "विवरण 2400, स्थान 400 और ज़रूरतें 120 अक्षर तक लिखें।",
                    "वर्णन 2400, ठिकाण 400 आणि गरजा 120 अक्षरांपर्यंत लिहा.",
                  ),
                );
              enqueue(
                "/reports",
                {
                  client_id: randomUUID(),
                  hazard: form.hazard || "flood",
                  description: form.description,
                  ...(count ? { people: Number(count) } : {}),
                  location: form.location || "",
                  needs: form.needs?.trim() ? [form.needs.trim()] : [],
                  ...gps,
                },
                photo,
                voice,
              );
            },
            true,
          )}
        </View>
      )}
      {menu === "reports" &&
        (auth ? (
          <>
            {line(
              tr.reports +
                " · " +
                journal.jobs.length +
                t(" pending", " बाकी", " प्रलंबित"),
              true,
            )}
            {button(
              t("Retry sync", "पुनः प्रयास", "पुन्हा प्रयत्न"),
              () => void run(() => flush(true)),
            )}
            {journal.jobs.map((item) => (
              <View key={item.id} style={card}>
                {line(
                  item.receipt
                    ? "#" +
                        item.receipt +
                        t(
                          " received · media pending",
                          " प्राप्त · मीडिया बाकी",
                          " मिळाले · माध्यम बाकी",
                        )
                    : item.path.startsWith("/threads")
                      ? t(
                          "District message saved on device",
                          "जिला संदेश डिवाइस पर है",
                          "जिल्हा संदेश फोनवर आहे",
                        )
                      : item.path === "/reports"
                        ? t(
                            "Report saved on device",
                            "रिपोर्ट डिवाइस पर है",
                            "अहवाल फोनवर आहे",
                          )
                        : t(
                            "Action saved on device",
                            "कार्रवाई डिवाइस पर है",
                            "कृती फोनवर आहे",
                          ),
                )}
                {line(
                  item.error === "409"
                    ? t(
                        "Conflict. Review the current report.",
                        "काम बदल गया है। नई रिपोर्ट देखें।",
                        "काम बदलले आहे. नवा अहवाल पहा.",
                      )
                    : !retryable(item.error)
                      ? item.receipt
                        ? t(
                            "Upload rejected. The report is still received.",
                            "फ़ाइल अस्वीकृत। रिपोर्ट मिल गई है।",
                            "फाइल नाकारली. अहवाल मिळाला आहे.",
                          )
                        : t(
                            "Change rejected. Review before resubmitting.",
                            "बदलाव अस्वीकृत। दोबारा भेजने से पहले जाँचें।",
                            "बदल नाकारला. पुन्हा पाठवण्यापूर्वी तपासा.",
                          ) +
                          " (" +
                          item.error +
                          ")"
                      : item.error
                        ? t(
                            "Waiting to retry",
                            "फिर प्रयास की प्रतीक्षा",
                            "पुन्हा प्रयत्नाची प्रतीक्षा",
                          )
                        : t("Pending", "बाकी", "प्रलंबित"),
                )}
                {item.path === "/reports" &&
                  !item.receipt &&
                  ["413", "422"].includes(item.error || "") &&
                  button(
                    t("Edit rejected report", "रिपोर्ट सुधारें", "अहवाल दुरुस्त करा"),
                    () => revise(item),
                  )}
                {!retryable(item.error) &&
                  button(
                    item.receipt && (item.photo || item.voice)
                      ? item.photo
                        ? t(
                            "Discard rejected photo",
                            "अस्वीकृत फ़ोटो हटाएँ",
                            "नाकारलेला फोटो काढा",
                          )
                        : t(
                            "Discard rejected voice note",
                            "अस्वीकृत आवाज़ हटाएँ",
                            "नाकारलेला आवाज काढा",
                          )
                      : t(
                          "Discard stale change and review",
                          "पुराना बदलाव हटाकर समीक्षा करें",
                          "जुना बदल काढून तपासा",
                        ),
                    () =>
                      Alert.alert(
                        t(
                          "Discard this local change?",
                          "स्थानीय बदलाव हटाएँ?",
                          "स्थानिक बदल काढायचा?",
                        ),
                        undefined,
                        [
                          {
                            text: t("Cancel", "रद्द करें", "रद्द करा"),
                            style: "cancel",
                          },
                          {
                            text: t("Discard", "हटाएँ", "काढा"),
                            style: "destructive",
                            onPress: () => discardJob(item, !!item.receipt),
                          },
                        ],
                      ),
                  )}
              </View>
            ))}
            {mapsEnabled
              ? button(t("Map / list", "नक्शा / सूची", "नकाशा / सूची"), () =>
                  display(!map),
                )
              : line(
                  t(
                    "Map unavailable · list view",
                    "नक्शा उपलब्ध नहीं · सूची",
                    "नकाशा उपलब्ध नाही · यादी",
                  ),
                )}
            {map && mapsEnabled && (
              <MapView
                style={{ height: 240 }}
                initialRegion={{
                  latitude:
                    region === "Nagpur"
                      ? 21.1458
                      : region === "Pune"
                        ? 18.52
                        : 19.08,
                  longitude:
                    region === "Nagpur"
                      ? 79.0882
                      : region === "Pune"
                        ? 73.85
                        : 72.88,
                  latitudeDelta: 0.8,
                  longitudeDelta: 0.8,
                }}
              >
                {journal.reports.map((r) =>
                  r.lat != null && r.lng != null ? (
                    <Marker
                      key={r.id}
                      coordinate={{ latitude: r.lat, longitude: r.lng }}
                      title={"#" + r.id}
                    />
                  ) : null,
                )}
              </MapView>
            )}
            {journal.reports.map((r: Report) => (
              <View key={r.id} style={card}>
                {line("#" + r.id + " · " + r.status, true)}
                {line(r.description)}
                {line([r.location, r.priority, ...(r.needs || [])].join(" · "))}
                {field("note" + r.id, t("Note", "टिप्पणी", "नोंद"))}
                <View style={row}>
                  {(staff
                    ? r.status === "assigned"
                      ? ["accept", "handoff"]
                      : r.status === "accepted"
                        ? ["note", "handoff", "resolve"]
                        : []
                    : ["followup", "request_cancel", "dispute"]
                  ).map((action) =>
                    button(
                      (
                        {
                          accept: t("Accept", "स्वीकार करें", "स्वीकारा"),
                          handoff: t("Handoff", "सौंपें", "हस्तांतर करा"),
                          note: t("Add note", "टिप्पणी जोड़ें", "नोंद जोडा"),
                          resolve: t("Resolve", "समाधान", "निकाल नोंदवा"),
                          followup: t("Follow up", "अपडेट दें", "पाठपुरावा"),
                          request_cancel: t(
                            "Request cancellation",
                            "रद्द करने का अनुरोध",
                            "रद्द करण्याची विनंती",
                          ),
                          dispute: t(
                            "Request review",
                            "समीक्षा माँगें",
                            "पुनरावलोकन मागा",
                          ),
                        } as Record<string, string>
                      )[action],
                      () => {
                        const note = form["note" + r.id];
                        if (!note)
                          return tell(
                            t("Add a note", "टिप्पणी लिखें", "नोंद लिहा"),
                          );
                        enqueue("/reports/" + r.id + "/actions", {
                          note,
                          version: r.version,
                          action,
                        });
                      },
                    ),
                  )}
                </View>
              </View>
            ))}
          </>
        ) : (
          button(tr.account, () => page("account"))
        ))}
    </ScrollView>
  );
}
