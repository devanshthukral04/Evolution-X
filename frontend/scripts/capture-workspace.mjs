import { chromium, expect } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";

const site = "http://127.0.0.1:" + (process.env.EVOLUTIONX_FRONTEND_PORT ?? "3000");
const api = "http://127.0.0.1:" + (process.env.EVOLUTIONX_BACKEND_PORT ?? "8000");
const directory = process.argv[2] ?? "../docs/media";
const lab = process.argv[3];
const study = process.argv[4];
if (!lab || !study) throw new Error("Pass the completed training and experiment IDs");

await mkdir(directory, { recursive: true });
const browser = await chromium.launch({ channel: process.env.EVOLUTIONX_TEST_CHANNEL || "msedge" });
const errors = [];
const checks = [];
try {
  for (const mobile of [false, true]) {
    const width = mobile ? 410 : 1440;
    const page = await browser.newPage({ viewport: { width, height: mobile ? 860 : 900 }, reducedMotion: "reduce" });
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
    const take = async (name, fullPage = false) => {
      await page.evaluate(() => document.fonts.ready);
      const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
      if (scrollWidth > width) throw new Error(`${name} overflows ${width}px (${scrollWidth}px)`);
      await page.screenshot({ path: join(directory, name + (mobile ? "-mobile" : "") + ".png"), fullPage });
      checks.push({ name, width, scrollWidth });
    };
    await page.goto(site);
    await expect(page.getByRole("button").filter({ has: page.getByRole("heading", { name: "Genesis", exact: true }) })).toBeEnabled();
    await expect(page.getByRole("article").filter({ hasText: "Genesis reference" })).toBeVisible();
    await take("world-library", true);
    await page.getByRole("button", { name: /Custom Sandbox/ }).click();
    await page.getByText("Environmental physics").click();
    await expect(page.getByRole("dialog", { name: "Custom Sandbox" })).toBeVisible();
    await take("world-configuration");

    await page.goto(site + "/world");
    await expect(page.getByRole("heading", { name: "Genesis reference" })).toBeVisible();
    await expect(page.getByTestId("world-canvas").locator("canvas")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("world-canvas")).toHaveAttribute("data-fps", /\d/, { timeout: 20_000 });
    await page.getByLabel("Active organism").selectOption("1");
    await expect(page.getByRole("heading", { name: "Organism #1" })).toBeVisible();
    await page.getByText("Genome & neural activity", { exact: true }).click();
    await page.evaluate(() => window.scrollTo(0, 0));
    await take("living-world", mobile);

    await page.goto(site + "/lab?job=" + lab);
    await expect(page.getByRole("heading", { name: "Held-out assessment" })).toBeVisible({ timeout: 20_000 });
    await take("training-lab", true);

    await page.goto(site + "/experiments?job=" + study);
    await expect(page.getByRole("heading", { name: "Outcome statistics" })).toBeVisible({ timeout: 20_000 });
    await take("experiments", true);

    await page.goto(site + "/settings");
    await expect(page.getByLabel("World autosave")).toHaveValue("30");
    await take("settings");
    await page.close();
  }
  const health = await fetch(api + "/api/health");
  if (!health.ok || errors.length) throw new Error(JSON.stringify({ apiStatus: health.status, errors }));
  console.log(JSON.stringify({ checks, errors }, null, 2));
} finally {
  await browser.close();
}
