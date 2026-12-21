"use client";
import { useEffect, useState } from "react";
import {
  Download,
  Layers,
  RefreshCw,
  ArrowUpRight,
  FlaskConical,
} from "lucide-react";
import "./research.css";

type Entry = { name: string; f1: number; brier: number; ece: number };
type Model = Entry & {
  precision: number;
  recall: number;
  iou: number;
  ms: number;
  interval: number[] | null;
  calibration: { cut: number };
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  bins: { count: number; score: number; rate: number }[];
};
type Scene = {
  event: string;
  id: string;
  split: string;
  observed: string;
  crs: string;
  width: number;
  height: number;
  bounds: number[];
  output_bounds?: number[];
  grid_m: number;
  valid: number;
  water: number;
  excluded: number;
  permanent: number;
  rain_mm: number;
};
type Run = {
  status: string;
  hazard: string;
  timestamp: string;
  scenes: Scene[];
  config: {
    mode: string;
    version: string;
    seed: number;
    epochs: number;
    steps: number;
    batch: number;
    torch: string;
    train_seconds: number;
    weights: Record<string, { parameters: number; loss: number[] }>;
  };
  results: Model[];
  robustness: (Entry & { coverage: number; retained_f1: number | null })[];
  risk: {
    baseline_brier: number;
    boosted_brier: number;
    permutation_brier_delta: Record<string, number>;
  };
  rss_mib: number;
  peak_mib: number | null;
  exposure?: Record<
    string,
    { mapped: number; overlap: number; unscored: number }
  >;
};
const path = "/research-data/";
const pct = (n: number) => (n * 100).toFixed(1) + "%";
const fmt = (n: number) => n.toLocaleString("en-IN");
const layers = {
  prediction: "Prediction",
  truth: "Reference",
  uncertainty: "Uncertainty",
  errors: "Errors",
  optical: "Satellite",
};
type Layer = keyof typeof layers;
const dry = ["#cde0c5", "Land"],
  wet = ["#0c5e97", "Water candidate"],
  unknown = ["#2f3a3b", "Excluded"],
  permanent = ["#568fa3", "Permanent water"];
