"use client";
import { districts } from "./feed-types";
import { irrigationGuide } from "./irrigation";
import { Neighbors } from "./Neighbors";
import { RainChat } from "./RainChat";
import { useState } from "react";
import {
  api,
  describe,
  stamp,
  useAction,
  useApp,
  useData,
  type Region,
} from "./core";
type Conversation = {
  id: number;
  category: string;
  status: string;
  region: string;
  team_listed: boolean;
  escalated: boolean;
  posts: {
    id: number;
    uid: number;
    mine: boolean;
    body: string;
    language: string;
    read: boolean;
    created_at: string;
  }[];
};
export function District() {
  const { scope } = useApp();
  return scope.hosted ? <DemoDistrict /> : <DistrictInbox />;
}

function DemoDistrict() {
  const { t, lang, region, go } = useApp();
  const { busy, problem, act } = useAction();
  const sample = useData<{ text: string }>("/demo/message?language=" + lang);
  const history = useData<Conversation[]>("/threads");
  const sent = history.data?.find(
    (thread) => thread.posts[0]?.language === lang,
  );
  const [topic, choose] = useState<"rain" | "scheme" | "flood">("rain");
  const [at, check] = useState(0);
  const scheme = irrigationGuide("PMKSY", at);
  return (
    <div className="hub-grid">
      <section className="panel stack">
        <h2>{t("Ask for help", "सहायता लें", "मदत घ्या")}</h2>
        <p>
          {t(
            "Choose a question. Calculations stay on this device.",
            "प्रश्न चुनें। गणना इसी डिवाइस पर होती है।",
            "प्रश्न निवडा. गणना याच उपकरणावर होते.",
          )}
        </p>
        <div className="row">
          <button
            className="btn"
            aria-pressed={topic === "rain"}
            onClick={() => choose("rain")}
          >
            {t(
              "How much rain can I store?",
              "कितना वर्षा जल जमा करूँ?",
              "किती पाणी साठवता येईल?",
            )}
          </button>
          <button
            className="btn"
            aria-pressed={topic === "scheme"}
            onClick={() => {
              check(Date.now());
              choose("scheme");
            }}
          >
            {t("Micro-irrigation", "सूक्ष्म सिंचाई", "सूक्ष्म सिंचन")}
          </button>
          <button
            className="btn"
            aria-pressed={topic === "flood"}
            onClick={() => choose("flood")}
          >
            {t("Flood safety", "बाढ़ सुरक्षा", "पूर सुरक्षा")}
          </button>
        </div>
        {topic === "rain" ? (
          <RainChat lang={lang} text="" />
        ) : topic === "scheme" ? (
          <>
            <p>
              {t(
                "Check eligibility on the official portal. No benefit is guaranteed.",
                "पात्रता आधिकारिक पोर्टल पर जाँचें। लाभ की गारंटी नहीं है।",
                "पात्रता अधिकृत संकेतस्थळावर तपासा. लाभाची हमी नाही.",
              )}
            </p>
            <a
              href={
                scheme?.source ?? "https://mahadbt.maharashtra.gov.in/Farmer/"
              }
            >
              {scheme ? scheme.name + " · " + scheme.reviewed : "MahaDBT"} ↗
            </a>
          </>
        ) : (
          <button className="btn" onClick={() => go("guide")}>
            {t("Open safety guide", "सुरक्षा गाइड देखें", "सुरक्षा मार्गदर्शक पहा")}
          </button>
        )}
      </section>
      <section className="panel stack">
        <h2>
          {t("District drill", "जिला अभ्यास", "जिल्हा सराव")} · {region}
        </h2>
        <p>
          {t(
            "This sample stays in your demo. The reply is scripted. No person will receive it.",
            "यह नमूना केवल इस अभ्यास में रहेगा। उत्तर स्वचालित है। किसी व्यक्ति को संदेश नहीं जाएगा।",
            "हा नमुना फक्त या सरावात राहील. उत्तर स्वयंचलित आहे. कोणालाही संदेश जाणार नाही.",
          )}
        </p>
        {sample.error || history.error || problem}
        {sent
          ? sent.posts.map((p) => (
              <div key={p.id} className="bubble" lang={p.language}>
                <small>
                  {p.mine
                    ? t("Sample resident", "काल्पनिक निवासी", "काल्पनिक रहिवासी")
                    : t(
                        "Simulated operator",
                        "काल्पनिक अधिकारी",
                        "काल्पनिक अधिकारी",
                      )}{" "}
                  · {stamp(p.created_at, lang)}
                </small>
                <p>{p.body}</p>
              </div>
            ))
          : sample.data &&
            history.data && (
              <>
                <p className="bubble">{sample.data.text}</p>
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() =>
                    act("/demo/message", { language: lang, confirmed: true })
                  }
                >
                  {t("Send sample message", "नमूना संदेश भेजें", "नमुना संदेश पाठवा")}
                </button>
              </>
            )}
      </section>
    </div>
  );
}

