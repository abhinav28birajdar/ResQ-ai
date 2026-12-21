import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { mkdirSync, writeFileSync } from "node:fs";
test("Household invitation, check-in and reviewed district listing", async ({
  page: p,
  request,
}) => {
  await p.setViewportSize({ width: 390, height: 844 });
  await visit(p, "messages");
  const community = p
    .locator("details")
    .filter({ hasText: "Community & check-ins" });
  await community.locator("summary").click();
  await community.getByLabel("Review official contacts").check();
  await button(p, "Create private code").click();
  const output = community.locator("output");
  await expect(output).toHaveText(/^[0-9a-f]{32}$/);
  const code = await output.innerText();
  const joined = await request.post("/api/v1/neighbors/pair/join", {
    headers: {
      "x-resq-user": "citizen2",
      "x-resq-region": "Pune",
      "Idempotency-Key": crypto.randomUUID(),
    },
    data: { code, consent: true },
  });
  expect(joined.ok()).toBeTruthy();
  await button(p, "Hide code").click();
  await button(p, "Submit for review").click();
  await expect(community.getByText(/Awaiting review/).first()).toBeVisible();
  await button(p, "I’m OK").click();
  await expect(community.getByText(/You · I’m OK/)).toBeVisible();
  await widthCheck(p);
  await button(p, "End sharing").click();
  await expect(button(p, "End sharing")).toHaveCount(0);
  await button(p, "Withdraw listing").click();
  await expect(community.getByText(/Withdrawn/).first()).toBeVisible();
});

const folder = "../../artifacts/browser";
mkdirSync(folder, { recursive: true });
const shot = async (p: Page, name: string) =>
  p.screenshot({
    path: folder + "/" + name + ".png",
    fullPage: true,
    animations: "disabled",
  });
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true }).first();
const input = (p: Page, name: string) =>
  p.locator('form [name="' + name + '"]').first();
async function visit(p: Page, part = "home") {
  await p.goto("/#" + part);
  await expect(p.locator("main")).toBeVisible();
  await expect(p.locator("body")).not.toContainText("Application error");
  await p.evaluate(() => document.fonts.ready);
}
async function widthCheck(p: Page) {
  expect(
    await p.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    ),
  ).toBeLessThanOrEqual(1);
}
test.beforeEach(async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", (r) => r.abort());
});

