import { createHash } from "node:crypto";
import path from "node:path";
import { readFile } from "node:fs/promises";
export const dynamic = "force-dynamic";
export async function GET(
  _req: Request,
  { params }: { params: Promise<{ file: string }> },
) {
  const { file } = await params;
  if (
    !/^(latest\.json|outlook\.json|horizons\.json|impacts\.json|(optical|errors)\.png|(uncertainty|prediction|truth)\.(png|tif))$/.test(
      file,
    )
  )
    return new Response(null, { status: 404 });
  const base = path.resolve(
    process.env.RESQ_RESEARCH || "../../artifacts/research",
  );
  try {
    const hash = (data: Buffer) =>
      createHash("sha256").update(data).digest("hex");
    async function optional(name: string) {
      try {
        return JSON.parse(await readFile(path.join(base, name), "utf8"));
      } catch (e) {
        if ((e as NodeJS.ErrnoException).code === "ENOENT") return null;
        throw e;
      }
    }
    const manifest = file.endsWith(".json") ? file : "latest.json";
    const marker = await optional(manifest.replace(".json", ".state.json"));
    if (marker && marker.status !== "ok")
      return Response.json({ status: "unavailable" }, { status: 503 });
    const bytes = await readFile(path.join(base, manifest));
    if (marker && marker.sha256 !== hash(bytes))
      throw Error("Incomplete publication");
    const run = JSON.parse(bytes.toString("utf8"));
    if (manifest !== "latest.json") {
      const data = run;
      const expected =
        file === "impacts.json"
          ? "ifi-v3-conditional-1"
          : file === "horizons.json"
            ? "p95-leads-1"
            : "p95-day-1";
      if (
        data.status !== "ok" ||
        data.version !== expected ||
        (file === "impacts.json" && data.hazard !== "flood")
      )
        return new Response(null, { status: 503 });
      return Response.json(data, { headers: { "Cache-Control": "no-store" } });
    }
    const failed = await optional("failure.json");
    if (
      run.hazard !== "flood" ||
      run.status !== "ok" ||
      !Number.isFinite(Date.parse(run.timestamp)) ||
      (failed && !(Date.parse(failed.timestamp) < Date.parse(run.timestamp)))
    )
      throw Error("Study unavailable");
    if (file === "latest.json") {
      const scene = run.scenes.find(
        (s: { split: string }) => s.split === "test",
      );
      const grid = await optional("grid.json");
      if (
        grid &&
        grid.timestamp === run.timestamp &&
        grid.sha256 === run.artifacts["prediction.tif"]
      )
        scene.output_bounds = grid.bounds;
      if (
        scene.output_bounds &&
        (!Array.isArray(scene.output_bounds) ||
          scene.output_bounds.length !== 4 ||
          !scene.output_bounds.every(Number.isFinite))
      )
        throw Error("Invalid grid");
      return Response.json(run, { headers: { "Cache-Control": "no-store" } });
    }
    const expected = new URL(_req.url).searchParams.get("run");
    if (expected && expected !== run.timestamp)
      return new Response(null, { status: 409 });
    const data = await readFile(path.join(base, file));
    if (hash(data) !== run.artifacts[file]) throw Error("Incomplete layer");
    return new Response(new Uint8Array(data), {
      headers: {
        "Content-Type": file.endsWith("png")
          ? "image/png"
          : file.endsWith("json")
            ? "application/json"
            : "image/tiff",
        "Cache-Control": "no-store",
      },
    });
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code === "ENOENT")
      return Response.json({ status: "missing" }, { status: 404 });
    return Response.json({ status: "failed" }, { status: 503 });
  }
}
