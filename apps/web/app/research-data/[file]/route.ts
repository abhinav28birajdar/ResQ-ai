import path from "node:path";
import { readFile } from "node:fs/promises";
export const dynamic = "force-dynamic";
export async function GET(
  _req: Request,
  { params }: { params: Promise<{ file: string }> },
) {
  const { file } = await params;
  if (
    !/^(latest\.json|outlook\.json|impacts\.json|(optical|errors)\.png|(uncertainty|prediction|truth)\.(png|tif))$/.test(
      file,
    )
  )
    return new Response(null, { status: 404 });
  const base = path.resolve(
    process.env.RESQ_RESEARCH || "../../artifacts/research",
  );
  try {
    if (file === "outlook.json" || file === "impacts.json") {
      const data = JSON.parse(await readFile(path.join(base, file), "utf8"));
      const expected =
        file === "impacts.json" ? "ifi-v3-conditional-1" : "p95-day-1";
      if (
        data.status !== "ok" ||
        data.version !== expected ||
        (file === "impacts.json" && data.hazard !== "flood")
      )
        return new Response(null, { status: 503 });
      return Response.json(data, { headers: { "Cache-Control": "no-store" } });
    }
    const failed = await readFile(
      path.join(base, "failure.json"),
      "utf8",
    ).catch(() => null);
    const latest = await readFile(path.join(base, "latest.json"), "utf8").catch(
      () => null,
    );
    if (
      failed &&
      (!latest || JSON.parse(failed).timestamp > JSON.parse(latest).timestamp)
    )
      return Response.json({ status: "failed" }, { status: 503 });
    if (!latest || JSON.parse(latest).hazard !== "flood")
      return Response.json({ status: "missing" }, { status: 404 });
    const data = await readFile(path.join(base, file));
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
  } catch {
    return Response.json({ status: "missing" }, { status: 404 });
  }
}