test("T01 T08 T09 home, live data, navigation, languages, contacts, forecast, facilities, keyboard and accessibility", async ({
  page: p,
}) => {
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const feed = p.waitForResponse(
    (r) => r.url().includes("/api/v1/live?") && r.ok(),
  );
  await visit(p);
  const data = await (await feed).json();
  expect(data.region).toBe("Pune");
  await expect(p.getByText("Checking for updates…")).toHaveCount(0);
  if (data.weather)
    await expect(p.locator(".condition strong")).toContainText(
      Math.round(data.weather.temperature) + "°",
    );
  await shot(p, "home");
  await widthCheck(p);
  const axe = await new AxeBuilder({ page: p })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  writeFileSync(
    folder + "/axe-home.json",
    JSON.stringify(axe.violations, null, 2),
  );
  expect.soft(axe.violations.map((x) => x.id)).toEqual([]);
  await button(p, "View forecast").click();
  if (data.weather)
    await expect(p.locator(".forecast-date")).toHaveCount(
      data.weather.daily.length,
    );
  await shot(p, "forecast");
  await button(p, "ResQ AI").click();
  await p.setViewportSize({ width: 390, height: 844 });
  await shot(p, "home-phone");
  await widthCheck(p);
  await button(p, "Pune, Maharashtra").click();
  await button(p, "Mumbai, Maharashtra").click();
  await expect(button(p, "Mumbai, Maharashtra")).toBeVisible();
  await p.getByRole("button", { name: /^Language / }).click();
  await button(p, "हिन्दी").click();
  await expect(p.locator("h1")).toContainText("सुरक्षित");
  await button(p, "SOS भेजें").click();
  await expect(p.getByRole("dialog")).toContainText("आपात");
  await p.keyboard.press("Escape");
  await p.getByRole("button", { name: /^Language / }).click();
  await button(p, "मराठी").click();
  await expect(p.locator("h1")).toContainText("सुरक्षित रहा");
  await expect(p.locator(".weather")).not.toContainText("हवामान लोड होत आहे…");
  await shot(p, "marathi");
  await widthCheck(p);
  await p.getByRole("button", { name: /^Language / }).click();
  await button(p, "English").click();
  await button(p, "Menu").click();
  await button(p, "Emergency helplines").click();
  await expect(p.locator('main a[href="tel:112"]')).toBeVisible();
  await button(p, "Menu").click();
  await button(p, "Safety guide").click();
  await expect(p.locator("article")).toHaveCount(8);
  for (const title of [
    "Extreme heat",
    "Drought planning",
    "Thunderstorms and lightning",
  ]) {
    const article = p
      .locator("article")
      .filter({ has: p.getByRole("heading", { name: title }) });
    await expect(article).toBeVisible();
    await expect(article.locator("a")).toHaveAttribute("href", /^https:/);
  }
  await p.getByRole("searchbox").fill("flood");
  await button(p, "Search").click();
  await expect(p.locator("article")).toHaveCount(1);
  await expect(p.locator("article a")).toHaveAttribute("href", /^https:/);
  await p.getByRole("searchbox").fill("unsupported question about movie times");
  await button(p, "Search").click();
  await expect(p.locator("main")).toContainText("NDMA SACHET");
  await visit(p, "facilities");
  await expect(p.locator("main")).toContainText("KEM Hospital");
  await expect(p.locator("main")).toContainText("Capacity unknown");
  await widthCheck(p);
  await visit(p, "map");
  await expect(p.locator("main")).toContainText("OpenStreetMap");
  await widthCheck(p);
  await visit(p, "settings");
  await button(p, "Dark mode · Off").click();
  await expect(p.locator("html")).toHaveAttribute("data-theme", "dark");
  await shot(p, "settings-phone");
  expect(errors).toEqual([]);
});

test("T02 T09 encrypted offline SOS survives restart, retry and degraded sensors", async ({
  page: p,
  context,
}) => {
  await context.grantPermissions([]);
  await visit(p);
  await p.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await p.reload();
  await button(p, "Send SOS").click();
  await button(p, "Use my GPS location").click();
  await expect(p.getByText(/GPS unavailable/)).toBeVisible();
  await button(p, "Record voice").click();
  await expect(p.getByText(/Microphone unavailable/)).toBeVisible();
  await input(p, "description").fill("Offline exercise by the east entrance");
  await input(p, "location").fill("Training ground");
  await context.setOffline(true);
  await button(p, "Save SOS offline").click();
  await expect(p.getByText(/Saved on this device/)).toBeVisible();
  await p.reload({ waitUntil: "domcontentloaded" });
  await button(p, "My reports (1)").click();
  await expect(p.locator("main")).toContainText(
    "Offline exercise by the east entrance",
  );
  const stored = await p.evaluate(
    () =>
      new Promise<boolean>((resolve) => {
        const open = indexedDB.open("resq-queue");
        open.onsuccess = () => {
          const get = open.result
            .transaction("entries")
            .objectStore("entries")
            .getAll();
          get.onsuccess = () =>
            resolve(
              get.result.length > 0 &&
                get.result.every(
                  (x) => x.data instanceof ArrayBuffer && x.iv.length === 12,
                ),
            );
        };
      }),
  );
  expect(stored).toBe(true);
  await shot(p, "offline");
  await context.setOffline(false);
  await expect(
    p
      .locator(".event-row")
      .filter({ hasText: "Offline exercise by the east entrance" }),
  ).toHaveCount(1, { timeout: 28000 });
  await p.reload();
  await expect(
    p
      .locator(".event-row")
      .filter({ hasText: "Offline exercise by the east entrance" }),
  ).toHaveCount(1);
});

