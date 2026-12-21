"use client";
import { useEffect, useState } from "react";
import { irrigationGuide } from "./irrigation";
import { api, describe, useAction, useApp, useData } from "./core";
import { Droplets, Printer } from "lucide-react";
import { defaults, project, type Measures } from "./harvest";
type Estimate = NonNullable<ReturnType<typeof project>>;
type Plan = {
  id: number;
  name: string;
  notes: string;
  use: string;
  catchment: string;
  measurements: Measures;
  reminder?: string;
};
export function Water() {
  const { t, scope, lang, live, go } = useApp(),
    { act, error } = useAction();
  const [values, set] = useState<Measures>({ ...defaults, shape: "measured" }),
    [estimate, result] = useState<Estimate>(),
    [snapshot, remember] = useState<
      Measures & { forecast: number[]; language: string }
    >(),
    [issue, fail] = useState(""),
    [draft, change] = useState({
      name: "",
      use: "household",
      catchment: "Roof",
      notes: "",
      reminder: "",
    });
  const [checkedAt, check] = useState(0);
  useEffect(() => {
    const checkTime = () => check(Date.now());
    checkTime();
    const timer = setInterval(checkTime, 60000);
    return () => clearInterval(timer);
  }, []);
  const scheme = irrigationGuide("PMKSY", checkedAt);
  const signed = (scope.uid || scope.test) && scope.user === "citizen";
  const plans = useData<Plan[]>(signed ? "/water/plans" : null);
  const weather =
    live?.weather?.source.status === "fresh" ? live.weather : null;
  const request = {
    ...values,
    language: lang,
    forecast: weather?.daily.map((d) => d.rain_mm) || [],
  };
  const fmt = (n: number) =>
    n.toLocaleString(lang + "-IN", { maximumFractionDigits: 2 });
  const inputs = {
    area: t("Catchment · m²", "संग्रह क्षेत्र · m²", "संकलन क्षेत्र · m²"),
    rain: t("Rainfall · mm", "वर्षा · mm", "पाऊस · mm"),
    efficiency: t("Efficiency · 0–1", "दक्षता · 0–1", "कार्यक्षमता · 0–1"),
    loss: t("Extra loss · L", "अतिरिक्त हानि · L", "अतिरिक्त घट · L"),
    capacity: t("Capacity · L", "क्षमता · L", "क्षमता · L"),
    fill: t("Current fill · L", "वर्तमान जल · L", "सध्याचा साठा · L"),
    reserve: t("Reserve · L", "आरक्षित · L", "राखीव · L"),
    demand: t("Daily demand · L", "दैनिक मांग · L", "रोजची गरज · L"),
    daily_loss: t("Daily loss · L", "दैनिक हानि · L", "दैनिक घट · L"),
    length: "Length · m",
    width: values.shape === "cylinder" ? "Radius · m" : "Width · m",
    depth: "Water depth · m",
  };
  const labels = {
    gross: t("Gross", "कुल", "एकूण"),
    collectable: t("Collectable", "संग्रह योग्य", "संकलनयोग्य"),
    spare: t("Free space", "खाली जगह", "रिकामी जागा"),
    stored: t("Added", "संग्रहित", "साठवले"),
    overflow: t("Overflow", "बहाव", "ओसंडले"),
    total: t("Final fill", "अंतिम जल", "अंतिम साठा"),
  };
  return (
    <div className="hub-grid">
      <div className="stack">
        <form
          className="panel stack"
          onSubmit={async (e) => {
            e.preventDefault();
            fail("");
            try {
              result(await api<Estimate>("/water/calculate", scope, request));
              remember(request);
              if (window.matchMedia("(max-width: 850px)").matches)
                requestAnimationFrame(() =>
                  document
                    .querySelector(".hub-grid [aria-live]")
                    ?.scrollIntoView({ block: "start" }),
                );
            } catch (e) {
              if (e instanceof TypeError || !navigator.onLine) {
                const local = project(values);
                remember({ ...request, forecast: [] });
                result(local ?? undefined);
                fail(
                  local
                    ? t(
                        "Offline estimate using your measurements. Reconnect to save.",
                        "ऑफ़लाइन गणना। सहेजने के लिए जुड़ें।",
                        "ऑफलाइन गणना. जतन करण्यासाठी जोडणी करा.",
                      )
                    : t(
                        "Check the area, fill and capacity.",
                        "क्षेत्र, भराव और क्षमता जाँचें।",
                        "क्षेत्र, साठा आणि क्षमता तपासा.",
                      ),
                );
              } else fail(describe(e));
            }
          }}
        >
          <div className="row">
            <Droplets />
            <h2>
              {t("Rainwater planner", "वर्षा जल योजना", "पावसाचे पाणी नियोजन")}
            </h2>
          </div>
          <p>
            {t(
              "1 mm of rain on 1 m² gives 1 litre. Start with the example or enter your measurements.",
              "1 m² पर 1 mm बारिश से 1 लीटर मिलता है। अपना माप भरें।",
              "1 m² वर 1 mm पाऊस म्हणजे 1 लिटर. तुमचे माप भरा.",
            )}
          </p>
          <label>
            {t("Storage", "भंडारण", "साठवण")}
            <select
              value={values.shape}
              onChange={(e) => {
                set({ ...values, shape: e.target.value });
                result(undefined);
              }}
            >
              <option value="measured">
                {t(
                  "Measured tank or pond",
                  "मापा टैंक या तालाब",
                  "मोजलेली टाकी किंवा तळे",
                )}{" "}
                · L
              </option>
              <option value="rectangle">
                {t("Rectangular tank", "आयताकार टैंक", "आयताकृती टाकी")}
              </option>
              <option value="cylinder">
                {t("Vertical cylinder", "खड़ा बेलन", "उभा दंडगोल")}
              </option>
            </select>
          </label>
          <div className="hub-fields">
            {(Object.keys(inputs) as (keyof typeof defaults)[])
              .filter((k) =>
                k === "capacity"
                  ? values.shape === "measured"
                  : ["length", "width", "depth"].includes(k)
                    ? values.shape !== "measured" &&
                      (k !== "length" || values.shape !== "cylinder")
                    : true,
              )
              .map((k) => (
                <label key={k}>
                  {inputs[k]}
                  <input
                    name={k}
                    required
                    type="number"
                    step="any"
                    min="0"
                    max={k === "efficiency" ? 1 : 1e10}
                    value={Number.isNaN(values[k]) ? "" : values[k]}
                    onChange={(e) => {
                      set({ ...values, [k]: e.target.valueAsNumber });
                      result(undefined);
                    }}
                  />
                </label>
              ))}
          </div>
          <small>
            {t(
              "Efficiency includes runoff losses. Count any first flush only once, under extra loss per rain day.",
              "दक्षता में बहाव की हानि शामिल है। पहली धुलाई केवल एक बार घटाएँ।",
              "कार्यक्षमतेत वाहून गेलेले पाणी धरले आहे. पहिल्या धुवाईचे पाणी एकदाच वजा करा.",
            )}
          </small>
          <button className="btn primary">
            {t("Calculate harvest", "गणना करें", "गणना करा")}
          </button>
          {issue && <p role="alert">{issue}</p>}
        </form>
        <section className="panel stack">
          <h2>{t("Rain outlook", "वर्षा पूर्वानुमान", "पावसाचा अंदाज")}</h2>
          {weather ? (
            <>
              <small>
                {weather.source.name} ·{" "}
                {weather.source.observed_at || weather.time} · Forecast{" "}
                {weather.window === "UTC" && "05:30 – 05:30 IST"}
              </small>
              {weather.daily.map((d) => (
                <button
                  className="between"
                  key={d.date}
                  onClick={() => {
                    set({ ...values, rain: d.rain_mm });
                    result(undefined);
                  }}
                >
                  <span>{d.date}</span>
                  {d.rain_chance != null && <span>{d.rain_chance}%</span>}
                  <b>{d.rain_mm} mm</b>
                </button>
              ))}
            </>
          ) : (
            <p>
              {t(
                "Fresh forecast unavailable. Use a manual estimate.",
                "ताज़ा पूर्वानुमान नहीं है। माप भरें।",
                "ताजा अंदाज उपलब्ध नाही. माप भरा.",
              )}
            </p>
          )}
        </section>
      </div>
      <div className="stack">
        <section className="panel stack" aria-live="polite">
          <div className="between">
            <h2>{t("Storage estimate", "भंडारण अनुमान", "साठ्याचा अंदाज")}</h2>
            {estimate && (
              <button className="btn" onClick={() => print()}>
                <Printer /> {t("Print", "प्रिंट", "छापा")}
              </button>
            )}
          </div>
          {estimate ? (
            <>
              <meter
                min={0}
                max={estimate.capacity}
                value={estimate.total}
                aria-label={labels.total}
                style={{ width: "100%", height: 30 }}
              />
              {(Object.keys(labels) as (keyof typeof labels)[]).map((k) => (
                <div key={k} className="between">
                  <span>{labels[k]}</span>
                  <b>{fmt(estimate[k])} L</b>
                </div>
              ))}
              <strong>
                {t("Days of cover", "उपलब्ध दिन", "पुरेल इतके दिवस")} ·{" "}
                {estimate.days === null ? "—" : fmt(estimate.days)}
              </strong>
              <h3>
                {t("Rain scenarios", "वर्षा परिदृश्य", "पावसाची परिस्थिती")} · 50 /
                100 / 150%
              </h3>
              {estimate.scenarios.map((s, i) => (
                <div className="between" key={i}>
                  <span>{fmt(s.rain)} mm</span>
                  <span>
                    {labels.stored} {fmt(s.stored)} L
                  </span>
                  <span>
                    {labels.overflow} {fmt(s.overflow)} L
                  </span>
                </div>
              ))}
              {estimate.daily.length > 0 && (
                <>
                  <h3>
                    {t(
                      "Forecast balance · projected",
                      "अनुमानित जल शेष",
                      "अंदाजित शिल्लक",
                    )}
                  </h3>
                  {estimate.daily.map((s, i) => (
                    <div key={i} className="between">
                      <span>
                        {t("Day", "दिन", "दिवस")} {i + 1}
                      </span>
                      <b>{fmt(s.closing)} L</b>
                      <span>
                        {t("Shortfall", "कमी", "तूट")} {fmt(s.shortfall)} L
                      </span>
                    </div>
                  ))}
                </>
              )}
              {signed ? (
                <form
                  className="stack"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (
                      confirm(
                        t("Save this plan?", "योजना सहेजें?", "योजना जतन करायची?"),
                      )
                    )
                      void act("/water/plans", {
                        ...draft,
                        measurements: snapshot ?? request,
                        confirmed: true,
                        reminder: draft.reminder
                          ? new Date(draft.reminder).toISOString()
                          : null,
                      });
                  }}
                >
                  <label>
                    {t("Use", "उपयोग", "वापर")}
                    <select
                      value={draft.use}
                      onChange={(e) =>
                        change({ ...draft, use: e.target.value })
                      }
                    >
                      {["household", "farm", "community"].map((v) => (
                        <option value={v} key={v}>
                          {v === "farm"
                            ? t("Farm", "खेत", "शेत")
                            : v === "household"
                              ? t("Household", "घर", "घर")
                              : t("Community", "समुदाय", "समुदाय")}
                        </option>
                      ))}
                    </select>
                  </label>
                  {(["name", "catchment", "notes", "reminder"] as const).map(
                    (k, i) => (
                      <label key={k}>
                        {
                          [
                            t("Plan name", "योजना का नाम", "योजनेचे नाव"),
                            t(
                              "Catchment type",
                              "संग्रह क्षेत्र का प्रकार",
                              "संकलन क्षेत्राचा प्रकार",
                            ),
                            t(
                              "Crop, soil, water source and seasonal notes",
                              "फ़सल, मिट्टी, जल स्रोत और मौसम",
                              "पीक, माती, जलस्रोत आणि हंगाम",
                            ),
                            t(
                              "Optional tank check · device time",
                              "टैंक जाँच · डिवाइस समय",
                              "टाकी तपासणी · स्थानिक वेळ",
                            ),
                          ][i]
                        }
                        <input
                          type={k === "reminder" ? "datetime-local" : "text"}
                          required={i < 2}
                          value={draft[k]}
                          onChange={(e) =>
                            change({ ...draft, [k]: e.target.value })
                          }
                        />
                      </label>
                    ),
                  )}
                  <button className="btn">
                    {t("Save plan", "योजना सहेजें", "योजना जतन करा")}
                  </button>
                  {error}
                </form>
              ) : (
                !scope.hosted && (
                  <button className="btn" onClick={() => go("account")}>
                    {t(
                      "Sign in as a resident to save plans",
                      "योजना सहेजने के लिए नागरिक लॉगिन करें",
                      "योजना जतन करण्यासाठी नागरिक प्रवेश करा",
                    )}
                  </button>
                )
              )}
            </>
          ) : (
            <p>
              {t(
                "Calculate to compare rainfall amounts and see how much fits.",
                "भंडारण और बहाव देखने के लिए गणना करें।",
                "साठा आणि ओसंडणारे पाणी पाहण्यासाठी गणना करा.",
              )}
            </p>
          )}
        </section>
        {plans.data?.map((p) => (
          <div key={p.id} className="panel stack">
            <h3>{p.name}</h3>
            <p>
              {p.use} · {p.catchment} · {p.notes}
            </p>
            {p.reminder && (
              <small>
                {t("Tank check", "टैंक जाँच", "टाकी तपासणी")} ·{" "}
                {new Date(p.reminder).toLocaleString(lang + "-IN")}
              </small>
            )}
            <div className="row">
              <button
                className="btn"
                onClick={() => {
                  set(p.measurements);
                  result(undefined);
                  change({
                    name: p.name,
                    notes: p.notes,
                    use: p.use,
                    catchment: p.catchment,
                    reminder: "",
                  });
                  window.scrollTo(0, 0);
                }}
              >
                {t("Load", "खोलें", "उघडा")}
              </button>
              <button
                className="btn"
                onClick={() => {
                  if (
                    confirm(
                      t("Remove this plan?", "योजना हटाएँ?", "योजना हटवायची?"),
                    )
                  )
                    void act(
                      "/water/plans/" + p.id,
                      undefined,
                      undefined,
                      "DELETE",
                    );
                }}
              >
                {t("Remove", "हटाएँ", "हटवा")}
              </button>
            </div>
          </div>
        ))}
        <section className="panel stack">
          <h2>{t("Local resources", "स्थानीय संसाधन", "स्थानिक संसाधने")}</h2>
          <details>
            <summary>
              {t("Farm water guide", "खेत का जल प्रबंधन", "शेतातील पाणी व्यवस्थापन")}
            </summary>
            <p>
              {t(
                "Compare drip near roots with sprinklers for wider coverage. Mulch can reduce evaporation and runoff. Check filters and leaks before irrigation. During dry periods, review daily shortfall and keep a reserve.",
                "जड़ों के लिए ड्रिप और अधिक क्षेत्र के लिए स्प्रिंकलर की तुलना करें। मल्च से वाष्पीकरण और बहाव घट सकता है। फ़िल्टर और रिसाव जाँचें। सूखे में रोज़ की कमी देखें और पानी बचाएँ।",
                "मुळांसाठी ठिबक आणि विस्तृत क्षेत्रासाठी तुषार सिंचनाची तुलना करा. आच्छादनामुळे बाष्पीभवन व वाहून जाणारे पाणी कमी होऊ शकते. गाळणी व गळती तपासा. दुष्काळात रोजची तूट पाहून राखीव साठा ठेवा.",
              )}
            </p>
            <a href="https://epubs.icar.org.in/index.php/IndFarm/article/download/175497/68102/556165">
              ICAR · Indian Farming ↗
            </a>
            <p>
              {t(
                "Use the measured volume for a sloped pond. Ask local specialists about recharge suitability and reuse restrictions. After flooding, keep affected storage out of drinking use pending local safety review.",
                "ढलान वाले तालाब की मापी हुई मात्रा भरें। पुनर्भरण और पुनः उपयोग के लिए स्थानीय विशेषज्ञ से पूछें। बाढ़ से प्रभावित पानी को जाँच से पहले न पिएँ।",
                "उतार असलेल्या तळ्याचे मोजलेले घनफळ वापरा. पुनर्भरण आणि पुनर्वापराबद्दल स्थानिक तज्ज्ञांना विचारा. पुराचा परिणाम झालेले पाणी तपासणीपूर्वी पिऊ नका.",
              )}
            </p>
            <a href="https://cgwb.gov.in/en/faq">CGWB ↗</a>
          </details>
          <details>
            <summary>
              {t(
                "Micro-irrigation documents",
                "सूक्ष्म सिंचाई दस्तावेज़",
                "सूक्ष्म सिंचन कागदपत्रे",
              )}
            </summary>
            {scheme ? (
              <>
                <p>
                  PMKSY · Maharashtra · {t("Reviewed", "समीक्षा", "पुनरावलोकन")}{" "}
                  {scheme.reviewed}
                </p>
                <p>
                  {t(
                    "Confirm the current intake and land and pump criteria on MahaDBT. The portal lists Aadhaar, 7/12 and 8-A land records, power bill, pre-sanction letter and purchase invoice. Do not send them here.",
                    "MahaDBT पर आवेदन, भूमि और पंप के नियम जाँचें। सूची में आधार, 7/12, 8-अ, बिजली बिल, पूर्व स्वीकृति पत्र और खरीद रसीद हैं। यहाँ न भेजें।",
                    "MahaDBT वर अर्ज, जमीन व पंपाचे निकष तपासा. यादीत आधार, ७/१२, ८-अ, वीज बिल, पूर्वसंमती पत्र व खरेदी पावती आहेत. येथे पाठवू नका.",
                  )}
                </p>
                <a href={scheme.source}>{scheme.name} ↗</a>
              </>
            ) : (
              <p>
                {t(
                  "Review needed. Check the current requirements on MahaDBT.",
                  "वर्तमान आवश्यकताएँ MahaDBT पर जाँचें।",
                  "सध्याचे निकष MahaDBT वर तपासा.",
                )}
              </p>
            )}
          </details>
          <a href="https://mahadbt.maharashtra.gov.in/Farmer/">
            MahaDBT · Micro-irrigation scheme and eligibility ↗
          </a>
          <a href="https://ffs.india-water.gov.in/">
            Central Water Commission · Flood forecasts ↗
          </a>
          <p>
            {t(
              "Eligibility and water quality are unverified. No booking or subsidy is guaranteed.",
              "पात्रता और पानी की गुणवत्ता सत्यापित नहीं है।",
              "पात्रता आणि पाण्याची गुणवत्ता तपासलेली नाही.",
            )}
          </p>
          <button className="btn" onClick={() => go("messages")}>
            {t(
              "Report a water shortage",
              "पानी की कमी बताएं",
              "पाणी टंचाई नोंदवा",
            )}
          </button>
        </section>
      </div>
    </div>
  );
}
