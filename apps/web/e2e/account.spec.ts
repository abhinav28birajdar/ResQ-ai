import { test, expect } from "@playwright/test";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

test("T14 T25 T26 browser account, saved water plan, confirmed thread and logout", async ({
  page: p,
}) => {
  const box = join(process.env.RESQ_DATA!, "mail");
  const email = randomUUID() + "@example.org",
    password = randomUUID();
  const ready = p.waitForResponse((r) => r.url().endsWith("/api/v1/auth/me"));
  await p.goto("/#account");
  expect((await ready).ok()).toBeTruthy();
  const button = (name: string) =>
    p.getByRole("button", { name, exact: true }).first();
  const input = (name: string) =>
    p.locator('main input[name="' + name + '"]').first();
  await button("Create account").click();
  await input("name").fill("Exercise visitor");
  await input("email").fill(email);
  await input("password").fill(password);
  const registration = p.waitForResponse((r) =>
    r.url().endsWith("/auth/register"),
  );
  await p.locator("main form button").first().click();
  expect((await registration).ok()).toBeTruthy();
  await expect(input("code")).toBeVisible();
  const code = readFileSync(
    join(
      box,
      readdirSync(box).find((x) => x.endsWith("-verify.txt"))!,
    ),
    "utf8",
  );
  await input("code").fill(code);
  await p.locator("main form button").first().click();
  await input("email").fill(email);
  await input("password").fill(password);
  // The hash changes just before the login reload. An immediate goto can
  // cancel that navigation before the client reads its signed-in identity.
  const signedIn = p.waitForResponse((r) =>
    r.url().endsWith("/api/v1/auth/me"),
  );
  await p.locator("main form button").first().click();
  await expect(p).toHaveURL(/#home$/);
  expect((await (await signedIn).json()).user?.role).toBe("citizen");
  await p.goto("/#water");
  await button("Calculate harvest").click();
  await expect(p.getByText("2,000 L", { exact: true }).first()).toBeVisible();
  await p.getByLabel("Plan name").fill("Practice roof");
  p.once("dialog", (d) => d.accept());
  await button("Save plan").click();
  await expect(p.getByRole("heading", { name: "Practice roof" })).toBeVisible();
  await p.screenshot({
    path: "../../artifacts/browser/water.png",
    fullPage: true,
  });
  await p.goto("/#messages");
  for (const [question, action] of [
    ["How much rainwater can I harvest?", "Calculate here"],
    ["मेरे खेत में बारिश का पानी कैसे जमा करूँ?", "यहाँ गणना करें"],
    ["पावसाचे पाणी किती साठवता येईल?", "इथे गणना करा"],
  ]) {
    await p.getByLabel("Private draft").fill(question);
    await button(action).click();
    const answer = p.locator("main form [role=status]");
    await expect(answer).toContainText(/2,000 L|२,००० L/);
    await expect(answer).toContainText(/500 L|५०० L/);
  }
  await p.getByLabel("Private draft").fill("Is there a free tank subsidy?");
  await expect(
    p.getByText(/Eligibility and availability are unverified/),
  ).toBeVisible();
  await expect(p.getByRole("link", { name: "MahaDBT ↗" })).toHaveAttribute(
    "href",
    "https://mahadbt.maharashtra.gov.in/Farmer/",
  );
  await p.getByLabel("Private draft").fill("Water is entering my house");
  await button("Review before sharing").click();
  const list = await p.request.get("/api/v1/threads");
  expect(await list.json()).toEqual([]);
  await button("Confirm and send").click();
  await expect(p.getByText(/Received by server #/)).toBeVisible();
  await p.goto("/#account");
  await button("Sign out").click();
  await expect(p.getByRole("heading", { name: "Sign in" })).toBeVisible();
  const me = await p.request.get("/api/v1/auth/me");
  expect((await me.json()).user).toBeNull();
});

test("T26 phone water layout and invalid manual input", async ({ page: p }) => {
  await p.setViewportSize({ width: 360, height: 800 });
  await p.goto("/#water");
  await p.getByRole("button", { name: "Calculate harvest" }).click();
  await expect(p.getByText("500 L", { exact: true }).first()).toBeVisible();
  expect(
    await p.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    ),
  ).toBeLessThanOrEqual(1);
  await p.screenshot({
    path: "../../artifacts/browser/water-phone.png",
    fullPage: true,
  });
  await p.context().setOffline(true);
  await p.getByRole("button", { name: "Calculate harvest" }).click();
  await expect(p.locator("main [role=alert]")).toContainText(
    "Offline estimate",
  );
  await expect(p.getByText("500 L", { exact: true }).first()).toBeVisible();
  await p.context().setOffline(false);
  await p.locator('input[name="fill"]').fill("4000");
  await p.getByRole("button", { name: "Calculate harvest" }).click();
  await expect(p.locator("main [role=alert]")).toContainText("capacity");
});