test("T03 T04 T05 T15 web drill from evidence to resolution and citizen history", async ({
  page: p,
}) => {
  await visit(p);
  async function create(description: string, photo = false) {
    await button(p, "Send SOS").click();
    await input(p, "description").fill(description);
    await input(p, "location").fill("West assembly ground");
    await input(p, "people").fill("3");
    if (photo)
      await p.locator("input[type=file]").setInputFiles({
        name: "training.png",
        mimeType: "image/png",
        buffer: await p.screenshot({
          clip: { x: 0, y: 0, width: 140, height: 100 },
        }),
      });
    await button(p, "Submit drill SOS").click();
    await expect(p.getByRole("dialog")).toContainText(
      "Received by the local server",
    );
    await expect(p.getByRole("dialog")).not.toContainText("Attachment failed");
    await button(p, "Track report").click();
    await expect(p.locator("main")).toContainText(description);
  }
  await create("Three people need water, west exercise", true);
  await create("West exercise, three people awaiting water");
  async function decide(
    row: string,
    action: string,
    field?: string,
    value?: string,
  ) {
    const list = p.locator("main .event-row").filter({ hasText: row });
    await list.click();
    const dialog = p.getByRole("dialog");
    await dialog.locator("[name=action]").selectOption(action);
    if (field)
      await input(p, field).selectOption(
        value ? { label: value } : { index: 1 },
      );
    await input(p, "note").fill("Exercise finding recorded for " + action);
    await button(p, "Confirm update").click();
    await expect(dialog).toHaveCount(0);
  }
  await visit(p, "operator");
  await expect(p.locator("main")).toContainText("Three people need water");
  await shot(p, "operator");
  const row = "Three people need water";
  await decide(row, "acknowledge", "priority", "high");
  await expect(p.locator("main")).toContainText("Acknowledged");
  await decide(row, "link", "linked_id");
  await expect(
    p.locator(".event-row").filter({ hasText: row }).locator(".chip"),
  ).toContainText("Acknowledged · #");
  await decide(row, "assign", "responder_id");
  await expect(p.locator("main")).toContainText("Assigned");
  await visit(p, "responder");
  await expect(p.locator(".event-row")).toHaveCount(1);
  await decide(row, "accept");
  await expect(p.locator("main")).toContainText("Accepted");
  await shot(p, "field");
  await decide(row, "resolve");
  await visit(p, "reports");
  await expect(p.locator(".event-row").filter({ hasText: row })).toContainText(
    "Resolved",
  );
  await p.locator(".event-row").filter({ hasText: row }).click();
  await p.getByText(/View evidence/).click();
  await expect(p.locator("dialog img,[role=dialog] img")).toHaveAttribute(
    "src",
    /^blob:/,
  );
});

