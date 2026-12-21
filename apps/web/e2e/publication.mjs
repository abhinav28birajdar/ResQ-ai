import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { GET } from "../app/research-data/[file]/route.ts";

test("T17 an incomplete publication cannot mix old and new research layers", async (t) => {
  const original = process.env.RESQ_RESEARCH;
  const folder = await mkdtemp(path.join(tmpdir(), "resq-study-"));
  t.after(async () => {
    if (original === undefined) delete process.env.RESQ_RESEARCH;
    else process.env.RESQ_RESEARCH = original;
    await rm(folder, { recursive: true, force: true });
  });
  process.env.RESQ_RESEARCH = folder;
  const write = (name, body) =>
    writeFile(
      path.join(folder, name),
      typeof body === "string" ? body : JSON.stringify(body),
    );
  const get = (file, query = "") =>
    GET(new Request("http://localhost/research-data/" + file + query), {
      params: Promise.resolve({ file }),
    });
  const hash = (v) => createHash("sha256").update(v).digest("hex");
  const timestamp = "2026-02-14T10:00:00Z";
  const artifacts = { "prediction.tif": hash("a") };
  const run = {
    status: "ok",
    hazard: "flood",
    timestamp,
    scenes: [{ split: "test" }],
    artifacts,
  };
  assert.equal((await get("latest.json")).status, 404);
  await write("latest.json", run);
  await write("prediction.tif", "a");
  await write("grid.json", {
    timestamp,
    sha256: hash("a"),
    bounds: [1, 2, 3, 4],
  });
  assert.deepEqual(
    (await (await get("latest.json")).json()).scenes[0].output_bounds,
    [1, 2, 3, 4],
  );
  assert.equal((await get("prediction.tif")).status, 200);
  assert.equal((await get("prediction.tif", "?run=stale")).status, 409);
  await write("prediction.tif", "b");
  assert.equal((await get("prediction.tif")).status, 503);
  await write("latest.state.json", { status: "failed" });
  assert.equal((await get("latest.json")).status, 503);
  for (const [name, version] of [
    ["outlook", "p95-day-1"],
    ["horizons", "p95-leads-1"],
    ["impacts", "ifi-v3-conditional-1"],
  ]) {
    const file = name + ".json";
    const data = JSON.stringify({ status: "ok", hazard: "flood", version });
    await write(file, data);
    for (const status of ["processing", "failed", "ok"]) {
      await write(name + ".state.json", { status, sha256: hash(data) });
      assert.equal((await get(file)).status, status === "ok" ? 200 : 503);
    }
    await write(file, "{}");
    assert.equal((await get(file)).status, 503);
  }
});
