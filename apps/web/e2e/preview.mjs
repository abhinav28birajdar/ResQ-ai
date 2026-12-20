import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
const baseURL = process.env.RESQ_CHECK_URL;
const browser = await chromium.launch({
  channel: process.env.RESQ_BROWSER || "chrome",
});
try {
  const a = await browser.newContext({ baseURL }),
    b = await browser.newContext({ baseURL });
  const page = await a.newPage();
  const second = await b.newPage();
  for (const p of [page, second]) {
    await p.goto("/");
    await p
      .getByText(/Temporary public demo/)
      .first()
      .waitFor();
  }
  const call = async (context, path, data, expected = 200, region = "Pune") => {
    const response = await context.request.fetch("/api/v1/" + path, {
      method: data ? "POST" : "GET",
      data,
      headers: {
        "X-ResQ-Region": region,
        "X-ResQ-User": "admin",
        Origin: baseURL,
      },
    });
    assert.equal(response.status(), expected, path);
    return response.json();
  };
  for (const path of ["health", "ready"])
    assert.equal((await call(a, path)).status, "ok");
  const info = await call(a, "deployment");
  assert.ok(info.demo && info.worker && info.migration === "004");
  if (process.env.RESQ_CHECK_SHA)
    assert.equal(info.revision, process.env.RESQ_CHECK_SHA);
  assert.equal((await call(a, "workspace")).role, "citizen");
  await call(a, "admin", undefined, 403);
  await call(a, "reports", { description: "Forbidden exercise text" }, 403);
  await page
    .getByRole("button", { name: "Send SOS", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: "Submit sample" }).click();
  await page.waitForURL("**/#reports");
  const report = await call(a, "demo/report", {});
  assert.equal(report.status, "acknowledged");
  for (let n = 0; n < 20; n++) {
    if ((await call(a, "deployment")).sample_jobs_completed === 1) break;
    await page.waitForTimeout(500);
  }
  assert.equal((await call(a, "deployment")).sample_jobs_completed, 1);
  assert.equal((await call(b, "deployment")).sample_jobs_completed, 0);
  assert.equal((await call(a, "reports")).length, 1);
  assert.deepEqual(await call(b, "reports"), []);
  assert.deepEqual(await call(a, "reports", undefined, 200, "Mumbai"), []);
  const result = await call(a, "water/calculate", {
    area: 100,
    rain: 25,
    capacity: 3000,
    fill: 1500,
    efficiency: 0.8,
  });
  assert.equal(result.overflow, 500);
  await call(a, "demo/reset", {});
  await page.goto("/");
  assert.deepEqual(await call(a, "reports"), []);
  console.log(
    "PASS isolated browser demo, worker, readiness, sample acknowledgment, replay, role denial, water, region and reset",
  );
} finally {
  await browser.close();
}
