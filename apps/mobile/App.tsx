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
export default function App() {
  const [auth, sign] = useState<Session | null>(null),
    [lang, select] = useState("en"),
    [region, area] = useState("Pune"),
    [menu, page] = useState("home"),
    [message, tell] = useState(""),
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
    [mode, switchMode] = useState("login");
  const [map, display] = useState(false),
    [water, estimate] = useState<{ stored: number; overflow: number }>();
  const store = useRef<Vault | null>(null),
    lock = useRef(false),
    sync = useRef(false),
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
  ): Promise<T> {
    const file = body instanceof FormData;
    const res = await fetch(base + path, {
      method: body ? "POST" : "GET",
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
    if (!res.ok) {
      const detail = await res.json().catch(() => ({}));
      throw Error(res.status + " " + (detail.detail || "Retry later"));
    }
    return res.json();
  }
  async function run(fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    busy(true);
    tell("");
    try {
      await fn();
    } catch (e) {
      tell(String(e));
    } finally {
      busy(false);
      lock.current = false;
    }
  }
  async function enter(s: Session) {
    if (
      !Number.isFinite(Date.parse(s.expires)) ||
      Date.parse(s.expires) <= Date.now()
    ) {
      await saveSession(null);
      throw Error("Session expired. Sign in again to resume.");
    }
    const v = await vault(s.user.id);
    show(v.read());
    store.current = v;
    await saveSession(s);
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
    if (!v || !auth || sync.current) return;
    sync.current = true;
    try {
      for (const item of v.read().jobs) {
        if ((!force && item.next > Date.now()) || item.error?.startsWith("409"))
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
            temp.write(base64.decode(content));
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
          item.tries++;
          item.error = String(e).replace("Error: ", "");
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
      if (v === store.current) inbox(messages);
    } finally {
      sync.current = false;
    }
  }
  function enqueue(
    path: string,
    payload: Record<string, unknown>,
    file?: string,
    audio?: string,
  ) {
    const v = store.current;
    if (!v) return;
    const j = v.read(),
      job: Job = {
        id: randomUUID(),
        path,
        payload,
        photo: file,
        voice: audio,
        tries: 0,
        next: 0,
      };
    save(v, { ...j, jobs: [...j.jobs, job] });
    image(undefined);
    attach(undefined);
    fix({});
    change({});
    page("reports");
    tell(t("Saved on device", "डिवाइस में सहेजा", "फोनवर जतन केले"));
    void flush().catch(() => tell("Offline · Pending"));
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
      if (Date.parse(auth.expires) > Date.now()) return;
      detach.current?.();
      store.current = null;
      sign(null);
      inbox([]);
      show(initial);
      change({});
      fix({});
      image(undefined);
      attach(undefined);
      page("account");
      tell("Session expired. Sign in again to resume.");
      void saveSession(null);
    };
    const timer = setInterval(expire, 5000);
    return () => clearInterval(timer);
  }, [auth]);
  useEffect(() => {
    void restore()
      .then((s) => s && enter(s))
      .catch((e) => tell(String(e)));
    return () => detach.current?.();
  }, []);
  useEffect(() => {
    let active = true;
    const check = () =>
      void flush().catch(() => {
        if (active)
          tell(
            t(
              "Offline or session expired",
              "ऑफलाइन या सत्र समाप्त",
              "ऑफलाइन किंवा सत्र संपले",
            ),
          );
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
          f.write(JSON.stringify(data));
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
          button(region === "Pune" ? "Mumbai" : "Pune", () =>
            area(region === "Pune" ? "Mumbai" : "Pune"),
          )}
      </View>
      <View style={row}>
        {Object.entries(tr).map(([key, title]) =>
          button(title, () => page(key)),
        )}
      </View>
      {message ? line(message) : null}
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
                    feed.weather.time,
                )}
                {feed.weather.daily.map((d) => (
                  <View key={d.date}>
                    {line(
                      d.date +
                        " · " +
                        d.rain_mm +
                        " mm · " +
                        d.rain_chance +
                        "%",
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
      {menu === "water" && (
        <View style={card}>
          {[
            ["area", t("Area m²", "क्षेत्र m²", "क्षेत्रफळ m²")],
            ["rain", t("Rain mm", "बारिश mm", "पाऊस mm")],
            ["efficiency", t("Efficiency 0–1", "दक्षता 0–1", "कार्यक्षमता 0–1")],
            ["capacity", t("Capacity L", "क्षमता L", "क्षमता L")],
            ["fill", t("Fill L", "मौजूदा पानी L", "सध्याचा साठा L")],
          ].map(([key, title]) => field(key, title))}
          {button(
            t("Calculate", "गणना करें", "गणना करा"),
            () =>
              void run(async () =>
                estimate(
                  await api(
                    "/water/calculate",
                    Object.fromEntries(
                      ["area", "rain", "efficiency", "capacity", "fill"].map(
                        (k) => [k, form[k]?.trim() ? Number(form[k]) : null],
                      ),
                    ),
                  ),
                ),
              ),
          )}
          {water &&
            line(
              water.stored +
                " L · " +
                t("Overflow", "बहाव", "ओसंडले") +
                " " +
                water.overflow +
                " L",
              true,
            )}
        </View>
      )}
      {menu === "account" &&
        (auth ? (
          <View style={card}>
            {line(auth.user.name + " · " + auth.user.role)}
            {cloud &&
              button(
                "Enable routine notifications",
                () =>
                  void run(async () => {
                    detach.current?.();
                    detach.current = await require("./push").enable(
                      (token: string) =>
                        api("/routine/register", {
                          token,
                          language: lang,
                          consent: true,
                        }),
                    );
                    tell("Registered for routine updates");
                  }),
              )}
            {button(t("Sign out", "लॉग आउट", "बाहेर पडा"), () =>
              Alert.alert(
                "Sign out?",
                "This clears local reports and unsent changes.",
                [
                  { text: "Cancel" },
                  {
                    text: "Sign out",
                    onPress: () =>
                      void run(async () => {
                        if (sync.current) throw Error("Sync running");
                        await api("/auth/logout", {});
                        detach.current?.();
                        await store.current?.clear();
                        store.current = null;
                        sign(null);
                        inbox([]);
                        show(initial);
                        change({});
                        fix({});
                        image(undefined);
                        attach(undefined);
                        page("home");
                      }),
                  },
                ],
              ),
            )}
          </View>
        ) : (
          <View style={card}>
            <View style={row}>
              {["login", "register", "verify", "recover", "reset"].map((m) =>
                button(m, () => switchMode(m)),
              )}
            </View>
            {mode === "register" && field("name", t("Name", "नाम", "नाव"))}
            {["login", "register", "recover"].includes(mode)
              ? field("email", "Email")
              : field("code", "Local mailbox code")}
            {["login", "register", "reset"].includes(mode) &&
              field("password", t("Password", "पासवर्ड", "पासवर्ड"), true)}
            {mode === "login" && field("otp", "Authenticator code")}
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
          {field("description", t("What happened?", "क्या हुआ?", "काय झाले?"))}
          {field("location", t("Landmark", "स्थान", "ठिकाण"))}
          {field("needs", "Needs")}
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
                  throw Error("GPS unavailable. Enter a landmark.");
                const p = await Location.getCurrentPositionAsync({
                  accuracy: Location.Accuracy.Balanced,
                });
                fix({
                  lat: p.coords.latitude,
                  lng: p.coords.longitude,
                  accuracy: p.coords.accuracy || 0,
                  captured_at: new Date(p.timestamp).toISOString(),
                });
              }),
          )}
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
                await setAudioModeAsync({
                  allowsRecording: true,
                  playsInSilentMode: true,
                });
                await recorder.prepareToRecordAsync();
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
              if (!form.description?.trim()) return tell("Add a description");
              enqueue(
                "/reports",
                {
                  client_id: randomUUID(),
                  hazard: form.hazard || "flood",
                  description: form.description,
                  location: form.location || "",
                  needs: form.needs ? [form.needs] : [],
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
            {line(tr.reports + " · " + journal.jobs.length + " pending", true)}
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
                    : "On device · " + item.path,
                )}
                {line(item.error || "Pending")}
                {item.error?.startsWith("409") &&
                  button("Discard stale change and review", () => {
                    const v = store.current!;
                    const j = v.read();
                    save(v, {
                      ...j,
                      jobs: j.jobs.filter((a) => a.id !== item.id),
                    });
                  })}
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
                  latitude: region === "Pune" ? 18.52 : 19.08,
                  longitude: region === "Pune" ? 73.85 : 72.88,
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
