"use client";
import { useState } from "react";
import { stamp, useAction, useApp, useData } from "./core";

type Pair = {
  id: number;
  connected: boolean;
  mine: string | null;
  other: string | null;
  expires: string;
  updated: string;
};
type Listing = {
  id: number;
  mine: boolean;
  kind: string;
  category: string;
  state: string;
  region: string;
  expires: string;
};

export function Neighbors() {
  const { scope, t, lang } = useApp(),
    resident = scope.user === "citizen";
  const [show, setShow] = useState(false);
  const [issued, issue] = useState(""),
    [code, enter] = useState("");
  const [kind, choose] = useState("need"),
    [category, pick] = useState("water");
  const { busy, act, problem } = useAction();
  const board = useData<{ pairs: Pair[]; listings: Listing[] }>(
    show ? "/neighbors" : null,
    10000,
  );
  const labels: Record<string, string> = {
    need: t("Need", "ज़रूरत", "गरज"),
    offer: t("Offer", "सहायता की पेशकश", "मदत देऊ"),
    water: t("Water", "पानी", "पाणी"),
    food: t("Food", "भोजन", "अन्न"),
    bedding: t("Bedding", "बिस्तर", "बिछाना"),
    transport: t("Transport", "परिवहन", "वाहतूक"),
    pending: t("Awaiting review", "समीक्षा बाकी", "तपासणी बाकी"),
    published: t("Published", "प्रकाशित", "प्रकाशित"),
    declined: t("Declined", "अस्वीकृत", "नाकारले"),
    withdrawn: t("Withdrawn", "वापस लिया", "मागे घेतले"),
    ok: t("I’m OK", "मैं ठीक हूँ", "मी ठीक आहे"),
    contact: t("Contact me", "संपर्क करें", "संपर्क करा"),
    none: t("No update", "कोई सूचना नहीं", "माहिती नाही"),
  };
  const until = (expiry: string) =>
    t("Until ", "तक ", "पर्यंत ") + stamp(expiry, lang) + " IST";
  const change = (id: number, action: string) =>
    act("/neighbors/list/" + id, { action });
  return (
    <details
      className="panel stack"
      onToggle={(e) => {
        setShow(e.currentTarget.open);
        if (!e.currentTarget.open) {
          issue("");
          enter("");
        }
      }}
    >
      <summary style={{ cursor: "pointer", fontWeight: 600 }}>
        {t("Community & check-ins", "समुदाय और कुशलक्षेम", "समुदाय आणि खुशाली")}
      </summary>
      <p>
        {t(
          "Practice only. No dispatch or supply booking.",
          "केवल अभ्यास। कोई सेवा या बुकिंग नहीं।",
          "फक्त सराव. सेवा किंवा नोंदणी नाही.",
        )}
      </p>
      {problem}
      {board.error && <p role="alert">{board.error}</p>}
      {resident && (
        <>
          <h3>{t("Preparedness checklist", "तैयारी सूची", "तयारीची यादी")}</h3>
          {[
            t(
              "Review official contacts",
              "आधिकारिक संपर्क देखें",
              "अधिकृत संपर्क तपासा",
            ),
            t(
              "Agree on a household meeting point",
              "परिवार के मिलने का स्थान तय करें",
              "कुटुंबासाठी भेटीचे ठिकाण ठरवा",
            ),
            t(
              "Check the date on your saved guidance",
              "सहेजे निर्देशों की तारीख जाँचें",
              "जतन केलेल्या सूचनांची तारीख तपासा",
            ),
          ].map((name, i) => (
            <label key={i} className="row">
              <input type="checkbox" />
              {name}
            </label>
          ))}
          <small>
            {t(
              "Checks reset when you leave this page.",
              "पेज छोड़ने पर सूची साफ़ होगी।",
              "पान सोडल्यावर यादी रीसेट होईल.",
            )}
          </small>
          <h3>{t("Household check-in", "परिवार का हाल", "कुटुंबाची खुशाली")}</h3>
          <p>
            {t(
              "Share a one-time code privately with one trusted person. It expires in an hour. Joining shares your check-ins with each other for 24 hours. Either person can end sharing.",
              "एक विश्वसनीय व्यक्ति को निजी रूप से एक घंटे का कोड दें। जुड़ने पर 24 घंटे तक एक दूसरे का हाल देख सकेंगे। दोनों साझाकरण बंद कर सकते हैं।",
              "एका विश्वासू व्यक्तीलाच एका तासाचा कोड खासगीत द्या. जोडल्यावर २४ तास एकमेकांची खुशाली पाहता येईल. दोघांपैकी कोणीही संपर्क बंद करू शकते.",
            )}
          </p>
          <button
            className="btn"
            disabled={busy}
            onClick={() => {
              const code = crypto.randomUUID().replaceAll("-", "");
              void act("/neighbors/pair/invite", { code, consent: true }, () =>
                issue(code),
              );
            }}
          >
            {t("Create private code", "निजी कोड बनाएं", "खासगी कोड तयार करा")}
          </button>
          {issued && (
            <div className="stack">
              <output style={{ overflowWrap: "anywhere" }}>{issued}</output>
              <button className="btn light" onClick={() => issue("")}>
                {t("Hide code", "कोड छिपाएँ", "कोड लपवा")}
              </button>
            </div>
          )}
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              void act("/neighbors/pair/join", { code, consent: true }, () =>
                enter(""),
              );
            }}
          >
            <label>
              {t("Invitation code", "निमंत्रण कोड", "निमंत्रण कोड")}
              <input
                type="password"
                autoComplete="off"
                required
                pattern="[a-f0-9]{32}"
                maxLength={32}
                value={code}
                onChange={(e) => enter(e.target.value.trim())}
              />
            </label>
            <button className="btn" disabled={busy || code.length !== 32}>
              {t(
                "Join and share check-ins",
                "जुड़ें और हाल साझा करें",
                "जोडा आणि खुशाली कळवा",
              )}
            </button>
          </form>
          {!board.error &&
            board.data?.pairs.map((p) => {
              const signal = (status: string) =>
                act("/neighbors/status/" + p.id, { status }, () => issue(""));
              return (
                <article key={p.id} className="stack">
                  <strong>
                    #{p.id} · {until(p.expires)}
                  </strong>
                  {p.connected ? (
                    <>
                      <p>
                        {t("You", "आप", "तुम्ही")} · {labels[p.mine || "none"]}
                        <br />
                        {t("Household member", "परिजन", "कुटुंबातील सदस्य")} ·{" "}
                        {labels[p.other || "none"]}
                      </p>
                      <small>{stamp(p.updated, lang)} IST</small>
                      <div className="row">
                        {["ok", "contact"].map((s) => (
                          <button
                            key={s}
                            className="btn"
                            disabled={busy}
                            aria-pressed={p.mine === s}
                            onClick={() => signal(s)}
                          >
                            {labels[s]}
                          </button>
                        ))}
                      </div>
                    </>
                  ) : (
                    <p>
                      {t("Invitation pending", "निमंत्रण लंबित", "निमंत्रण प्रलंबित")}
                    </p>
                  )}
                  <button
                    className="btn light"
                    disabled={busy}
                    onClick={() => signal("close")}
                  >
                    {t("End sharing", "साझाकरण बंद करें", "संपर्क बंद करा")}
                  </button>
                </article>
              );
            })}
        </>
      )}
      <h3>
        {t("District board", "जिला सूचना पट्ट", "जिल्हा सूचना फलक")} ·{" "}
        {scope.region}
      </h3>
      {resident && (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            void act("/neighbors/list", { kind, category });
          }}
        >
          <p>
            {t(
              "Residents see approved listings without names for up to 24 hours.",
              "समीक्षा के बाद केवल श्रेणी और प्रकार 24 घंटे तक दिखेंगे।",
              "तपासणीनंतर फक्त श्रेणी आणि प्रकार २४ तास दिसतील.",
            )}
          </p>
          <label>
            {t("Listing type", "प्रकार", "प्रकार")}
            <select value={kind} onChange={(e) => choose(e.target.value)}>
              {["need", "offer"].map((k) => (
                <option key={k} value={k}>
                  {labels[k]}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("Resource", "संसाधन", "साधन")}
            <select value={category} onChange={(e) => pick(e.target.value)}>
              {["water", "food", "transport", "bedding"].map((k) => (
                <option key={k} value={k}>
                  {labels[k]}
                </option>
              ))}
            </select>
          </label>
          <button className="btn" disabled={busy}>
            {t("Submit for review", "समीक्षा को भेजें", "तपासणीसाठी पाठवा")}
          </button>
        </form>
      )}
      {!board.error &&
        board.data?.listings.map((n) => (
          <article key={n.id} className="stack">
            <strong>
              #{n.id} · {labels[n.kind]} · {labels[n.category]}
            </strong>
            <small>
              {labels[n.state]} · {until(n.expires)}
            </small>
            {n.mine && ["published", "pending"].includes(n.state) && (
              <button
                className="btn light"
                disabled={busy}
                onClick={() => change(n.id, "withdraw")}
              >
                {t("Withdraw listing", "हटाएँ", "मागे घ्या")}
              </button>
            )}
            {!resident && (
              <div className="row">
                {n.state === "pending" && (
                  <button
                    className="btn"
                    disabled={busy}
                    onClick={() => change(n.id, "publish")}
                  >
                    {t("Publish listing", "प्रकाशित करें", "प्रकाशित करा")}
                  </button>
                )}
                <button
                  className="btn light"
                  disabled={busy}
                  onClick={() => change(n.id, "decline")}
                >
                  {t(
                    "Decline or remove",
                    "अस्वीकार या हटाएँ",
                    "नाकारा किंवा काढा",
                  )}
                </button>
              </div>
            )}
          </article>
        ))}
      {board.data && !board.data.listings.length && (
        <p>{t("No listings", "कोई सूचना नहीं", "सूचना नाहीत")}</p>
      )}
    </details>
  );
}
