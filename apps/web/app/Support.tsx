"use client";
import { useEffect, useState } from "react";
import {
  Bell,
  Download,
  Mic,
  Moon,
  Phone,
  Search,
  Trash2,
  Volume2,
} from "lucide-react";
import {
  type Space,
  api,
  describe,
  entries,
  External,
  Retry,
  useAction,
  useApp,
  useData,
} from "./core";
import { leave } from "./Account";
import { clearDevice } from "./offline";
import { EventIcon } from "./Overview";
import type { Contact, Guidance } from "./feed-types";
export function Guide() {
  const { lang, t, toast } = useApp();
  const [q, search] = useState(""),
    [term, type] = useState("");
  const { data, error, retry } = useData<Guidance>(
    "/guidance?language=" + lang + (q ? "&q=" + encodeURIComponent(q) : ""),
    0,
    !q,
  );
  const supported = data?.guides.filter(
    (g) => g.valid_until >= new Date().toISOString().slice(0, 10),
  );
  useEffect(() => () => window.speechSynthesis?.cancel(), []);
  function voice() {
    const speech = window as Window & {
      SpeechRecognition?: new () => Input;
      webkitSpeechRecognition?: new () => Input;
    };
    interface Input {
      lang: string;
      processLocally: boolean;
      start: () => void;
      onresult: (e: { results: { transcript: string }[][] }) => void;
      onerror: () => void;
    }
    const Engine = speech.SpeechRecognition || speech.webkitSpeechRecognition;
    const fail = () =>
      toast(
        t(
          "Local speech unavailable. Type your question.",
          "स्थानीय वाणी उपलब्ध नहीं। सवाल लिखें।",
          "स्थानिक आवाज उपलब्ध नाही. प्रश्न लिहा.",
        ),
      );
    if (!Engine) return fail();
    try {
      const r = new Engine();
      if (!("processLocally" in r)) return fail();
      r.lang = lang + "-IN";
      r.processLocally = true;
      r.onerror = fail;
      r.onresult = (e) => type(e.results[0][0].transcript);
      r.start();
    } catch {
      fail();
    }
  }
  return (
    <section className="stack">
      <form
        className="row filters"
        onSubmit={(e) => {
          e.preventDefault();
          search(term.trim());
        }}
      >
        <input
          type="search"
          value={term}
          maxLength={200}
          onChange={(e) => {
            type(e.target.value);
            if (!e.target.value) search("");
          }}
          aria-label="Guidance question"
          placeholder={t(
            "Ask about floods, drought, heat, lightning or another hazard",
            "बाढ़, भूकंप या अन्य आपदा के बारे में पूछें",
            "पूर, भूकंप किंवा इतर आपत्तीबद्दल विचारा",
          )}
        />
        <button
          className="btn"
          type="button"
          aria-label="Use on-device speech recognition"
          onClick={voice}
        >
          <Mic />
        </button>
        <button className="btn primary">
          <Search />
          {t("Search", "खोजें", "शोधा")}
        </button>
      </form>
      {q && (
        <button
          className="link"
          onClick={() => {
            type("");
            search("");
          }}
        >
          {t("All guides", "सभी गाइड", "सर्व मार्गदर्शक")}
        </button>
      )}
      {!data ? (
        <Retry error={error} retry={retry} />
      ) : !supported?.length ? (
        <div className="panel stack">
          <p>
            {data.fallback ||
              t(
                "No current verified guidance.",
                "वर्तमान जानकारी उपलब्ध नहीं।",
                "सद्य माहिती उपलब्ध नाही.",
              )}
          </p>
          <External url="https://sachet.ndma.gov.in/">NDMA SACHET</External>
        </div>
      ) : (
        <div className="two">
          {supported.map((g) => (
            <article className="panel stack" key={g.hazard}>
              <div className="row">
                <EventIcon kind={g.hazard} />
                <h2>{g.title}</h2>
              </div>
              <p>{g.text}</p>
              <div className="between">
                <External url={g.url}>{g.publisher}</External>
                <button
                  className="link"
                  onClick={() => {
                    if (!window.speechSynthesis)
                      return toast("Speech unavailable");
                    const speech = new SpeechSynthesisUtterance(g.text);
                    speech.lang = lang + "-IN";
                    speech.onerror = () => toast("Speech unavailable");
                    speechSynthesis.cancel();
                    speechSynthesis.speak(speech);
                  }}
                >
                  <Volume2 />
                  {t("Listen", "सुनें", "ऐका")}
                </button>
              </div>
              <small>
                {g.jurisdiction} · {g.reviewed_at} · v{g.version}
              </small>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
export function Contacts() {
  const { region, lang, t } = useApp(),
    { data, error, retry } = useData<Contact[]>(
      "/contacts?region=" + region + "&language=" + lang,
      0,
      true,
    );
  return (
    <section className="stack">
      {(
        data || [
          {
            name: t("Emergency services", "आपातकालीन सेवाएँ", "आपत्कालीन सेवा"),
            number: "112",
            url: "https://112.gov.in/",
            publisher: "ERSS India",
          },
        ]
      ).map((c) => (
        <div key={c.number} className="panel between">
          <div className="stack tight">
            <h2>{c.name}</h2>
            <External url={c.url}>{c.publisher}</External>
          </div>
          <a className="btn primary" href={"tel:" + c.number}>
            <Phone />
            {c.number}
          </a>
        </div>
      ))}
      {error && <Retry error={error} retry={retry} />}
    </section>
  );
}
export function NotificationToggle({ space }: { space?: Space }) {
  const { t, toast } = useApp();
  const { act, busy, problem } = useAction();
  async function notification() {
    if (space?.notifications)
      return act("/workspace", { notifications: false }, undefined, "PATCH");
    try {
      if (
        "Notification" in window &&
        (await Notification.requestPermission()) === "granted"
      )
        return act("/workspace", { notifications: true }, undefined, "PATCH");
    } catch {}
    toast(
      t(
        "Desktop notifications unavailable. In-app updates remain on.",
        "ब्राउज़र सूचनाएँ उपलब्ध नहीं। ऐप में सूचना मिलेगी।",
        "ब्राउझर सूचना उपलब्ध नाहीत. अॅपमधील सूचना सुरू आहेत.",
      ),
    );
  }
  return (
    <>
      {problem}
      <button className="btn" disabled={!space || busy} onClick={notification}>
        <Bell />
        {t("Browser notifications", "ब्राउज़र सूचनाएँ", "ब्राउझर सूचना")} ·{" "}
        {space?.notifications ? "On" : "Off"}
      </button>
    </>
  );
}

export function Preferences({
  dark,
  theme,
}: {
  dark: boolean;
  theme: () => void;
}) {
  const { scope, space, t, lang, toast } = useApp(),
    { act, busy, problem } = useAction();
  const [draft, setDraft] = useState<{
    source: typeof space;
    allow: boolean;
  }>();
  const consent =
    draft && (busy || draft.source === space) ? draft.allow : !!space?.consent;
  async function download() {
    try {
      const result = await api("/export", scope),
        a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob([JSON.stringify(result, null, 2)], {
          type: "application/json",
        }),
      );
      a.download = "resq-drill-export.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    } catch (e) {
      toast(describe(e));
    }
  }
  return (
    <div className="stack">
      {problem}
      <div className="two">
        <div className="panel stack">
          <h2>{t("Preferences", "प्राथमिकताएँ", "प्राधान्ये")}</h2>
          <button className="btn" aria-pressed={dark} onClick={theme}>
            <Moon />
            {t("Dark mode", "डार्क मोड", "गडद मोड")} · {dark ? "On" : "Off"}
          </button>
          <NotificationToggle space={space} />
          <p>
            {t(
              "While this site is open, get private previews for weather, disaster updates and exercise reports.",
              "साइट खुली रहने पर मौसम, आपदा और अभ्यास की सूचनाएँ मिलती हैं।",
              "साइट उघडी असताना हवामान, आपत्ती आणि सरावाच्या सूचना मिळवा.",
            )}
          </p>
        </div>
        <form
          className="panel stack"
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            void act("/feedback", { ...entries(form), consent }, () =>
              form.reset(),
            );
          }}
        >
          <h2>{t("Help & feedback", "सहायता और सुझाव", "मदत व अभिप्राय")}</h2>
          <select name="kind" aria-label="Feedback type">
            <option value="feedback">Feedback</option>
            <option value="abuse">Report abuse</option>
          </select>
          <textarea
            aria-label="Message"
            required
            maxLength={2400}
            name="message"
          />
          <label className="row">
            <input
              type="checkbox"
              checked={consent}
              disabled={busy || !space}
              onChange={async (e) => {
                const allow = e.target.checked;
                setDraft({ source: space, allow });
                const saved = await act(
                  "/workspace",
                  { consent: allow, language: lang },
                  undefined,
                  "PATCH",
                );
                if (!saved) setDraft(undefined);
              }}
            />
            Allow use of feedback for research
          </label>
          <button disabled={busy} className="btn primary">
            {t("Send", "भेजें", "पाठवा")}
          </button>
        </form>
      </div>
      <div className="panel stack">
        <h2>Privacy & terms · draft for review</h2>
        <p>
          This computer hosts a shared training exercise for Pune, Mumbai and
          Nagpur. Anyone with local access can switch workspaces. Use fictitious
          details and permitted files only. SOS reports stay in this
          installation. No emergency service monitors it. For real emergencies
          in India call <a href="tel:112">112</a>.
        </p>
        <p>
          The browser stores preferences, saved guides and public updates.
          Pending changes and report snapshots are encrypted in browser storage.
          City-level requests go to data providers. Map tiles reveal the viewed
          area to OpenStreetMap. GPS and microphone access require your
          permission.
        </p>
        <p>
          Export your local citizen records or remove them for {scope.region}.
          Deleting removes queued changes on this browser too. Audit records and
          separate backups can remain. Withdrawing research consent stops
          permission to use feedback.
        </p>
        <div className="row">
          <button className="btn" onClick={download}>
            <Download />
            Export records
          </button>
          <button
            className="btn"
            onClick={async () => {
              if (
                confirm(
                  "Clear queued changes, report snapshots and bookmarks from this browser for this citizen?",
                )
              ) {
                await clearDevice(scope);
                for (const k of ["star", "places"])
                  localStorage.removeItem("resq:" + k);
                toast("Cleared");
              }
            }}
          >
            Clear local data
          </button>
          <button
            className="btn"
            onClick={() => {
              if (
                confirm(
                  "Delete citizen drill records in " +
                    scope.region +
                    " and discard pending local changes?",
                )
              )
                void act(
                  "/workspace",
                  undefined,
                  () =>
                    scope.uid ? void leave(scope) : void clearDevice(scope),
                  "DELETE",
                );
            }}
          >
            <Trash2 />
            {scope.uid
              ? "Delete account and drill records"
              : "Delete drill records"}
          </button>
        </div>
      </div>
    </div>
  );
}