test("T06 T07 T17 real flood dashboard, manifest metrics and safe missing run", async ({
  page: p,
  request,
}) => {
  const res = await request.get("/research-data/latest.json");
  expect(res.status()).toBe(200);
  const manifest = await res.json();
  expect(manifest.hazard).toBe("flood");
  await visit(p, "research");
  await expect(p.getByText("Lake Victoria, Tanzania")).toBeVisible();
  for (const m of manifest.results)
    await expect(
      p.getByRole("table", { name: "Model comparison" }),
    ).toContainText(m.f1.toFixed(3));
  await button(p, "Uncertainty").click();
  await expect(p.locator('main img[src*="uncertainty"]').first()).toBeVisible();
  await shot(p, "research");
  const outlook = await (
    await request.get("/research-data/outlook.json")
  ).json();
  await expect(
    p.getByRole("table", { name: "High flow comparison" }),
  ).toContainText(outlook.test.f1.toFixed(4));
  await p.getByLabel("Historical year").selectOption("2023");
  await expect(
    p.getByRole("img", { name: /2023 daily model scores/ }),
  ).toBeVisible();
  await p
    .getByRole("heading", { name: "High river flow" })
    .scrollIntoViewIfNeeded();
  await shot(p, "river-study");
  const impacts = await (
    await request.get("/research-data/impacts.json")
  ).json();
  await expect(
    p.getByRole("table", { name: "Historical impact comparison" }),
  ).toContainText(impacts.test.f1.toFixed(4));
  await expect(p.locator("main")).toContainText(
    "These scores never affect SOS priorities",
  );
  expect(impacts).not.toHaveProperty("series");
  await widthCheck(p);
  await p.setViewportSize({ width: 375, height: 800 });
  await widthCheck(p);
  await p.route("**/research-data/latest.json*", (r) =>
    r.fulfill({ status: 404, body: "{}" }),
  );
  await p.reload();
  await expect(p.locator("main")).toContainText("No flood run published");
  await p.route("**/research-data/latest.json*", (r) =>
    r.fulfill({ status: 503, body: "{}" }),
  );
  await button(p, "Retry").click();
  await expect(p.locator("main")).toContainText("Flood run unavailable");
  await p.route("**/research-data/latest.json*", (r) =>
    r.fulfill({ status: 200, json: { ...manifest, hazard: "earthquake" } }),
  );
  await p.reload();
  await expect(p.locator("main")).toContainText("Flood run unavailable");
  await expect(p.getByRole("table", { name: "Model comparison" })).toHaveCount(
    0,
  );
  await expect(p.locator('main img[src*="research-data/"]')).toHaveCount(0);
});

test("T10 T11 T12 regional alert publication, inbox, settings and moderation", async ({
  page: p,
}) => {
  await visit(p, "operator");
  await button(p, "Drill alerts").click();
  await button(p, "New draft").click();
  await input(p, "title").fill("Exercise update");
  await input(p, "message").fill("Assembly drill today");
  const date = new Date(Date.now() + 3600000);
  await input(p, "expires_at").fill(
    new Date(+date - date.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16),
  );
  await button(p, "Save draft").click();
  await expect(p.locator("main")).toContainText("draft · v1");
  await button(p, "Publish").click();
  await input(p, "note").fill("Reviewed for local exercise");
  await button(p, "Confirm publish").click();
  await expect(p.locator("main")).toContainText("published · v2");
  await visit(p, "alerts");
  await expect(p.locator("main")).toContainText("Exercise update");
  await button(p, "Notifications").click();
  await expect(p.getByRole("dialog")).toContainText(/Regional drill alert/);
  await button(p, "Mark all read").click();
  await p.keyboard.press("Escape");
  await visit(p, "settings");
  await p.getByLabel("Message").fill("Exercise feedback for review");
  await button(p, "Send").click();
  await expect(p.getByRole("status")).toHaveText("Saved");
  await visit(p, "admin");
  await button(p, "Feedback").click();
  await expect(p.locator("main")).toContainText("Exercise feedback for review");
  await button(p, "close").click();
  await input(p, "note").fill("Checked");
  await button(p, "Confirm").click();
  await expect(p.locator("main")).toContainText("closed");
  await button(p, "Audit").click();
  await shot(p, "admin");
});

test("T16 partner request to delivery, approval required", async ({
  page: p,
}) => {
  await visit(p, "operator");
  await button(p, "Supplies").click();
  await button(p, "New request").click();
  await input(p, "org_id").selectOption({ index: 1 });
  await input(p, "item").fill("food");
  await input(p, "quantity").fill("3");
  await button(p, "Request approval").click();
  await button(p, "Review request").click();
  await input(p, "accessible").check();
  await input(p, "note").fill("Verified accessible in this exercise");
  await button(p, "Approve request").click();
  await expect(p.locator("main")).toContainText("approved");
  await visit(p, "ngo");
  await button(p, "Review proposal").click();
  await input(p, "note").fill("Route checked");
  await button(p, "Confirm reservation").click();
  await button(p, "Record delivery").click();
  await input(p, "note").fill("Delivered in exercise");
  await button(p, "Confirm").click();
  await expect(p.locator("main")).toContainText("3 delivered");
  await shot(p, "partner");
});

