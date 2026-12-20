"use client";
import { useEffect, useState } from "react";
import { Download, Layers, RefreshCw } from "lucide-react";
import "./research.css";

type Scene = {
  id: string;
  index: number;
  assets: number;
  flagged: number;
  ambiguous: number;
  change_share: number;
  quality: {
    dx: number;
    dy: number;
    weak: boolean;
    correlation_after: number;
    coverage: number;
  };
};

type Summary = {
  status: string;
  hazard: string;
  version: string;
  generated: string;
  event: string;
  scenes: Scene[];
  infrastructure: {
    kind: string;
    positive: number;
    total: number;
    evaluated: number;
    f1: number | null;
    all_positive_f1: number | null;
    precision: number | null;
    recall: number | null;
  }[];
};

const modes = {
  after: "After flood",
  impact: "Change flags",
  reference: "Reference labels",
  change: "RGB difference",
};
type Mode = keyof typeof modes;
const path = "/damage-data/";
const score = (n: number | null) => (n === null ? "—" : n.toFixed(3));

function Comparison({ data }: { data: Summary }) {
  const [index, select] = useState(0);
  const [mode, choose] = useState<Mode>("impact");
  const [error, missing] = useState(false);
  const scene = data.scenes[index];
  return (
    <>
      <div className="between">
        <label>
          Scene{" "}
          <select
            value={index}
            onChange={(e) => {
              select(Number(e.target.value));
              missing(false);
            }}
          >
            {data.scenes.map((s) => (
              <option key={s.id} value={s.index}>
                {s.id} · {s.assets} features
              </option>
            ))}
          </select>
        </label>
        <small>{data.event} · Historical imagery</small>
      </div>
      <div
        className="row rs-layers"
        role="group"
        aria-label="Impact imagery layer"
      >
        {(Object.keys(modes) as Mode[]).map((k) => (
          <button
            type="button"
            aria-pressed={mode === k}
            key={k}
            onClick={() => {
              choose(k);
              missing(false);
            }}
          >
            {modes[k]}
          </button>
        ))}
      </div>
      {error ? (
        <p role="status">Image unavailable. Select a layer to retry.</p>
      ) : (
        <div className="two">
          {(["before", mode] as const).map((key) => {
            const label = key === "before" ? "Before flood" : modes[key];
            return (
              <figure style={{ margin: 0 }} key={key}>
                <img
                  width={650}
                  height={650}
                  style={{ width: "100%", height: "auto", borderRadius: 14 }}
                  src={path + index + "-" + key + ".webp"}
                  loading="lazy"
                  alt={label + " · SpaceNet 8 tile " + scene.id}
                  onError={() => missing(true)}
                />
                <figcaption>{label}</figcaption>
              </figure>
            );
          })}
        </div>
      )}
      {mode === "change" && (
        <small>
          Orange marks changed pixels. Yellow shows near-threshold pixels. Dark
          borders lack common observations.
        </small>
      )}
      {(mode === "impact" || mode === "reference") && (
        <small>
          Orange marks{" "}
          {mode === "impact" ? "change candidates" : "features labeled flooded"}
          . Mint marks other features. Grey means insufficient coverage.
          Outlines trace buildings and lines follow roads.
        </small>
      )}
      <p>
        {scene.flagged} of {scene.assets} features flagged · {scene.ambiguous}{" "}
        uncertain · {(scene.change_share * 100).toFixed(1)}% of valid pixels
        changed.
      </p>
      <small>
        Post-image shift ({scene.quality.dx}, {scene.quality.dy}) pixels · Edge
        correlation {score(scene.quality.correlation_after)} ·{" "}
        {(scene.quality.coverage * 100).toFixed(1)}% common coverage
      </small>
      {scene.quality.weak && (
        <p className="warning">
          Weak alignment. Treat feature assignments on this tile as uncertain.
        </p>
      )}
      <h3>Flood impact proxy · {data.scenes.length} image pairs</h3>
      <div
        className="rs-scroll"
        role="region"
        aria-label="Infrastructure change results"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              <th>Feature</th>
              <th>Evaluated</th>
              <th>Flooded</th>
              <th>Precision</th>
              <th>Recall</th>
              <th>F1</th>
              <th>All positive F1</th>
            </tr>
          </thead>
          <tbody>
            {data.infrastructure.map((m) => (
              <tr key={m.kind}>
                <td>{m.kind}</td>
                <td>
                  {m.evaluated} / {m.total}
                </td>
                <td>{m.positive}</td>
                <td>{score(m.precision)}</td>
                <td>{score(m.recall)}</td>
                <td>{score(m.f1)}</td>
                <td>{score(m.all_positive_f1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        These public training chips show a single German flood. The fixed RGB
        change rule can respond to shadows and vegetation. A flooded label
        indicates visible water or debris on a road or near a building.
        Structural damage and safe access remain unknown.
      </p>
      <div className="row">
        <a className="btn" download href={path + "summary.json"}>
          <Download size={16} />
          Metrics &amp; provenance
        </a>
        <a className="btn" download href={path + index + "-change.tif"}>
          <Download size={16} />
          Change GeoTIFF
        </a>
      </div>
      <small>
        <a href="https://www.spacenet.ai/sn8-challenge/">SpaceNet 8</a> ·
        SpaceNet Partners, Maxar, ©{" "}
        <a href="https://www.openstreetmap.org/copyright">
          OpenStreetMap contributors
        </a>{" "}
        · Adapted imagery and layers under{" "}
        <a href="https://creativecommons.org/licenses/by-sa/4.0/">
          CC BY-SA 4.0
        </a>{" "}
        · {data.version} · {data.generated.slice(0, 10)}
      </small>
    </>
  );
}

export default function Damage() {
  const [result, set] = useState<Summary | "loading" | "missing" | "failed">(
    "loading",
  );
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    set("loading");
    fetch(path + "summary.json", {
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (r) => {
        const data = await r.json();
        if (
          !r.ok ||
          data.status !== "ok" ||
          data.hazard !== "flood" ||
          !data.scenes?.length ||
          !data.infrastructure?.length
        ) {
          set(r.status === 404 ? "missing" : "failed");
          return;
        }
        set(data);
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
          <h2>Infrastructure change</h2>
          <small>
            <Layers size={16} /> SpaceNet 8
          </small>
        </div>
        {typeof result !== "string" ? (
          <Comparison data={result} />
        ) : (
          <>
            <p role="status">
              {result === "loading"
                ? "Reading the paired image study…"
                : result === "missing"
                  ? "No local image pairs published."
                  : "Image study unavailable. Check the run status."}
            </p>
            {result !== "loading" && (
              <div>
                <button
                  type="button"
                  className="btn"
                  onClick={() => retry((v) => v + 1)}
                >
                  <RefreshCw size={16} />
                  Retry
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
