"use client";
import { useState } from "react";
import { api, describe, useAction, useApp, useData } from "./core";
import { Droplets, Printer } from "lucide-react";
type Day = {
  rain: number;
  gross: number;
  collectable: number;
  spare: number;
  stored: number;
  overflow: number;
  total: number;
  days: number | null;
  closing: number;
  shortfall: number;
};
type Estimate = Day & { capacity: number; scenarios: Day[]; daily: Day[] };
const defaults = {
  area: 100,
  rain: 25,
  efficiency: 0.8,
  loss: 0,
  capacity: 3000,
  fill: 1500,
  reserve: 0,
  demand: 0,
  daily_loss: 0,
  length: 2,
  width: 1,
  depth: 1,
};
type Measures = typeof defaults & { shape: string };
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
    [issue, fail] = useState(""),
    [draft, change] = useState({
      name: "",
      use: "household",
      catchment: "Roof",
      notes: "",
      reminder: "",
    });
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
              if (window.matchMedia("(max-width: 850px)").matches)
                requestAnimationFrame(() =>
                  document
                    .querySelector(".hub-grid [aria-live]")
                    ?.scrollIntoView({ block: "start" }),
                );
            } catch (e) {
              fail(describe(e));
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
              <option value="measured">Measured tank or pond · L</option>
              <option value="rectangle">Rectangular tank</option>
              <option value="cylinder">Vertical cylinder</option>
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
              <small>Open-Meteo · {weather.time} · Forecast</small>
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
                  <span>{d.rain_chance}%</span>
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
                <Printer /> Print
              </button>
            )}
          </div>
          {estimate ? (
            <>
              <meter
                min={0}
                max={estimate.capacity}
                value={estimate.total}
                aria-label="Final fill"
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
                  <h3>Forecast balance · projected</h3>
                  {estimate.daily.map((s, i) => (
                    <div key={i} className="between">
                      <span>Day {i + 1}</span>
                      <b>{fmt(s.closing)} L</b>
                      <span>Shortfall {fmt(s.shortfall)} L</span>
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
                        measurements: request,
                        confirmed: true,
                        reminder: draft.reminder
                          ? new Date(draft.reminder).toISOString()
                          : null,
                      });
                  }}
                >
                  <label>
                    Use
                    <select
                      value={draft.use}
                      onChange={(e) =>
                        change({ ...draft, use: e.target.value })
                      }
                    >
                      {["household", "farm", "community"].map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </label>
                  {(["name", "catchment", "notes", "reminder"] as const).map(
                    (k, i) => (
                      <label key={k}>
                        {
                          [
                            "Plan name",
                            "Catchment type",
                            "Crop, soil, water source and seasonal notes",
                            "Optional tank check · device time",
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
                    Sign in as a resident to save plans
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
                Load
              </button>
              <button
                className="btn"
                onClick={() => {
                  if (confirm("Remove this plan?"))
                    void act(
                      "/water/plans/" + p.id,
                      undefined,
                      undefined,
                      "DELETE",
                    );
                }}
              >
                Remove
              </button>
            </div>
          </div>
        ))}
        <section className="panel stack">
          <h2>{t("Local resources", "स्थानीय संसाधन", "स्थानिक संसाधने")}</h2>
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
            Report a water shortage
          </button>
        </section>
      </div>
    </div>
  );
}