test("T06 T17 infrastructure study maps and metric parity", async ({
  page: p,
  request,
}) => {
  const response = await request.get("/damage-data/summary.json");
  expect(response.status()).toBe(200);
  const result = await response.json();
  expect(result.scenes.length).toBeGreaterThanOrEqual(6);
  await visit(p, "research");
  await expect(
    p.getByText("Infrastructure change", { exact: true }),
  ).toBeVisible();
  await button(p, "Reference labels").click();
  await expect(p.locator('img[src*="0-reference.webp"]')).toBeVisible();
  for (const entry of result.infrastructure)
    await expect(p.getByLabel("Infrastructure change results")).toContainText(
      entry.f1.toFixed(3),
    );
  await p
    .getByText("Infrastructure change", { exact: true })
    .scrollIntoViewIfNeeded();
  await p
    .getByRole("heading", { name: "Infrastructure change" })
    .locator("xpath=../..")
    .screenshot({ path: folder + "/impact.png" });
  await p.setViewportSize({ width: 360, height: 740 });
  await widthCheck(p);
});

test("T02 T09 dropped response, failed photo, opt-in denied and resilient reconnect", async ({
  page: p,
  context,
  request,
}) => {
  await context.grantPermissions([]);
  await visit(p, "settings");
  await expect(button(p, "Browser notifications · Off")).toBeEnabled();
  await button(p, "Browser notifications · Off").click();
  await expect(p.locator(".toast")).toContainText("notifications unavailable");
  await p.route(
    "**/api/v1/reports",
    async (route) => {
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      await route.abort("failed");
    },
    { times: 1 },
  );
  await p.route(
    "**/api/v1/reports/*/media",
    (r) =>
      r.fulfill({
        status: 503,
        json: { detail: "Exercise upload interrupted" },
      }),
    { times: 1 },
  );
  await button(p, "Send SOS").click();
  await input(p, "description").fill("Dropped response exercise");
  await p.locator("input[type=file]").setInputFiles({
    name: "practice.png",
    mimeType: "image/png",
    buffer: await p.screenshot({
      clip: { x: 20, y: 30, width: 110, height: 130 },
    }),
  });
  await button(p, "Submit drill SOS").click();
  await expect(p.getByRole("dialog")).toContainText("Saved on this device");
  await button(p, "Track report").click();
  await button(p, "Retry").click();
  await expect(p.locator("main")).toContainText("Attachment pending");
  await button(p, "Retry").click();
  await expect(p.locator("main")).not.toContainText("Attachment pending");
  const rows = await (
    await request.get("/api/v1/reports", {
      headers: { "x-resq-user": "citizen", "x-resq-region": "Pune" },
    })
  ).json();
  const matches = rows.filter(
    (r: { description: string }) =>
      r.description === "Dropped response exercise",
  );
  expect(matches).toHaveLength(1);
  expect(matches[0].evidence).toHaveLength(1);
});