function DistrictInbox() {
  const { scope, region, lang, t, go, refresh } = useApp(),
    { act, busy, error } = useAction();
  const [kind, select] = useState("other"),
    [text, edit] = useState(""),
    [area, choose] = useState<string>(region),
    [review, confirm] = useState(false),
    [receipt, track] = useState(0),
    [err, fail] = useState("");
  const signed = (scope.uid || scope.test) && !scope.hosted,
    citizen = scope.user === "citizen";
  const conversations = useData<Conversation[]>(
    signed ? "/threads" : null,
    7000,
  );
  const [nonce, reset] = useState("");
  const water = /बारिश|पावसा|harvest|rainwater|साठव|सिंचाई/i.test(text),
    danger = /entering|danger|बचाओ|पूर|बाढ़|मदत|help/i.test(text);
  const [checkedAt, check] = useState(0);
  const scheme = irrigationGuide(text, checkedAt);
  const help = t(
    "Official emergency contacts",
    "आधिकारिक आपात संपर्क",
    "अधिकृत आपत्कालीन संपर्क",
  );
  return (
    <div className="hub-grid">
      <div className="stack">
        <section className="panel stack">
          <h2>{t("Ask for help", "सहायता लें", "मदत घ्या")}</h2>
          <p>
            {t(
              "Drill only. In danger, contact official services directly.",
              "केवल अभ्यास। खतरे में सीधे आधिकारिक सेवाओं से संपर्क करें।",
              "फक्त सराव. धोका असल्यास थेट अधिकृत सेवांशी संपर्क करा.",
            )}
          </p>
          <button
            className={danger ? "btn danger" : "btn light"}
            onClick={() => go("contacts")}
          >
            {help}
          </button>
          {citizen && (
            <>
              <div className="row">
                <button
                  className="btn"
                  aria-pressed={kind !== "message"}
                  onClick={() => {
                    select("other");
                    confirm(false);
                  }}
                >
                  {t("Report a problem", "समस्या बताएं", "समस्या नोंदवा")}
                </button>
                <button
                  className="btn"
                  aria-pressed={kind === "message"}
                  onClick={() => {
                    select("message");
                    confirm(false);
                  }}
                >
                  {t(
                    "Message local admin",
                    "स्थानीय अधिकारी को लिखें",
                    "स्थानिक अधिकाऱ्यांना लिहा",
                  )}
                </button>
              </div>
              {kind !== "message" && (
                <label>
                  {t("Category", "श्रेणी", "प्रकार")}
                  <select
                    value={kind}
                    onChange={(e) => {
                      select(e.target.value);
                      confirm(false);
                    }}
                  >
                    {[
                      "flood",
                      "road",
                      "shelter",
                      "water",
                      "irrigation",
                      "facility",
                      "other",
                    ].map((v, i) => (
                      <option key={v} value={v}>
                        {
                          [
                            t("Floodwater", "बाढ़", "पूर"),
                            t("Blocked road", "बंद सड़क", "बंद रस्ता"),
                            t("Shelter", "आश्रय", "निवारा"),
                            t("Water shortage", "पानी की कमी", "पाणी टंचाई"),
                            t("Irrigation", "सिंचाई", "सिंचन"),
                            t("Damaged facility", "क्षतिग्रस्त सुविधा", "नुकसान"),
                            t("Other", "अन्य", "इतर"),
                          ][i]
                        }
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                {t("District", "जिला", "जिल्हा")}
                <select
                  value={area}
                  onChange={(e) => {
                    choose(e.target.value);
                    confirm(false);
                  }}
                >
                  {districts.map((city) => (
                    <option key={city}>{city}</option>
                  ))}
                  <option value="unmapped">
                    {t("Unmapped", "अज्ञात", "अज्ञात")}
                  </option>
                </select>
              </label>
              <label>
                {t("Private draft", "निजी मसौदा", "खाजगी मसुदा")}
                <textarea
                  value={text}
                  rows={4}
                  maxLength={2400}
                  onChange={(e) => {
                    edit(e.target.value);
                    check(Date.now());
                    confirm(false);
                    reset("");
                  }}
                />
              </label>
              {!danger &&
                /scheme|subsidy|pmksy|अनुदान|योजना|सूक्ष्म सिंचाई|सूक्ष्म सिंचन/i.test(
                  text,
                ) && (
                  <div className="stack">
                    <p>
                      {t(
                        "Eligibility and availability are unverified. Check the official portal. Keep identity documents private.",
                        "पात्रता और उपलब्धता की पुष्टि नहीं हुई है। आधिकारिक पोर्टल देखें। निजी दस्तावेज़ साझा न करें।",
                        "पात्रता व उपलब्धता तपासलेली नाही. अधिकृत संकेतस्थळ पहा. खाजगी कागदपत्रे पाठवू नका.",
                      )}
                    </p>
                    <a
                      href={
                        scheme?.source ??
                        "https://mahadbt.maharashtra.gov.in/Farmer/"
                      }
                    >
                      {scheme
                        ? scheme.name + " · " + scheme.reviewed
                        : "MahaDBT"}{" "}
                      ↗
                    </a>
                  </div>
                )}
              {water && !danger && (
                <>
                  <RainChat lang={lang} text={text} />
                  <button className="btn" onClick={() => go("water")}>
                    ↗ {t("Water planner", "जल योजना", "जल नियोजन")}
                  </button>
                </>
              )}
              {danger && (
                <button className="btn danger" onClick={() => go("contacts")}>
                  {help}
                </button>
              )}
              <div className="row">
                <button
                  className="btn light"
                  onClick={() => {
                    edit("");
                    confirm(false);
                    reset("");
                  }}
                >
                  {t("Clear", "मिटाएं", "पुसा")}
                </button>
                <button className="btn light" onClick={() => go("guide")}>
                  {t("Safety assistant", "सुरक्षा सहायक", "सुरक्षा सहाय्यक")}
                </button>
                <button className="btn light" onClick={() => go("weather")}>
                  {t("Forecast", "पूर्वानुमान", "अंदाज")}
                </button>
              </div>
              {!signed ? (
                <button className="btn" onClick={() => go("account")}>
                  {scope.hosted
                    ? t(
                        "Public demo · No private messages",
                        "सार्वजनिक अभ्यास · निजी संदेश बंद हैं",
                        "सार्वजनिक सराव · खाजगी संदेश बंद आहेत",
                      )
                    : t("Sign in to share", "लॉग इन करें", "प्रवेश करा")}
                </button>
              ) : review ? (
                <>
                  <p>
                    {area === "unmapped"
                      ? "No local operator confirmed · Restricted district review"
                      : area +
                        " · District operator inbox · Staffing unconfirmed"}
                  </p>
                  <button
                    className="btn primary"
                    disabled={busy}
                    onClick={async () => {
                      try {
                        const result = await api<{ id: number }>(
                          "/threads",
                          scope,
                          {
                            text,
                            language: lang,
                            category: kind,
                            region: area,
                            confirmed: true,
                          },
                          "POST",
                          nonce,
                        );
                        track(result.id);
                        confirm(false);
                        reset("");
                        edit("");
                        refresh();
                        fail("");
                      } catch (e) {
                        fail(describe(e));
                      }
                    }}
                  >
                    {t("Confirm and send", "पुष्टि कर भेजें", "पुष्टी करून पाठवा")}
                  </button>
                </>
              ) : (
                <button
                  className="btn primary"
                  disabled={!text.trim()}
                  onClick={() => {
                    confirm(true);
                    reset(crypto.randomUUID());
                  }}
                >
                  {t(
                    "Review before sharing",
                    "भेजने से पहले देखें",
                    "पाठवण्यापूर्वी तपासा",
                  )}
                </button>
              )}
              {receipt > 0 && (
                <strong role="status">
                  {t(
                    "Received by server",
                    "सर्वर ने प्राप्त किया",
                    "सर्व्हरवर प्राप्त",
                  )}{" "}
                  #{receipt}
                </strong>
              )}
              {err}
            </>
          )}
        </section>
      </div>
      <section className="stack">
        {signed && ["citizen", "operator", "admin"].includes(scope.user) && (
          <Neighbors key={[scope.region, scope.uid, scope.user].join("/")} />
        )}
        <h2>{t("Private messages", "निजी संदेश", "खाजगी संदेश")}</h2>
        {error ||
          conversations.error ||
          (!conversations.data?.length && (
            <p>{t("No messages to show.", "कोई संदेश नहीं।", "संदेश नाहीत.")}</p>
          ))}
        {conversations.data?.map((c) => (
          <article key={c.id} className="panel stack">
            <h3>
              #{c.id} · {c.category} · {c.region}
            </h3>
            <small>
              {c.status} {c.escalated && "· supervisor review"}{" "}
              {!c.team_listed && "· No local operator confirmed"}
            </small>
            {c.posts.map((p) => (
              <div key={p.id} className="bubble">
                <small>
                  {p.mine ? t("You", "आप", "तुम्ही") : "Member #" + p.uid} ·{" "}
                  {stamp(p.created_at)} {p.read && "✓"}
                </small>
                <p lang={p.language}>{p.body}</p>
              </div>
            ))}
            {c.posts.some((p) => !p.mine && !p.read) && (
              <button
                className="btn"
                onClick={() => void act("/threads/" + c.id + "/read", {})}
              >
                Mark read
              </button>
            )}
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                const form = e.currentTarget;
                void act(
                  "/threads/" + c.id + "/posts",
                  {
                    text: new FormData(form).get("text"),
                    language: lang,
                    confirmed: true,
                  },
                  () => form.reset(),
                );
              }}
            >
              <label>
                {t("Reply", "जवाब", "उत्तर")}
                <input required name="text" maxLength={2400} />
              </label>
              <button disabled={busy} className="btn">
                {t("Send private reply", "निजी जवाब भेजें", "खाजगी उत्तर पाठवा")}
              </button>
            </form>
          </article>
        ))}
      </section>
    </div>
  );
}
type Place = { tag: string; region: Region; expires: string | null };
type EventRow = {
  id: number;
  kind: string;
  reasons: string[];
  message: string;
  current: boolean;
  expires: string;
  acknowledged: string | null;
  lead_minutes: number | null;
};
import { useClock } from "./core";
import { Routine } from "./Routine";
export function Regional() {
  const clock = useClock();
  const { t, region } = useApp(),
    { act, error } = useAction(),
    [gps, status] = useState("");
  const places = useData<Place[]>("/areas", 30000),
    inbox = useData<EventRow[]>("/regional", 10000);
  const [district, choose] = useState(region);
  return (
    <section className="panel stack">
      <Routine />
      <h2>{t("Follow areas", "क्षेत्र चुनें", "भाग निवडा")}</h2>
      <small>
        {t(
          "Regional drills only. External emergency delivery unavailable.",
          "केवल अभ्यास। बाहरी आपात डिलीवरी उपलब्ध नहीं।",
          "फक्त सराव. बाह्य आपत्कालीन संदेश उपलब्ध नाहीत.",
        )}
      </small>
      <form
        className="hub-fields"
        onSubmit={(e) => {
          e.preventDefault();
          void act("/areas", {
            tag: new FormData(e.currentTarget).get("tag"),
            region: district,
            consent: true,
          });
        }}
      >
        <label>
          {t("Place", "स्थान", "ठिकाण")}
          <select name="tag">
            {["home", "farm", "family", "work"].map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label>
          {t("District", "जिला", "जिल्हा")}
          <select
            value={district}
            onChange={(e) => choose(e.target.value as Region)}
          >
            {districts.map((city) => (
              <option key={city}>{city}</option>
            ))}
          </select>
        </label>
        <button className="btn primary">{t("Follow", "जोड़ें", "जोडा")}</button>
      </form>
      <small>
        Confirm the district above. A foreground GPS fix is optional, expires
        after 15 minutes and does not track travel.
      </small>
      <button
        className="btn"
        onClick={() => {
          if (!navigator.geolocation) return status("GPS unavailable");
          navigator.geolocation.getCurrentPosition(
            (p) => {
              status("");
              void act("/areas", {
                tag: "current",
                region: district,
                lat: p.coords.latitude,
                lng: p.coords.longitude,
                accuracy: p.coords.accuracy,
                captured: new Date(p.timestamp).toISOString(),
                consent: true,
              });
            },
            () => status("Location unavailable. Follow a district manually."),
            { timeout: 10000 },
          );
        }}
      >
        Where I am now · 15 min
      </button>
      {gps || error || places.error}
      {places.data?.map((p) => (
        <div className="between" key={p.tag}>
          <span>
            {p.tag} · {p.region} {p.expires && stamp(p.expires)}
          </span>
          <button
            className="btn"
            onClick={() =>
              void act("/areas/" + p.tag, undefined, undefined, "DELETE")
            }
          >
            Stop
          </button>
        </div>
      ))}
      {inbox.data?.map((n) => (
        <article key={n.id} className="bubble">
          <strong>Drill · अभ्यास · सराव · {n.kind}</strong>
          <p>{n.message}</p>
          <small>
            Why · {n.reasons.join(", ")} ·{" "}
            {n.lead_minutes === null
              ? "Onset unknown"
              : n.lead_minutes + " min lead"}{" "}
            ·{" "}
            {n.current && Date.parse(n.expires) > clock
              ? "Current revision"
              : "Historical"}
          </small>
          {!n.acknowledged && (
            <button
              className="btn"
              onClick={() =>
                void act("/regional/" + n.id + "/acknowledged", {})
              }
            >
              Acknowledge
            </button>
          )}
        </article>
      ))}
    </section>
  );
}
