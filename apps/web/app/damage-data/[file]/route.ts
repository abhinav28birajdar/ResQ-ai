import path from "node:path";
import { readFile } from "node:fs/promises";

export const dynamic = "force-dynamic";

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ file: string }> },
) {
  const { file } = await params;
  const layer =
    /^([0-9]|1[0-9])-(?:(?:before|after|change|impact|reference)\.webp|change\.tif)$/.exec(
      file,
    );
  if (file !== "summary.json" && !layer)
    return new Response(null, { status: 404 });
  const base = path.resolve(
    process.env.RESQ_DAMAGE ||
      (process.env.RESQ_RESEARCH
        ? path.join(process.env.RESQ_RESEARCH, "../damage")
        : "../../artifacts/damage"),
  );
  try {
    const state = JSON.parse(
      await readFile(path.join(base, "state.json"), "utf8"),
    );
    if (state.status !== "ok")
      return Response.json(
        { status: state.status === "processing" ? "processing" : "failed" },
        { status: 503 },
      );
    const manifest = await readFile(path.join(base, "summary.json"));
    const report = JSON.parse(manifest.toString("utf8"));
    if (
      report.status !== "ok" ||
      report.hazard !== "flood" ||
      !Array.isArray(report.scenes)
    )
      throw new Error();
    if (layer && Number(layer[1]) >= report.scenes.length)
      return new Response(null, { status: 404 });
    const bytes = layer ? await readFile(path.join(base, file)) : manifest;
    return new Response(new Uint8Array(bytes), {
      headers: {
        "Content-Type": file.endsWith(".tif")
          ? "image/tiff"
          : layer
            ? "image/webp"
            : "application/json",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch {
    return Response.json({ status: "missing" }, { status: 404 });
  }
}
