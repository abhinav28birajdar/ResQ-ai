"use client";
import { useEffect, useState, useRef, type FormEvent } from "react";
import type { components } from "../../../packages/api/schema";
import {
  Camera,
  CheckCircle,
  ChevronRight,
  LocateFixed,
  Mic,
  Radio,
  StopCircle,
  RotateCw,
  Trash2,
} from "lucide-react";
import {
  api,
  describe,
  entries,
  HazardOptions,
  hazardName,
  Modal,
  Retry,
  stamp,
  useClock,
  useApp,
  useData,
  type Hazard,
  type Translate,
} from "./core";
import {
  discard,
  enqueue,
  pending,
  retryPending,
  seal,
  unseal,
  type Pending,
} from "./offline";
import { EventIcon } from "./Overview";
import { GeoMap } from "./GeoMap";
type Evidence = {
  id: number;
  type: string;
  expires_at: string;
  analysis: null | {
    model: string;
    flags: string[];
    transcript?: string;
    language?: string;
  };
};
type Report = {
  id: number;
  hazard: Hazard;
  description: string;
  location: string;
  lat: number | null;
  lng: number | null;
  accuracy: number | null;
  captured_at: string | null;
  people: number | null;
  needs: string[];
  review: string;
  priority: string | null;
  status: string;
  version: number;
  responder_id: number | null;
  linked_id: number | null;
  created_at: string;
  updated_at: string;
  analysis: null | {
    model: string;
    spans: { field: string; text: string; value: string }[];
    duplicates: {
      id: number;
      minutes: number;
      distance_m: number | null;
      similarity: number;
      conflicts: string[];
    }[];
    conflicts: string[];
  };
  history: {
    actor_id?: number;
    state?: {
      status: string;
      priority?: string;
      responder_id?: number;
      linked_id?: number;
    };
    location?: { location: string; lat?: number; lng?: number };
    action: string;
    note: string;
    role: string;
    version: number;
    created_at: string;
  }[];
  evidence: Evidence[];
};
const fileCap = 5 * 1024 * 1024;
export function AudioButton({ onReady }: { onReady: (file: Blob) => void }) {
  const { t } = useApp(),
    [rec, set] = useState(false),
    [error, fail] = useState(""),
    ref = useRef<MediaRecorder | null>(null);
  useEffect(
    () => () => {
      if (ref.current) {
        ref.current.ondataavailable = null;
        ref.current.stream.getTracks().forEach((s) => s.stop());
      }
    },
    [],
  );
  async function start() {
    if (rec) {
      ref.current?.stop();
      return;
    }
    let stream: MediaStream | undefined;
    try {
      fail("");
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const media = new MediaRecorder(stream);
      ref.current = media;
      media.ondataavailable = (e) => {
        if (e.data.size) onReady(e.data);
      };
      media.onstop = () => {
        media.stream.getTracks().forEach((s) => s.stop());
        set(false);
      };
      media.start();
      set(true);
      setTimeout(() => {
        if (media.state === "recording") media.stop();
      }, 60000);
    } catch {
      stream?.getTracks().forEach((s) => s.stop());
      fail(
        t(
          "Microphone unavailable. Type instead.",
          "माइक उपलब्ध नहीं। लिखें।",
          "माइक उपलब्ध नाही. लिहा.",
        ),
      );
    }
  }
  return (
    <>
      <button type="button" className="btn" onClick={start}>
        {rec ? <StopCircle /> : <Mic />}
        {rec
          ? t("Stop", "रोकें", "थांबा")
          : t("Record voice", "आवाज़ रिकॉर्ड करें", "आवाज रेकॉर्ड करा")}
      </button>
      {error && <small role="status">{error}</small>}
    </>
  );
}
function Attach({ files, set }: { files: Blob[]; set: (f: Blob[]) => void }) {
  const { t } = useApp();
  const [error, fail] = useState("");
  function add(file?: Blob) {
    if (!file) return;
    if (file.size > fileCap || !file.size || files.length >= 4) {
      fail(
        t(
          "Up to 4 files, 5 MB each.",
          "4 फाइलें, प्रत्येक 5 MB तक।",
          "4 फायली, प्रत्येकी 5 MB पर्यंत.",
        ),
      );
      return;
    }
    fail("");
    set([...files, file]);
  }
  return (
    <div className="stack tight">
      <div className="row">
        <label className="btn picker">
          <Camera />
          {t("Add photo or audio", "फ़ोटो या ऑडियो", "फोटो किंवा ऑडिओ")}
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp,audio/wav,audio/ogg,audio/webm,audio/mp4"
            onChange={(e) => {
              add(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
        <AudioButton onReady={add} />
      </div>
      {files.map((f, i) => (
        <div key={i} className="between">
          <small>
            {f instanceof File ? f.name : f.type} · {Math.ceil(f.size / 1024)}{" "}
            KB
          </small>
          <button
            type="button"
            className="icon"
            aria-label="Remove attachment"
            onClick={() => set(files.filter((_, j) => j !== i))}
          >
            <Trash2 />
          </button>
        </div>
      ))}
      {error && <p className="error">{error}</p>}
    </div>
  );
}
export function SOS({ close }: { close: () => void }) {
  const { scope, region, t, go, refresh, online } = useApp();
  const [files, set] = useState<Blob[]>([]),
    [coords, locate] = useState<GeolocationPosition>(),
    [gps, gpsState] = useState(""),
    [error, fail] = useState(""),
    [busy, send] = useState(false),
    [outcome, show] = useState("");
  const id = useRef("");
  function getGPS() {
    gpsState(t("Locating…", "खोज रहे हैं…", "शोधत आहे…"));
    const denied = () =>
      gpsState(
        t(
          "GPS unavailable. Enter a landmark or continue without it.",
          "GPS उपलब्ध नहीं। पता लिखें या बिना पते के भेजें।",
          "GPS उपलब्ध नाही. पत्ता लिहा किंवा पत्त्याशिवाय पाठवा.",
        ),
      );
    if (!navigator.geolocation) return denied();
    navigator.geolocation.getCurrentPosition(
      (p) => {
        locate(p);
        gpsState("±" + Math.round(p.coords.accuracy) + " m");
      },
      denied,
      { timeout: 8000 },
    );
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = entries(e.currentTarget);
    if (!f.description?.trim())
      return fail(t("Describe the situation.", "स्थिति लिखें।", "स्थिती लिहा."));
    id.current ||= crypto.randomUUID();
    send(true);
    fail("");
    try {
      const body: components["schemas"]["ReportInput"] = {
        ...f,
        hazard: f.hazard as Hazard,
        description: f.description,
        location: f.location || "",
        people: f.people ? Number(f.people) : undefined,
        needs:
          f.needs
            ?.split(",")
            .map((v) => v.trim())
            .filter(Boolean) || [],
        client_id: id.current,
        ...(coords
          ? {
              lat: coords.coords.latitude,
              lng: coords.coords.longitude,
              accuracy: coords.coords.accuracy,
              captured_at: new Date(coords.timestamp).toISOString(),
            }
          : {}),
      };
      const res = await enqueue(
        { ...scope, user: "citizen" },
        "/reports",
        body,
        files,
        undefined,
        id.current,
      );
      if (res.blocked && !res.received) {
        fail(res.error || "Check report fields");
        id.current = "";
        return;
      }
      const status = res.received
        ? t(
            "Received by the local server",
            "स्थानीय सर्वर को मिला",
            "स्थानिक सर्व्हरला मिळाले",
          ) +
          " #" +
          res.report +
          (res.error
            ? " · " +
              t("Attachment failed", "फ़ाइल नहीं भेजी गई", "फाइल पाठवली नाही")
            : "")
        : t(
            "Saved on this device. Waiting to sync.",
            "डिवाइस पर सहेजा गया। भेजना बाकी है।",
            "उपकरणावर जतन केले. पाठवणे बाकी.",
          );
      show(
        status +
          (res.skipped
            ? " · " +
              t(
                "Some attachments could not be saved. Add them again in My reports.",
                "कुछ फ़ाइलें नहीं सहेजी गईं। मेरी रिपोर्ट में फिर से जोड़ें।",
                "काही फायली जतन झाल्या नाहीत. माझे अहवाल मध्ये पुन्हा जोडा.",
              )
            : ""),
      );
      refresh();
    } catch (e) {
      fail(describe(e));
    } finally {
      send(false);
    }
  }
  return (
    <Modal
      title={t("Send SOS", "SOS भेजें", "SOS पाठवा")}
      close={() => {
        if (!busy) close();
      }}
    >
      <div className="warning">
        {t(
          "Local exercise only. No emergency service monitors these reports. For an emergency in India, call ",
          "केवल स्थानीय अभ्यास। कोई आपातकालीन सेवा इसे नहीं देखती। आपात स्थिति में कॉल करें ",
          "फक्त स्थानिक सराव. आपत्कालीन सेवा हे पाहत नाही. आपत्कालीन स्थितीत कॉल करा ",
        )}
        <a href="tel:112">112</a>.
      </div>
      {outcome ? (
        <div className="stack">
          <CheckCircle />
          <h3>{outcome}</h3>
          <button
            className="btn primary"
            onClick={() => {
              close();
              go("reports");
            }}
          >
            {t("Track report", "रिपोर्ट देखें", "अहवाल पहा")}
          </button>
        </div>
      ) : (
        <form className="stack" onSubmit={submit}>
          <div className="two">
            <label>
              {t("Incident type", "घटना का प्रकार", "घटनेचा प्रकार")}
              <select name="hazard">
                <HazardOptions />
              </select>
            </label>
            <label>
              {t("People affected", "प्रभावित लोग", "बाधित लोक")}
              <input
                type="number"
                min="0"
                max="100000"
                placeholder="—"
                name="people"
              />
            </label>
          </div>
          <label>
            {t("What happened?", "क्या हुआ?", "काय झाले?")}
            <textarea
              required
              name="description"
              maxLength={2400}
              placeholder={t(
                "Describe the situation and help needed",
                "स्थिति और ज़रूरत लिखें",
                "स्थिती आणि गरज लिहा",
              )}
            />
          </label>
          <label>
            {t("Location", "स्थान", "ठिकाण")} · {region}
            <input
              name="location"
              maxLength={400}
              placeholder={t(
                "Street or landmark",
                "सड़क या पहचान",
                "रस्ता किंवा खूण",
              )}
            />
          </label>
          <div className="row">
            <button
              className="link"
              type="button"
              onClick={() => {
                if (coords) {
                  locate(undefined);
                  gpsState("");
                } else getGPS();
              }}
            >
              <LocateFixed />
              {coords
                ? t("Remove GPS", "GPS हटाएँ", "GPS काढा")
                : t("Use my GPS location", "GPS का उपयोग करें", "GPS वापरा")}
            </button>
            <small role="status">{gps}</small>
          </div>
          <label>
            {t("Supplies needed", "आवश्यक सामग्री", "आवश्यक साहित्य")}
            <input
              name="needs"
              maxLength={120}
              placeholder={t(
                "Water, food, medicine",
                "पानी, भोजन, दवा",
                "पाणी, अन्न, औषधे",
              )}
            />
          </label>
          <Attach files={files} set={set} />
          <small>
            {t(
              "Optional files stay on this computer. Use exercise data only.",
              "वैकल्पिक फ़ाइलें इसी कंप्यूटर पर रहती हैं। अभ्यास डेटा ही दें।",
              "फायली याच संगणकावर राहतात. फक्त सरावासाठी माहिती द्या.",
            )}
          </small>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button className="btn danger" disabled={busy}>
            <Radio />
            {busy
              ? "…"
              : online
                ? t("Submit drill SOS", "अभ्यास SOS भेजें", "सराव SOS पाठवा")
                : t("Save SOS offline", "SOS ऑफलाइन सहेजें", "SOS ऑफलाइन जतन करा")}
          </button>
        </form>
      )}
    </Modal>
  );
}
function statusText(s: string, t: Translate) {
  return (
    (
      {
        received: t("Received", "प्राप्त", "प्राप्त"),
        acknowledged: t("Acknowledged", "समीक्षित", "दखल घेतली"),
        assigned: t("Assigned", "सौंपा गया", "नेमणूक झाली"),
        accepted: t("Accepted", "स्वीकृत", "स्वीकारले"),
        resolved: t("Resolved", "हल हुआ", "पूर्ण"),
        cancelled: t("Cancelled", "रद्द", "रद्द"),
      } as Record<string, string>
    )[s] || s
  );
}
function EvidenceView({ file: f }: { file: Evidence }) {
  const { scope, t } = useApp();
  const [url, set] = useState(""),
    [error, fail] = useState("");
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );
  return (
    <div className="inset stack">
      {url ? (
        f.type.startsWith("image") ? (
          <img alt="Report evidence" src={url} />
        ) : (
          <audio controls src={url} />
        )
      ) : (
        <button
          className="link"
          onClick={async () => {
            try {
              set(
                URL.createObjectURL(
                  await api<Blob>(
                    "/media/" + f.id,
                    scope,
                    undefined,
                    "GET",
                    undefined,
                    true,
                  ),
                ),
              );
            } catch (e) {
              fail(describe(e));
            }
          }}
        >
          {t("View evidence", "साक्ष्य देखें", "पुरावा पहा")} · {f.type}
        </button>
      )}
      {error}
      {f.analysis && (
        <>
          <small>
            {f.analysis.model} · {f.analysis.flags?.join(" · ")}
          </small>
          {f.analysis.transcript && <p>{f.analysis.transcript}</p>}
        </>
      )}
    </div>
  );
}
function Review({
  r,
  reports,
  close,
  update,
}: {
  r: Report;
  reports: Report[];
  close: () => void;
  update: (record: Report) => void;
}) {
  const { space, scope, refresh, t, lang, toast } = useApp();
  const [files, set] = useState<Blob[]>([]),
    [action, choose] = useState(""),
    [error, fail] = useState(""),
    [busy, working] = useState(false),
    [linked, pick] = useState(0);
  const [version, recheck] = useState(r.version);
  useEffect(() => {
    if (!action) recheck(r.version);
  }, [r.version, action]);
  const citizen = scope.user === "citizen",
    operator = space?.role === "operator",
    closed = ["resolved", "cancelled"].includes(r.status);
  const other = reports.find((s) => s.id === linked);
  const actions = citizen
    ? closed
      ? ["dispute"]
      : ["followup", "correct", "request_cancel", "dispute"]
    : operator
      ? closed
        ? ["reopen", "note"]
        : [
            r.status === "received" ? "acknowledge" : "prioritize",
            ...(r.status === "acknowledged"
              ? ["assign"]
              : r.responder_id
                ? ["reassign"]
                : []),
            "note",
            "correct",
            "flag",
            ...(r.linked_id
              ? ["unlink"]
              : reports.length > 1
                ? ["link", "keep"]
                : []),
            ...(r.status !== "received" ? ["resolve"] : []),
            "cancel",
          ]
      : closed
        ? ["note"]
        : [r.status === "assigned" ? "accept" : "resolve", "note", "handoff"];
  const labels: Record<string, string> = {
    followup: t("Add follow-up", "नई जानकारी", "नवीन माहिती"),
    correct: t("Correct location", "स्थान सुधारें", "ठिकाण दुरुस्त करा"),
    dispute: t("Dispute", "आपत्ति", "आक्षेप"),
    request_cancel: t(
      "Request cancellation",
      "रद्द करने का अनुरोध",
      "रद्द करण्याची विनंती",
    ),
  };
  async function decide(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    working(true);
    fail("");
    const obj: Record<string, string | number> = {
      ...entries(e.currentTarget),
      version,
    };
    for (const k of ["responder_id", "linked_id", "lat", "lng"])
      if (k in obj) obj[k] = Number(obj[k]);
    try {
      const res = await enqueue(
        scope,
        "/reports/" + r.id + "/actions",
        obj,
        action === "handoff" ? [] : files,
      );
      refresh();
      if (res.blocked && !res.received) {
        fail(res.error || "Review the latest version.");
        return;
      }
      if (res.record && "version" in res.record) update(res.record as Report);
      toast(
        res.skipped || (res.received && res.error)
          ? t(
              "Update recorded. Check attachments in My reports.",
              "बदलाव दर्ज हुआ। फ़ाइलें जाँचें।",
              "बदल नोंदवला. फायली तपासा.",
            )
          : res.received
            ? t("Report updated", "रिपोर्ट अपडेट हुई", "अहवाल बदलला")
            : t("Saved on device", "डिवाइस पर सहेजा गया", "उपकरणावर जतन केले"),
      );
      close();
    } catch (e) {
      fail(describe(e));
    } finally {
      working(false);
    }
  }
  return (
    <Modal
      wide
      title={"SOS #" + r.id + " · " + statusText(r.status, t)}
      close={close}
    >
      <div className="between">
        <span className="chip">
          {hazardName(r.hazard, t)} · {r.review}
        </span>
        <small>{stamp(r.created_at, lang)} IST</small>
      </div>
      <p>{r.description}</p>
      <p className="muted">
        {[
          r.location || scope.region,
          r.lat != null ? r.lat.toFixed(4) + ", " + r.lng?.toFixed(4) : "",
          r.accuracy ? "±" + Math.round(r.accuracy) + " m" : "",
          r.people != null ? r.people + " " + t("people", "लोग", "लोक") : "",
          r.needs.join(", "),
          r.priority,
          r.linked_id ? "Linked to #" + r.linked_id : "",
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {r.analysis && (
        <details className="inset">
          <summary>Analysis · human review required</summary>
          <small>{r.analysis.model}</small>
          {r.analysis.spans?.map((s, i) => (
            <p key={i}>
              {s.field} · “{s.text}” → {s.value}
            </p>
          ))}
          {r.analysis.conflicts?.map((s) => (
            <p key={s}>{s}</p>
          ))}
          {r.analysis.duplicates?.map((d) => (
            <p key={d.id}>
              Possible match #{d.id} · {d.minutes} min · {d.distance_m ?? "—"} m
              · similarity {d.similarity} {d.conflicts.join(", ")}
            </p>
          ))}
        </details>
      )}
      {r.evidence.length > 0 && (
        <div className="two">
          {r.evidence.map((f) => (
            <EvidenceView key={f.id} file={f} />
          ))}
        </div>
      )}
      <details open>
        <summary>
          {t("Report history", "रिपोर्ट इतिहास", "अहवालाचा इतिहास")}
        </summary>
        {r.history.map((h) => (
          <div className="history" key={h.version}>
            <small>
              {stamp(h.created_at, lang)} · {h.role}
              {h.actor_id ? " #" + h.actor_id : ""} · v{h.version}
            </small>{" "}
            <b>{statusText(h.action, t)}</b> {h.note}
            {h.state && (
              <p>
                <small>
                  {[
                    h.state.status,
                    h.state.priority,
                    h.state.responder_id ? "Team #" + h.state.responder_id : "",
                    h.state.linked_id ? "Linked #" + h.state.linked_id : "",
                    h.location?.location,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </p>
            )}
          </div>
        ))}
      </details>
      <form className="stack" onSubmit={decide}>
        <label>
          {t("Action", "कार्रवाई", "कृती")}
          <select
            name="action"
            required
            value={action}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">
              {t("Select action", "कार्रवाई चुनें", "कृती निवडा")}
            </option>
            {actions.map((a) => (
              <option key={a} value={a}>
                {labels[a] || a[0].toUpperCase() + a.slice(1)}
              </option>
            ))}
          </select>
        </label>
        {["prioritize", "acknowledge"].includes(action) && (
          <label>
            Priority
            <select name="priority" required defaultValue="">
              <option value="">Choose priority</option>
              {["low", "medium", "high", "critical"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </label>
        )}
        {["assign", "reassign"].includes(action) && (
          <label>
            Field team
            <select name="responder_id" required defaultValue="">
              <option value="">Choose team</option>
              {space?.responders
                .filter((a) => r.responder_id !== a.id)
                .map((a) => (
                  <option value={a.id} key={a.id}>
                    {a.name}
                  </option>
                ))}
            </select>
          </label>
        )}
        {["link", "keep"].includes(action) && (
          <>
            <label>
              Compare with
              <select
                name="linked_id"
                required
                value={linked || ""}
                onChange={(e) => pick(+e.target.value)}
              >
                <option value="">Choose report</option>
                {reports
                  .filter((a) => r.id !== a.id)
                  .map((a) => (
                    <option value={a.id} key={a.id}>
                      #{a.id} · {a.location} · {a.description.slice(0, 40)}
                    </option>
                  ))}
              </select>
            </label>
            {other && (
              <div className="inset">
                <b>
                  {other.hazard} · {other.location}
                </b>
                <p>{other.description}</p>
                <small>{stamp(other.created_at)}</small>
              </div>
            )}
          </>
        )}
        {action === "correct" && (
          <>
            <label>
              {t("Correct location", "सही स्थान", "योग्य ठिकाण")}
              <input name="location" required maxLength={120} />
            </label>
            <div className="two">
              <label>
                Latitude
                <input type="number" step="any" min="-90" max="90" name="lat" />
              </label>
              <label>
                Longitude
                <input
                  type="number"
                  step="any"
                  min="-180"
                  max="180"
                  name="lng"
                />
              </label>
            </div>
          </>
        )}
        {action && (
          <>
            <label>
              {t("Reason or update", "कारण या जानकारी", "कारण किंवा माहिती")}
              <textarea name="note" required maxLength={2400} />
            </label>
            {!operator && action !== "handoff" && (
              <Attach files={files} set={set} />
            )}
            {version !== r.version ? (
              <button
                type="button"
                className="btn"
                onClick={() => {
                  recheck(r.version);
                  choose("");
                }}
              >
                Report changed. Review version {r.version}
              </button>
            ) : (
              <button disabled={busy} className="btn primary">
                {t("Confirm update", "पुष्टि करें", "पुष्टी करा")}
              </button>
            )}
          </>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </form>
    </Modal>
  );
}
export function Queue() {
  const { t, scope, revision, refresh } = useApp();
  const [jobs, list] = useState<Pending[]>([]);
  useEffect(() => {
    const check = () =>
      pending(scope)
        .then(list)
        .catch(() => {});
    void check();
    window.addEventListener("resq-sync", check);
    return () => window.removeEventListener("resq-sync", check);
  }, [scope, revision]);
  return (
    <>
      {jobs.map((p) => (
        <div key={p.id} className="panel stack">
          <b>
            {p.report
              ? "#" +
                p.report +
                " · " +
                t("Attachment pending", "फ़ाइल बाकी", "फाइल बाकी")
              : t("Saved on device", "डिवाइस पर सहेजा", "उपकरणावर जतन केले")}
          </b>
          {String(p.body?.description || p.body?.note || "")}
          <small>
            {p.error || t("Waiting to sync", "भेजना बाकी है", "पाठवणे बाकी")} ·{" "}
            {stamp(new Date(p.created).toISOString())}
          </small>
          <div className="row">
            <button
              className="link"
              onClick={async () => {
                await retryPending(scope, p.id);
                refresh();
              }}
            >
              <RotateCw />
              {t("Retry", "पुनः प्रयास", "पुन्हा प्रयत्न")}
            </button>
            <button
              className="link"
              onClick={() => {
                if (
                  confirm(
                    t(
                      "Discard this local change?",
                      "स्थानीय बदलाव हटाएँ?",
                      "स्थानिक बदल काढायचा?",
                    ),
                  )
                )
                  void discard(scope, p.id);
              }}
            >
              <Trash2 />
              {t("Discard", "हटाएँ", "काढा")}
            </button>
          </div>
        </div>
      ))}
    </>
  );
}
export function Reports() {
  const { scope, t, sos, lang, online } = useApp(),
    citizen = scope.user === "citizen";
  const [state, filter] = useState(""),
    [hazard, choose] = useState(""),
    [q, search] = useState(""),
    [selected, select] = useState(0),
    [offset, setOffset] = useState(0),
    [hours, limit] = useState(0);
  const path =
    "/reports?limit=100&offset=" +
    offset +
    (state ? "&status=" + state : "") +
    (hazard ? "&hazard=" + hazard : "");
  const { data, error, retry } = useData<Report[]>(path, 6000);
  const [saved, remember] = useState<Report[]>();
  useEffect(() => {
    remember(undefined);
    if (data) void seal(scope, "snapshot:" + path, data).catch(() => {});
    else
      void unseal<Report[]>(scope, "snapshot:" + path)
        .then(remember)
        .catch(() => {});
  }, [data, path, scope]);
  const [confirmed, update] = useState<Report>();
  const rows = (data || saved || []).map((r) =>
    scope.hosted
      ? {
          ...r,
          description: t(
            "Synthetic drill · water in the training hall",
            "काल्पनिक अभ्यास · प्रशिक्षण कक्ष में पानी",
            "काल्पनिक सराव · प्रशिक्षण कक्षात पाणी",
          ),
          location: t("Exercise sector", "अभ्यास क्षेत्र", "सराव क्षेत्र"),
        }
      : confirmed?.id === r.id && confirmed.version > r.version
        ? confirmed
        : r,
  );
  const now = useClock();
  const included = rows.filter(
    (r) =>
      (r.location + " " + r.description + " " + r.id)
        .toLowerCase()
        .includes(q.toLowerCase()) &&
      (!hours || Date.parse(r.created_at) >= now - hours * 3600000),
  );
  const current = rows.find((r) => r.id === selected);
  return (
    <section className="stack">
      <div className="between">
        <h2>
          {citizen
            ? t("SOS history", "SOS इतिहास", "SOS इतिहास")
            : "Incident queue"}
        </h2>
        {citizen && (
          <button className="btn danger" onClick={sos}>
            <Radio />
            {scope.hosted
              ? t(
                  "Simulate a flood report",
                  "बाढ़ रिपोर्ट का अभ्यास",
                  "पूर अहवालाचा सराव",
                )
              : t("Send SOS", "SOS भेजें", "SOS पाठवा")}
          </button>
        )}
      </div>
      {!scope.hosted && <Queue />}
      <div className="row filters">
        <input
          type="search"
          value={q}
          onChange={(e) => search(e.target.value)}
          placeholder={t("Search reports", "रिपोर्ट खोजें", "अहवाल शोधा")}
          aria-label="Search reports"
        />
        <select
          value={state}
          aria-label="Status"
          onChange={(e) => {
            filter(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">
            {t("All statuses", "सभी स्थितियाँ", "सर्व स्थिती")}
          </option>
          {[
            "received",
            "acknowledged",
            "assigned",
            "accepted",
            "resolved",
            "cancelled",
          ].map((s) => (
            <option key={s} value={s}>
              {statusText(s, t)}
            </option>
          ))}
        </select>
        <select
          value={hazard}
          aria-label="Hazard"
          onChange={(e) => {
            choose(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">{t("All hazards", "सभी खतरे", "सर्व धोके")}</option>
          <HazardOptions />
        </select>
        {!citizen && (
          <label>
            History · {hours ? hours + " h" : "All"}
            <input
              type="range"
              min="0"
              max="168"
              value={hours}
              onChange={(e) => limit(+e.target.value)}
            />
          </label>
        )}
      </div>
      {(!online || error) && (
        <p className="warning">
          {t(
            "Offline or unavailable. Showing saved data.",
            "ऑफ़लाइन। सहेजा गया डेटा।",
            "ऑफलाइन. जतन केलेली माहिती.",
          )}
        </p>
      )}
      {!citizen && (
        <GeoMap
          points={included.flatMap((r) =>
            r.lat != null && r.lng != null
              ? [
                  {
                    id: "" + r.id,
                    lat: r.lat,
                    lng: r.lng,
                    title: "#" + r.id + " · " + r.hazard,
                    kind: r.hazard,
                  },
                ]
              : [],
          )}
          onPick={(id) => select(+id)}
        />
      )}
      <div className="panel list">
        {!data && !saved ? (
          <Retry error={error} retry={retry} />
        ) : !included.length ? (
          <div className="empty">
            {t(
              "No reports here yet.",
              "अभी कोई रिपोर्ट नहीं।",
              "अद्याप अहवाल नाहीत.",
            )}
          </div>
        ) : (
          included.map((r) => (
            <button
              key={r.id}
              className="event-row"
              onClick={() => select(r.id)}
            >
              <EventIcon kind={r.hazard} />
              <span className="event-content">
                <b>
                  #{r.id} · {r.description}
                </b>
                <small>
                  {r.location || scope.region} · {stamp(r.updated_at, lang)}{" "}
                  {r.priority}
                </small>
              </span>
              <span className="chip">
                {statusText(r.status, t)}
                {r.linked_id ? " · #" + r.linked_id : ""}
              </span>
              <ChevronRight size={18} />
            </button>
          ))
        )}
      </div>
      <div className="between">
        {offset > 0 && (
          <button className="link" onClick={() => setOffset(offset - 100)}>
            Previous
          </button>
        )}
        {rows.length === 100 && (
          <button className="link" onClick={() => setOffset(offset + 100)}>
            Next
          </button>
        )}
      </div>
      {current && scope.hosted ? (
        <Modal
          title={"SOS #" + current.id + " · " + statusText(current.status, t)}
          close={() => select(0)}
        >
          <p>{current.description}</p>
          <small>
            {scope.region} · {stamp(current.updated_at, lang)} IST
          </small>
          {current.status === "acknowledged" && (
            <p>
              {t(
                "Scripted exercise acknowledgment. No live operator or dispatch.",
                "यह अभ्यास की स्वचालित पुष्टि है। कोई कर्मचारी शामिल नहीं है और कोई मदद नहीं भेजी गई है।",
                "ही सरावाची स्वयंचलित पोच आहे. कोणताही कर्मचारी सहभागी नाही आणि मदत पाठवलेली नाही.",
              )}
            </p>
          )}
        </Modal>
      ) : (
        current && (
          <Review
            key={current.id}
            r={current}
            reports={rows}
            update={update}
            close={() => select(0)}
          />
        )
      )}
    </section>
  );
}
