"use client";
import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import "./research.css";

type Measure = { precision: number; recall: number; f1: number; brier: number };
type Study = {
  rows: number;
  threshold_count: number;
  version: string;
  timestamp: string;
  omitted: { no_positive_count: number };
  splits: Record<
    "train" | "validation" | "test",
    { positive: number; n: number }
  >;
  windows: Record<"train" | "validation" | "test", string>;
  baseline: Measure;
  test: Measure;
  importance: Record<string, number>;
};
const endpoint = "/research-data/impacts.json";

function ImpactResults({ data }: { data: Study }) {
  const { splits, windows, omitted } = data;
  const models: [string, Measure][] = [
    ["Training prevalence", data.baseline],
    ["Boosted trees", data.test],
  ];
  const drivers = Object.entries(data.importance)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);
  return (
    <>
      <p>
        Among completed events with at least one recorded death, can the event
        description distinguish those with {data.threshold_count} or more? The
        study excluded {omitted.no_positive_count.toLocaleString("en-IN")} of{" "}
        {data.rows.toLocaleString("en-IN")} inventory rows with no positive
        count. A missing count tells us nothing about actual losses.
      </p>
      <div className="rs-stats">
        {(["train", "validation", "test"] as const).map((k) => (
          <div key={k}>
            <small>
              {k === "train"
                ? "Training"
                : k === "validation"
                  ? "Validation"
                  : "Held out"}
            </small>
            <strong>
              {splits[k].positive} / {splits[k].n}
            </strong>
            <small>{windows[k]}</small>
          </div>
        ))}
      </div>
      <small>
        Each fraction shows events meeting the study threshold out of eligible
        records.
      </small>
      <div
        className="rs-scroll"
        tabIndex={0}
        role="region"
        aria-label="Event impact metrics"
      >
        <table aria-label="Historical impact comparison">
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
      <details>
        <summary>Which features mattered?</summary>
        <p>
          Increase in validation Brier score when each feature was shuffled.
          Results describe associations in a small sample.
        </p>
        {drivers.map(([name, value]) => (
          <div className="between" key={name}>
            <span>{name}</span>
            <strong>{value.toFixed(4)}</strong>
          </div>
        ))}
      </details>
      <p>
        The model uses final event duration and district coverage. It cannot
        predict future casualties. Reporting practices vary, and only{" "}
        {(data.test.precision * 100).toFixed(1)}% of flagged test cases met the
        threshold. These scores never affect SOS priorities.
      </p>
      <div className="between">
        <small>
          <a
            href="https://doi.org/10.5281/zenodo.11275211"
            target="_blank"
            rel="noreferrer"
          >
            M. Saharia, IIT Delhi · IFI-Impacts v3
          </a>{" "}
          · CC BY 4.0 · {data.timestamp.slice(0, 10)}
        </small>
        <a className="btn" href={endpoint} download>
          <Download size={16} />
          Aggregate metrics
        </a>
      </div>
    </>
  );
}

export default function Impacts() {
  const [result, set] = useState<Study | "loading" | "missing" | "failed">(
    "loading",
  );
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch(endpoint, { cache: "no-store", signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) {
          set(response.status === 404 ? "missing" : "failed");
          return;
        }
        const data = await response.json();
        if (!controller.signal.aborted)
          set(
            data.hazard === "flood" &&
              data.status === "ok" &&
              data.test &&
              data.baseline &&
              data.splits?.test &&
              data.windows &&
              data.importance &&
              data.omitted
              ? data
              : "failed",
          );
      })
      .catch(() => {
        if (!controller.signal.aborted) set("failed");
      });
    return () => controller.abort();
  }, [attempt]);
  return (
    <div className="research">
      <section className="panel stack">
        <div className="between">
          <h2>Reported human impact</h2>
          <small>India · Retrospective study</small>
        </div>
        {typeof result === "string" ? (
          <>
            <p role="status">
              {result === "loading"
                ? "Reading the event study…"
                : result === "missing"
                  ? "No local impact study published."
                  : "Impact study unavailable."}
            </p>
            {result !== "loading" && (
              <div>
                <button
                  className="btn"
                  onClick={() => {
                    set("loading");
                    retry((n) => n + 1);
                  }}
                >
                  Reload impact study
                </button>
              </div>
            )}
          </>
        ) : (
          <ImpactResults data={result} />
        )}
      </section>
    </div>
  );
}