test("T03 T05 T10 live socket, assignment version warning, region isolation and deletion", async ({
  page: p,
  request,
}) => {
  const headers = { "x-resq-user": "operator", "x-resq-region": "Mumbai" };
  const citizen = { ...headers, "x-resq-user": "citizen" };
  await visit(p);
  await button(p, "Pune, Maharashtra").click();
  await button(p, "Mumbai, Maharashtra").click();
  const connected = p.waitForEvent("websocket", {
    predicate: (w) => w.url().includes("workspace=operator&region=Mumbai"),
  });
  await visit(p, "operator");
  const ws = await connected;
  await expect(p.locator("main")).toContainText("No reports here yet");
  const tick = ws.waitForEvent("framereceived");
  const entry = await request.post("/api/v1/reports", {
    headers: citizen,
    data: {
      client_id: "coordinated-update",
      description: "Exercise notice for Mumbai",
      hazard: "cyclone",
    },
  });
  expect(entry.status()).toBe(200);
  const record = await entry.json();
  await tick;
  await p
    .getByText(/Exercise notice for Mumbai/)
    .first()
    .click();
  await input(p, "action").selectOption("acknowledge");
  await input(p, "priority").selectOption("medium");
  const changed = await request.post(
    "/api/v1/reports/" + record.id + "/actions",
    {
      headers: { ...headers, "x-resq-user": "operator2" },
      data: {
        action: "acknowledge",
        version: record.version,
        priority: "high",
        note: "Second desk review",
      },
    },
  );
  expect(changed.status()).toBe(200);
  await expect(p.getByRole("dialog")).toContainText(
    "Report changed. Review version",
  );
  await p.keyboard.press("Escape");
  const snapshots = () =>
    p.evaluate(
      () =>
        new Promise<number>((resolve, reject) => {
          const connection = indexedDB.open("resq-queue");
          connection.onerror = () => reject(connection.error);
          connection.onsuccess = () => {
            const db = connection.result;
            const read = db
              .transaction("entries")
              .objectStore("entries")
              .getAllKeys();
            read.onsuccess = () =>
              resolve(
                read.result.filter((id) =>
                  String(id).startsWith("Mumbai/citizen/snapshot:"),
                ).length,
              );
            read.onerror = () => reject(read.error);
            db.close();
          };
        }),
    );
  await visit(p, "reports");
  await expect(p.locator("main")).toContainText("Exercise notice for Mumbai");
  await expect.poll(snapshots).toBeGreaterThan(0);
  await visit(p, "settings");
  const savedConsent = async () =>
    (
      await (
        await request.get("/api/v1/workspace", { headers: citizen })
      ).json()
    ).consent;
  await p.getByLabel("Allow use of feedback for research").check();
  await expect.poll(savedConsent).toBe(true);
  await expect(
    p.getByLabel("Allow use of feedback for research"),
  ).toBeChecked();
  await p.getByLabel("Allow use of feedback for research").uncheck();
  await expect.poll(savedConsent).toBe(false);
  await expect(
    p.getByLabel("Allow use of feedback for research"),
  ).not.toBeChecked();
  const exported = p.waitForEvent("download");
  await button(p, "Export records").click();
  expect((await exported).suggestedFilename()).toBe("resq-drill-export.json");
  p.once("dialog", async (d) => {
    await d.accept();
  });
  await button(p, "Delete drill records").click();
  await expect
    .poll(
      async () =>
        await (
          await request.get("/api/v1/reports", { headers: citizen })
        ).json(),
    )
    .toEqual([]);
  await expect.poll(snapshots).toBe(0);
  await visit(p, "reports");
  await expect(p.locator("main")).toContainText("No reports here yet");
  await button(p, "Mumbai, Maharashtra").click();
  await button(p, "Pune, Maharashtra").click();
  await expect(p.locator("main")).not.toContainText(
    "Exercise notice for Mumbai",
  );
});

