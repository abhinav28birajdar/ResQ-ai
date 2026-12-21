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
  assert.ok(info.demo && info.worker && info.migration === "009");
  if (process.env.RESQ_CHECK_SHA)
    assert.equal(info.revision, process.env.RESQ_CHECK_SHA);
  assert.equal((await call(a, "workspace")).role, "citizen");
  let region = "Pune";
  for (const next of ["Mumbai", "Nagpur", "Pune"]) {
    await second
      .getByRole("button", { name: region + ", Maharashtra", exact: true })
      .first()
      .click();
    const loaded = second.waitForResponse(
      (r) =>
        r.url().includes("/api/v1/live?") &&
        new URL(r.url()).searchParams.get("region") === next &&
        r.ok(),
      { timeout: 45000 },
    );
    await second
      .getByRole("dialog")
      .getByRole("button", { name: next + ", Maharashtra", exact: true })
      .click();
    const feed = await (await loaded).json();
    assert.equal(feed.region, next);
    assert.ok(Number.isFinite(Date.parse(feed.as_of)));
    assert.ok(feed.sources.length >= 5);
    if (feed.weather) {
      const w = feed.weather;
      assert.ok(
        Number.isFinite(Date.parse(w.time)) && Number.isFinite(w.temperature),
      );
      await second
        .locator(".condition strong")
        .filter({ hasText: Math.round(w.temperature) + "°C" })
        .first()
        .waitFor();
      if (w.source.name === "MET Norway") {
        assert.ok(
          w.window === "UTC" && w.hourly.length === 24 && w.daily.length > 0,
        );
        await second
          .locator("footer")
          .getByText(/MET Norway/)
          .waitFor();
      }
    } else {
      await second
        .getByText("Weather unavailable", { exact: true })
        .first()
        .waitFor();
    }
    console.log(
      next,
      feed.as_of,
      feed.sources.map((s) => s.name + " " + s.status).join(", "),
    );
    region = next;
  }
  await call(a, "admin", undefined, 403);
  await call(a, "reports", { description: "Forbidden exercise text" }, 403);
  await page
    .getByRole("button", { name: "Try SOS drill", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: "Submit sample" }).click();
  await page.waitForURL("**/#reports");
  const language = async (name) => {
    await page.getByRole("button", { name: /^Language / }).click();
    await page.getByRole("button", { name, exact: true }).click();
  };
  for (const [name, warning, label, description, note] of [
    [
      "हिन्दी",
      "सार्वजनिक अभ्यास",
      "बाढ़ रिपोर्ट का अभ्यास",
      "काल्पनिक अभ्यास",
      "स्वचालित पुष्टि",
    ],
    [
      "मराठी",
      "सार्वजनिक सराव",
      "पूर अहवालाचा सराव",
      "काल्पनिक सराव",
      "स्वयंचलित पोच",
    ],
    [
      "English",
      "Temporary public demo",
      "Simulate a flood report",
      "Synthetic drill",
      "Scripted exercise acknowledgment",
    ],
  ]) {
    await language(name);
    await page.getByText(warning, { exact: false }).first().waitFor();
    await page.getByRole("button", { name: label, exact: true }).click();
    const dialog = page.getByRole("dialog");
    await dialog
      .getByText(
        /No rescue service will be contacted|आपात सेवा से संपर्क नहीं होगा|आपत्कालीन सेवेशी संपर्क साधला जाणार नाही/,
      )
      .waitFor();
    await page.keyboard.press("Escape");
    await page.locator(".event-row").filter({ hasText: description }).click();
    await dialog.getByText(note, { exact: false }).waitFor();
    assert.equal(await dialog.locator("input, form, textarea").count(), 0);
    await page.keyboard.press("Escape");
  }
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
  assert.deepEqual(await call(a, "reports", undefined, 200, "Nagpur"), []);
  const result = await call(a, "water/calculate", {
    area: 100,
    rain: 25,
    capacity: 3000,
    fill: 1500,
    efficiency: 0.8,
  });
  assert.equal(result.overflow, 500);
  const btn = (name) => page.getByRole("button", { name, exact: true }).first();
  await btn("District help").click();
  await page.waitForURL("**/#messages");
  await btn("Calculate here").click();
  await page.getByRole("status").filter({ hasText: "500 L" }).first().waitFor();
  assert.match(
    await page.getByRole("link", { name: /ICAR/ }).getAttribute("href"),
    /^https:\/\/epubs\.icar\.org\.in\//,
  );
  assert.deepEqual(await call(a, "threads"), []);
  await call(
    a,
    "demo/message",
    { language: "en", confirmed: true, text: "reject input" },
    422,
  );
  await call(a, "demo/message", { language: "en", confirmed: false }, 422);
  await btn("Send sample message").click();
  await page.getByText(/Simulated district reply/).waitFor();
  await call(a, "demo/message", { language: "en", confirmed: true });
  const messages = await call(a, "threads");
  assert.equal(messages.length, 1);
  assert.deepEqual(
    messages[0].posts.map((p) => p.mine),
    [true, false],
  );
  assert.deepEqual(await call(b, "threads"), []);
  assert.deepEqual(await call(a, "threads", undefined, 200, "Nagpur"), []);
  await btn("Notifications").click();
  await page.getByRole("dialog").waitFor();
  assert.equal(
    await page.getByRole("button", { name: /Browser notifications/ }).count(),
    0,
  );
  await page.keyboard.press("Escape");
  await btn("Demo controls").click();
  await page.waitForURL("**/#account");
  await page.goto("/#settings");
  await btn("Reset exercise").waitFor();
  assert.equal(await page.locator("main form").count(), 0);
  await call(a, "demo/reset", undefined, 405);
  const prior = await browser.newContext({
    baseURL,
    storageState: await a.storageState(),
  });
  const response = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/v1/demo/reset") && r.request().method() === "POST",
  );
  await btn("Reset exercise").click();
  const reset = await response;
  assert.equal(reset.status(), 200);
  assert.ok(reset.headers()["x-request-id"]);
  await page.waitForURL("**/");
  assert.deepEqual(await call(prior, "reports"), []);
  assert.deepEqual(await call(prior, "threads"), []);
  await call(prior, "demo/report", {}, 409);
  await prior.close();
  await page.goto("/");
  assert.deepEqual(await call(a, "reports"), []);
  console.log(
    "PASS isolated browser demo, worker, readiness, sample acknowledgment, replay, role denial, water, region and reset, stale cookie rejection, multilingual drill, ICAR source and isolated district reply",
  );
} finally {
  await browser.close();
}