const legends = {
  prediction: [dry, wet, ["#cb702a", "Deferred"], permanent, unknown],
  truth: [dry, ["#0c5e97", "Reference water"], permanent, unknown],
  uncertainty: [
    ["#234f41", "Low ambiguity"],
    ["#f5af23", "High ambiguity"],
    permanent,
    unknown,
  ],
  errors: [
    ["#cde0c5", "True negative"],
    ["#0c5e97", "True positive"],
    ["#c26017", "False positive"],
    ["#93306e", "False negative"],
    permanent,
    unknown,
  ],
  optical: [],
};
function ScrollTable({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rs-scroll" role="region" aria-label={title} tabIndex={0}>
      <table aria-label={title}>{children}</table>
    </div>
  );
}
function Maps({ scene, run }: { scene: Scene; run: Run }) {
  const [layer, select] = useState<Layer>("prediction");
  const [failed, error] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [west, south, east, north] = scene.output_bounds ?? scene.bounds;
  const geo = layer !== "optical" && layer !== "errors";
  return (
    <section className="panel stack">
      <div className="between">
        <h2>Lake Victoria, Tanzania</h2>
        <small>
          <Layers />
          {scene.event} · {scene.observed.slice(0, 10)} · {scene.grid_m} m grid
        </small>
      </div>
      <div className="row rs-layers" role="group" aria-label="Flood map layer">
        {(Object.keys(layers) as Layer[]).map((k) => (
          <button
            key={k}
            type="button"
            aria-pressed={layer === k}
            onClick={() => {
              select(k);
              error(false);
            }}
          >
            {layers[k]}
          </button>
        ))}
      </div>
      {failed ? (
        <p role="alert">
          This layer could not load. Check the local raster files or choose
          another layer.
        </p>
      ) : (
        <div
          className="rs-map"
          tabIndex={0}
          role="region"
          aria-label="Historical flood raster"
        >
          <img
            style={{ width: zoom * 100 + "%" }}
            width={scene.width}
            height={scene.height}
            src={path + layer + ".png?run=" + encodeURIComponent(run.timestamp)}
            onError={() => error(true)}
            alt={
              layers[layer] +
              " for " +
              scene.event +
              " on " +
              scene.observed.slice(0, 10)
            }
          />
        </div>
      )}
      <div className="between">
        <div className="row rs-legend">
          {legends[layer].map(([color, label]) => (
            <small key={label}>
              <i style={{ background: color }} />
              {label}
            </small>
          ))}
        </div>
        <label className="row rs-zoom">
          Zoom
          <input
            aria-label="Raster zoom"
            type="range"
            min="1"
            max="4"
            step=".25"
            value={zoom}
            onChange={(e) => setZoom(+e.target.value)}
          />
        </label>
      </div>
      <small>
        {layer === "optical"
          ? "Sentinel-2 true colour with display stretch."
          : layer === "errors"
            ? "All scored pixels before deferral."
            : layer === "uncertainty"
              ? "Ambiguity peaks when the calibrated score reaches 0.5."
              : layer === "prediction"
                ? "Masked fusion defers pixels within 0.05 of the validation threshold."
                : "WorldFloodsv2 water labels outside mapped permanent water."}{" "}
        Excluded pixels include cloud, invalid sensor and missing reference
        data.
      </small>
      <div className="between">
        <small>
          {scene.crs} · {scene.width} × {scene.height} pixels ·{" "}
          {scene.output_bounds ? "Output grid" : "Source extent"} ·{" "}
          {west.toFixed(5)}° to {east.toFixed(5)}° E ·{" "}
          {Math.abs(north).toFixed(5)}° to {Math.abs(south).toFixed(5)}° S
        </small>
        {geo && (
          <a
            download
            className="btn"
            href={
              path + layer + ".tif?run=" + encodeURIComponent(run.timestamp)
            }
          >
            <Download size={16} /> GeoTIFF
          </a>
        )}
      </div>
    </section>
  );
}
function Report({ data }: { data: Run }) {
  const [method, setMethod] = useState("Masked fusion");
  const m =
    data.results.find((model) => model.name === method) ?? data.results[0];
  const cfg = data.config,
    scene = data.scenes.find((s) => s.split === "test")!;
  const model = cfg.weights[m.name];
  return (
    <>
      <div className="between">
        <div className="row">
          <span className="chip">
            <FlaskConical size={16} />{" "}
            {cfg.mode === "smoke" ? "Smoke test" : "Historical study"}
          </span>
          <span>
            {data.scenes.length} scenes · {cfg.version} ·{" "}
            {new Date(data.timestamp).toLocaleString("en-IN")}
          </span>
        </div>
        <a className="btn primary" download href={path + "latest.json"}>
          <Download size={17} /> Download run
        </a>
      </div>
      <p className="muted">
        This experiment maps visible surface water outside known permanent
        water. One held-out scene supports comparison only. Do not use these
        results for live warnings or dispatch.
      </p>
      <Maps scene={scene} run={data} />
      <section className="panel stack">
        <div className="between">
          <h2>Model comparison</h2>
          <small>
            {fmt(scene.valid)} evaluated pixels ·{" "}
            {pct(scene.water / scene.valid)} reference water
          </small>
        </div>
        <ScrollTable title="Model comparison">
          <thead>
            <tr>
              {[
                "Method",
                "F1 / Dice",
                "IoU",
                "Precision",
                "Recall",
                "Brier",
                "ECE",
                "Time",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.results.map((r) => (
              <tr key={r.name}>
                <th scope="row">{r.name}</th>
                <td>
                  <strong>{r.f1.toFixed(3)}</strong>
                  <span className="rs-bar">
                    <i style={{ width: pct(r.f1) }} />
                  </span>
                </td>
                <td>{r.iou.toFixed(3)}</td>
                <td>{pct(r.precision)}</td>
                <td>{pct(r.recall)}</td>
                <td>{r.brier.toFixed(4)}</td>
                <td>{r.ece.toFixed(4)}</td>
                <td>{r.ms.toFixed(1)} ms</td>
              </tr>
            ))}
          </tbody>
        </ScrollTable>
        <small>
          Full coverage before deferral. Higher F1 and IoU indicate closer
          agreement. Lower Brier score and expected calibration error (ECE)
          indicate smaller errors. Timing covers one CPU inference pass.
        </small>
        <div className="between">
          <h3>Calibration and errors</h3>
          <label>
            Inspect method
            <select value={m.name} onChange={(e) => setMethod(e.target.value)}>
              {data.results.map((r) => (
                <option key={r.name}>{r.name}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="rs-stats">
          {[
            ["True positives", m.tp],
            ["False positives", m.fp],
            ["False negatives", m.fn],
            ["True negatives", m.tn],
          ].map(([label, n]) => (
            <div key={label}>
              <small>{label}</small>
              <strong>{fmt(+n)}</strong>
            </div>
          ))}
        </div>
        <p>
          Validation threshold {m.calibration.cut.toFixed(3)}.{" "}
          {m.interval
            ? "Within-scene 95% block bootstrap F1 interval " +
              m.interval.map((n) => n.toFixed(3)).join(" – ") +
              "."
            : "Insufficient blocks for an interval."}{" "}
          {model
            ? fmt(model.parameters) + " learned parameters."
            : "Spectral threshold baseline."}
        </p>
        <details>
          <summary>Reliability by score bin</summary>
          <ScrollTable title="Reliability">
            <thead>
              <tr>
                <th>Mean score</th>
                <th>Observed positive rate</th>
                <th>Pixels</th>
              </tr>
            </thead>
            <tbody>
              {m.bins.map((b, i) => (
                <tr key={i}>
                  <td>{pct(b.score)}</td>
                  <td>{pct(b.rate)}</td>
                  <td>{fmt(b.count)}</td>
                </tr>
              ))}
            </tbody>
          </ScrollTable>
        </details>
      </section>
      <section className="panel stack">
        <h2>Stress tests</h2>
        <p className="muted">
          Masked fusion under simulated outages, conflicts and ablations. The
          last column considers accepted pixels only. Missing or conflicting
          optical evidence defers the whole scene.
        </p>
        <ScrollTable title="Robustness and ablations">
          <thead>
            <tr>
              {[
                "Inputs",
                "Raw F1",
                "Brier",
                "ECE",
                "Accepted",
                "Accepted F1",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.robustness.map((r) => (
              <tr key={r.name}>
                <th scope="row">{r.name === "all" ? "All sources" : r.name}</th>
                <td>{r.f1.toFixed(3)}</td>
                <td>{r.brier.toFixed(4)}</td>
                <td>{r.ece.toFixed(4)}</td>
                <td>{pct(r.coverage)}</td>
                <td>{r.retained_f1?.toFixed(3) ?? "Deferred"}</td>
              </tr>
            ))}
          </tbody>
        </ScrollTable>
      </section>
      <section className="panel stack">
        <h2>Terrain and rainfall</h2>
        <p>
          The held-out scene received {scene.rain_mm} mm of precipitation over
          the previous seven UTC days in the matched ERA5 grid cell. A
          retrospective gradient boosting model using rain, elevation and
          coordinates scored {data.risk.boosted_brier.toFixed(4)} Brier against{" "}
          {data.risk.baseline_brier.toFixed(4)} for constant training
          prevalence.
        </p>
        <small>
          Selected event scenes cannot establish future flood probability,
          humanitarian severity or confirmed damage. Forecasting is disabled.
        </small>
        {data.exposure && (
          <>
            <h3>Infrastructure overlap</h3>
            {Object.entries(data.exposure).map(([k, r]) => (
              <p key={k}>
                {r.overlap} of {r.mapped} mapped {k} intersect predicted water
                in the sampled area. {r.unscored} have no scored pixels.
              </p>
            ))}
            <small>
              These counts indicate possible exposure only. Copernicus Emergency
              Management Service (© 2020 European Union),{" "}
              <a href="https://mapping.emergency.copernicus.eu/activations/EMSR438/">
                [EMSR438] Ukerewe (AOI06) Delineation Map
              </a>
              .
            </small>
          </>
        )}
      </section>
      <section className="panel stack">
        <div className="between">
          <h2>Dataset and training</h2>
          <a
            href="https://huggingface.co/datasets/isp-uv-es/WorldFloodsv2"
            target="_blank"
            rel="noreferrer"
          >
            WorldFloodsv2{" "}
            <ArrowUpRight size={14} style={{ display: "inline" }} />
          </a>
        </div>
        <p>
          Seed {cfg.seed} · {cfg.epochs} epochs × {cfg.steps} steps · Batch{" "}
          {cfg.batch} · PyTorch {cfg.torch} · {cfg.train_seconds.toFixed(1)} s
          training pipeline · {data.peak_mib ?? data.rss_mib} MiB{" "}
          {data.peak_mib ? "peak" : "resident"}
        </p>
        <ScrollTable title="Geographic splits">
          <thead>
            <tr>
              {[
                "Event",
                "Split",
                "Observed",
                "Grid",
                "Valid pixels",
                "Water",
                "Excluded",
                "Permanent",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.scenes.map((s) => (
              <tr key={s.id}>
                <th scope="row">{s.event}</th>
                <td>{s.split}</td>
                <td>{s.observed.slice(0, 10)}</td>
                <td>{s.crs}</td>
                <td>{fmt(s.valid)}</td>
                <td>{fmt(s.water)}</td>
                <td>{fmt(s.excluded)}</td>
                <td>{fmt(s.permanent)}</td>
              </tr>
            ))}
          </tbody>
        </ScrollTable>
        <small>
          Adapted from Portalés-Julià et al. (2023), WorldFloodsv2,{" "}
          <a href="https://creativecommons.org/licenses/by-nc/4.0/">
            CC BY-NC 4.0
          </a>
          . Contains modified Copernicus Sentinel data, JRC surface water,
          Copernicus DEM and ERA5 data via{" "}
          <a href="https://open-meteo.com/">Open-Meteo</a>. The run download
          includes input checksums and provenance.
        </small>
      </section>
    </>
  );
}
export default function Research() {
  const [state, setState] = useState<Run | "loading" | "missing" | "failed">(
    "loading",
  );
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setState("loading");
    fetch(path + "latest.json", { cache: "no-store", signal: abort.signal })
      .then(async (response) => {
        if (response.status === 404) {
          setState("missing");
          return;
        }
        const data: Run = await response.json();
        if (
          !response.ok ||
          data.status !== "ok" ||
          data.hazard !== "flood" ||
          !data.scenes?.some((s) => s.split === "test") ||
          !data.results?.length ||
          !data.config?.weights ||
          !data.risk ||
          !data.robustness
        )
          throw Error();
        setState(data);
      })
      .catch(() => {
        if (!abort.signal.aborted) setState("failed");
      });
    return () => abort.abort();
  }, [attempt]);
  return (
    <div className="stack research">
      {typeof state === "object" ? (
        <Report data={state} />
      ) : (
        <section className="panel stack">
          <h2 role="status">
            {state === "loading"
              ? "Reading the local run…"
              : state === "missing"
                ? "No flood run published"
                : "Flood run unavailable"}
          </h2>
          {state !== "loading" && (
            <>
              <p>
                Check the research artifacts or run{" "}
                <code>python -m ml.run train</code> in the project ML
                environment.
              </p>
              <button
                className="btn"
                type="button"
                onClick={() => retry((i) => i + 1)}
              >
                <RefreshCw size={16} /> Retry
              </button>
            </>
          )}
        </section>
      )}
    </div>
  );
}