test("T09 T10 operator opt-in delivers private previews for simultaneous SOS, weather and disaster changes", async ({
  page: p,
  request,
}) => {
  await p.addInitScript(() => {
    class TestNotification {
      static permission = "granted";
      static async requestPermission() {
        return "granted";
      }
      constructor(title: string, options: NotificationOptions) {
        sessionStorage.setItem(
          String(options.tag),
          JSON.stringify([title, options.body]),
        );
      }
    }
    Object.defineProperty(window, "Notification", { value: TestNotification });
  });
  // Hold every public value constant until the test advances both feed timestamps.
  const base = await (
    await request.get("/api/v1/live?region=Pune&language=en")
  ).json();
  let advanced = false;
  await p.route("**/api/v1/live?*", async (r) => {
    const date = advanced ? "2026-01-01T01:00:00Z" : "2026-01-01T00:00:00Z";
    const source = {
      name: "Controlled test",
      url: "https://example.org",
      status: "fresh",
      fetched_at: date,
      observed_at: date,
    };
    const weather = {
      ...base.weather,
      source,
      time: date,
      temperature: 21,
      condition: "Test observation",
    };
    const events = [
      {
        id: "controlled-change",
        hazard: "flood",
        title: "Test observation",
        place: "Pune",
        source: source.name,
        scope: "local",
        time: date,
        updated_at: date,
        stale: false,
      },
    ];
    await r.fulfill({ json: { ...base, weather, events } });
  });
  await visit(p, "operator");
  await button(p, "Notifications").click();
  await button(p, "Browser notifications · Off").click();
  await expect(button(p, "Browser notifications · On")).toBeEnabled();
  await p.keyboard.press("Escape");
  advanced = true;
  const result = await request.post("/api/v1/reports", {
    headers: { "x-resq-user": "citizen", "x-resq-region": "Pune" },
    data: {
      hazard: "flood",
      client_id: "notification-journey",
      description: "Private drill message",
    },
  });
  expect(result.ok()).toBe(true);
  for (const [kind, label] of [
    ["notice", "New drill notification"],
    ["weather", "Weather updated"],
    ["feed", "New disaster update"],
  ]) {
    await expect
      .poll(() => p.evaluate((k) => sessionStorage.getItem("resq-" + k), kind))
      .toBe(JSON.stringify(["ResQ AI", label]));
  }
  await button(p, "Notifications").click();
  await button(p, "Browser notifications · On").click();
  await expect(button(p, "Browser notifications · Off")).toBeEnabled();
});

test("T02 T09 unreadable evidence preserves SOS and names the attachment problem", async ({
  page: p,
  request,
}) => {
  await visit(p);
  await button(p, "Send SOS").click();
  await input(p, "description").fill("Local unreadable evidence drill");
  await p.locator("input[type=file]").setInputFiles({
    name: "exercise.png",
    mimeType: "image/png",
    buffer: Buffer.from("test"),
  });
  await p.evaluate(() => {
    FileReader.prototype.readAsDataURL = () => {
      throw new DOMException("Read failed", "NotReadableError");
    };
  });
  await button(p, "Submit drill SOS").click();
  await expect(p.getByRole("dialog")).toContainText(
    "Received by the local server",
  );
  await expect(p.getByRole("dialog")).toContainText(
    "Some attachments could not be saved",
  );
  const reports = await (
    await request.get("/api/v1/reports", {
      headers: { "x-resq-user": "citizen", "x-resq-region": "Pune" },
    })
  ).json();
  expect(
    reports.filter(
      (r: { description: string }) =>
        r.description === "Local unreadable evidence drill",
    ),
  ).toHaveLength(1);
});

test("T08 T12 phone layouts and enlarged citizen text", async ({ page: p }) => {
  await p.setViewportSize({ width: 360, height: 780 });
  for (const part of [
    "home",
    "operator",
    "responder",
    "ngo",
    "admin",
    "reports",
    "settings",
    "research",
  ]) {
    await visit(p, part);
    await expect(p.locator("main").first()).not.toBeEmpty();
    await widthCheck(p);
  }
  await visit(p);
  await p.addStyleTag({ content: "html, body {font-size: 24px !important}" });
  await button(p, "Send SOS").click();
  await expect(input(p, "description")).toBeVisible();
  await widthCheck(p);
  await p.keyboard.press("Escape");
  await expect(p.getByRole("dialog")).toHaveCount(0);
});
