"use client";

import { useEffect, useState } from "react";
import { Download, Waves } from "lucide-react";
import "./research.css";

type Metrics = {
  precision: number;
  recall: number;
  f1: number;
  brier: number;
  threshold: number;
};
type Run = {
  version: string;
  timestamp: string;
  sites: {
    site: string;
    split: string;
    first: string;
    last: string;
    positive: number;
    scored: number;
    reference_m3s: number;
  }[];
  test: Metrics;
  persistence: Metrics;
  series: { date: string; high: number; score: number }[];
  importance: Record<string, number>;
};

const path = "/research-data/outlook.json";
function Horizons() {
  type Row = {
    site: string;
    split: string;
    lead_days: number;
    metrics: Metrics & { fp: number; fn: number; n: number };
  };
  const [rows, set] = useState<Row[] | null>();
  useEffect(() => {
    const c = new AbortController();
    fetch("/research-data/horizons.json", {
      signal: c.signal,
      cache: "no-store",
    })
      .then(async (r) => {
        if (!r.ok) throw Error();
        const data = await r.json();
        if (
          !Array.isArray(data.rows) ||
          !data.rows.every(
            (v: Row) =>
              v.metrics &&
              [
                v.lead_days,
                v.metrics.f1,
                v.metrics.fp,
                v.metrics.fn,
                v.metrics.brier,
                v.metrics.n,
              ].every(Number.isFinite),
          )
        )
          throw Error();
        set(data.rows);
      })
      .catch(() => {
        if (!c.signal.aborted) set(null);
      });
    return () => c.abort();
  }, []);
  if (!rows)
    return (
      <small>
        {rows === null
          ? "Lead-time comparison unavailable."
          : "Loading lead times…"}
      </small>
    );
  return (
    <>
      <h3>Historical forecast horizons</h3>
      <p>
        Each row uses only inputs available by the model cutoff. Actual warning
        times are unknown.
      </p>
      <div className="rs-scroll">
        <table aria-label="Lead-time comparison">
          <thead>
            <tr>
              {[
                "Site",
                "Lead",
                "Days scored",
                "False alarms",
                "Misses",
                "F1",
                "Brier ↓",
              ].map((v) => (
                <th key={v}>{v}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.site + r.lead_days}>
                <th>
                  {r.site} · {r.split}
                </th>
                <td>{r.lead_days} d</td>
                <td>{r.metrics.n}</td>
                <td>{r.metrics.fp}</td>
                <td>{r.metrics.fn}</td>
                <td>{r.metrics.f1.toFixed(3)}</td>
                <td>{r.metrics.brier.toFixed(4)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <a download href="/research-data/horizons.json">
        Download metrics and calibration bins
      </a>
    </>
  );
}
function Results({ run }: { run: Run }) {
  const site = run.sites.find((s) => s.split === "test")!;
  const models: [string, Metrics][] = [
    ["Yesterday’s state", run.persistence],
    ["Boosted trees", run.test],
  ];
  const drivers = Object.entries(run.importance)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);
  const [year, choose] = useState(site.last.slice(0, 4));
  const days = run.series.filter((d) => d.date.startsWith(year));
  const hits = days.filter(
    (d) => d.high && d.score >= run.test.threshold,
  ).length;
  const missed = days.filter(
    (d) => d.high && d.score < run.test.threshold,
  ).length;
  const extra = days.filter(
    (d) => !d.high && d.score >= run.test.threshold,
  ).length;
  return (
    <>
      <p>
        {site.site} · {site.first} to {site.last}. On {site.positive} of{" "}
        {site.scored} days, simulated discharge exceeded the local 2014–17
        reference of {site.reference_m3s} m³/s. The experiment uses the previous
        week’s weather and river history to estimate high flow one day ahead.
      </p>
      <div
        className="rs-scroll"
        tabIndex={0}
        role="region"
        aria-label="River study metrics"
      >
        <table aria-label="High flow comparison">
          <thead>
            <tr>
              {["Method", "Precision", "Recall", "F1", "Brier ↓"].map((k) => (
                <th key={k} scope="col">
                  {k}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {models.map(([name, m]) => (
              <tr key={name}>
                <th scope="row">{name}</th>
                {[m.precision, m.recall, m.f1, m.brier].map((v, i) => (
                  <td key={i}>{v.toFixed(4)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="between">
        <h3>Daily model scores</h3>
        <select
          aria-label="Historical year"
          value={year}
          onChange={(e) => choose(e.target.value)}
        >
          {Array.from(new Set(run.series.map((d) => d.date.slice(0, 4)))).map(
            (y) => (
              <option key={y}>{y}</option>
            ),
          )}
        </select>
      </div>
      <figure>
        <svg
          role="img"
          aria-label={
            year + " daily model scores with high discharge days marked below"
          }
          style={{ width: "100%", display: "block" }}
          viewBox="0 0 730 133"
        >
          <rect width="730" height="133" rx="9" fill="var(--soft)" />
          <path
            d={"M0 " + (110 - run.test.threshold * 100) + "h730"}
            stroke="currentColor"
            strokeDasharray="5 5"
            opacity=".65"
          />
          <polyline
            fill="none"
            stroke="var(--green)"
            strokeWidth="2"
            points={days
              .map((d, i) =>
                [5 + (720 * i) / days.length, 110 - d.score * 100].join(","),
              )
              .join(" ")}
          />
          {days.map((d, i) =>
            d.high ? (
              <rect
                key={d.date}
                x={5 + (720 * i) / days.length}
                y={118}
                width={2.1}
                height={8}
                fill="currentColor"
              />
            ) : null,
          )}
        </svg>
        <figcaption>
          <small>
            January to December · Scores from 0 to 1 · Dashed decision threshold{" "}
            {run.test.threshold} · Marks below show high discharge days in the
            simulation.
          </small>
        </figcaption>
      </figure>
      <div className="rs-stats">
        {[
          [hits, "Detected days"],
          [missed, "Missed days"],
          [extra, "False alarms"],
        ].map(([v, label]) => (
          <div key={label}>
            <strong>{v}</strong>
            {label}
          </div>
        ))}
      </div>
      <details>
        <summary>What shaped the estimates?</summary>
        <p>
          Shuffling each input changed the validation Brier score by the amounts
          below. Larger increases suggest more influence. Related inputs can
          share influence.
        </p>
        {drivers.map(([k, v]) => (
          <div key={k} className="between">
            <span>{k}</span>
            <strong>{v.toFixed(5)}</strong>
          </div>
        ))}
      </details>
      <p>
        Historical research only. River estimates and reanalysed weather may
        arrive too late for forecasting. These scores cannot establish flooding,
        damage or human impact.
      </p>
      <div className="between">
        <small>
          GloFAS and ERA5 via Open-Meteo · CC BY 4.0 · {run.version} ·{" "}
          {run.timestamp.slice(0, 10)}
        </small>
        <a className="btn" href={path} download>
          <Download size={16} />
          Daily results
        </a>
      </div>
    </>
  );
}
export default function Outlook() {
  const [run, set] = useState<Run | "loading" | "missing" | "failed">(
    "loading",
  );
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const control = new AbortController();
    fetch(path, { cache: "no-store", signal: control.signal })
      .then(async (r) => {
        if (!r.ok) {
          set(r.status === 404 ? "missing" : "failed");
          return;
        }
        const data = await r.json();
        if (!control.signal.aborted)
          set(
            data.status === "ok" &&
              data.sites?.some((s: { split: string }) => s.split === "test") &&
              data.test &&
              data.series?.length &&
              data.importance &&
              data.persistence
              ? data
              : "failed",
          );
      })
      .catch(() => {
        if (!control.signal.aborted) set("failed");
      });
    return () => control.abort();
  }, [attempt]);
  return (
    <div className="research">
      <section className="panel stack">
        <div className="between">
          <h2>High river flow</h2>
          <small>
            <Waves size={16} /> Historical study
          </small>
        </div>
        {typeof run === "string" ? (
          <>
            <p role="status">
              {run === "loading"
                ? "Reading the river study…"
                : run === "missing"
                  ? "No local river study published."
                  : "River study unavailable."}
            </p>
            {run !== "loading" && (
              <div>
                <button
                  className="btn"
                  onClick={() => {
                    set("loading");
                    retry((v) => v + 1);
                  }}
                >
                  Reload river study
                </button>
              </div>
            )}
          </>
        ) : (
          <>
            <Results run={run} />
            <Horizons />
          </>
        )}
      </section>
    </div>
  );
}
