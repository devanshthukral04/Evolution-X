import { spawn, type ChildProcess } from "node:child_process";
import { once } from "node:events";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";
import type { Frame } from "../src/types/world";

const enabled = process.env.EVOLUTIONX_E2E_RESTART === "1";
const port = process.env.EVOLUTIONX_BACKEND_PORT ?? "8091";
const frontendPort = process.env.EVOLUTIONX_FRONTEND_PORT ?? "3091";
const api = "http://127.0.0.1:" + port;

test("creates, saves, recovers after process loss, transfers and exports", async ({ page, request }, info) => {
  test.skip(!enabled, "Use EVOLUTIONX_E2E_RESTART=1 for the private backend restart workflow");
  test.setTimeout(150_000);
  const output = info.outputPath("runtime");
  await mkdir(output, { recursive: true });
  const root = resolve("..");
  let application: ChildProcess | undefined;
  const errors: string[] = [];
  const logs: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  async function boot() {
    application = spawn(resolve(root, ".venv/Scripts/python.exe"), [
      "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", port, "--ws", "websockets-sansio",
    ], {
      cwd: root, windowsHide: true, env: { ...process.env, EVOLUTIONX_FRONTEND_PORT: frontendPort,
        EVOLUTIONX_WORLD_DB: resolve(output, "worlds.sqlite3"), EVOLUTIONX_RESEARCH_ROOT: resolve(output, "research") },
    });
    application.stderr?.on("data", (data) => logs.push(String(data)));
    application.stdout?.on("data", (data) => logs.push(String(data)));
    application.on("error", (error) => logs.push(error.message));
    await expect.poll(async () => {
      if (application?.exitCode !== null) throw new Error(logs.join("\n"));
      return (await request.get(api + "/api/health", { timeout: 600 }).catch(() => null))?.ok();
    }, { timeout: 15_000 }).toBeTruthy();
  }

  async function stop() {
    if (!application || application.exitCode !== null) return;
    const exit = once(application, "exit");
    application.kill();
    await exit;
  }

  const frame = async () => await (await request.get(api + "/api/world")).json() as Frame;
  try {
    await boot();
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Recent saved worlds" })).toBeVisible();
    await page.getByRole("button").filter({ has: page.getByRole("heading", { name: "Genesis", exact: true }) }).click();
    await page.getByLabel("World name").fill("Restart recovery specimen");
    await page.getByLabel("Initial population").fill("12");
    await page.getByRole("button", { name: "Initialize ecosystem" }).click();
    await expect.poll(async () => (await frame()).name).toBe("Restart recovery specimen");
    await expect(page.getByRole("heading", { name: "Restart recovery specimen" })).toBeVisible({ timeout: 25_000 });
    await expect.poll(async () => (await frame()).metrics.tick).toBeGreaterThan(5);
    await page.getByRole("button", { name: "Pause", exact: true }).click();
    await page.getByLabel("Active organism").selectOption("1");
    await expect(page.getByRole("heading", { name: "Organism #1" })).toBeVisible();
    await page.getByText("Creator tools", { exact: true }).click();
    await page.getByLabel("Biome", { exact: true }).selectOption("frozen");
    await page.getByLabel(/Base temperature/).fill("12");
    await page.getByRole("button", { name: "Apply biome settings" }).click();
    await expect.poll(async () => (await frame()).ecosystem?.regions.find((region) => region.id === "frozen")?.base_temperature).toBe(12);
    await page.getByRole("button", { name: "Save world" }).click();
    await expect(page.getByText(/Last saved/)).toBeVisible();
    const saved = await frame();
    await stop();
    await expect(page.getByText("Simulation connection lost")).toBeVisible();
    await boot();
    await expect(page.getByRole("button", { name: "Play", exact: true })).toBeEnabled({ timeout: 15_000 });
    expect((await frame()).creatures).toEqual(saved.creatures);
    expect((await frame()).ecosystem).toEqual(saved.ecosystem);
    await page.getByRole("link", { name: "World Library", exact: true }).last().click();
    const card = page.getByRole("article").filter({ hasText: "Restart recovery specimen" });
    await card.getByRole("link", { name: "Compare", exact: true }).click();
    await page.getByLabel("Alternative temperature", { exact: false }).fill("17");
    await page.getByRole("button", { name: "Compare branches" }).click();
    await expect(page.getByRole("img", { name: /Alternative conditions ecosystem/ })).toBeVisible({ timeout: 15_000 });
    await page.getByRole("link", { name: "World Library", exact: true }).click();
    await card.getByRole("button", { name: "Resume", exact: true }).click();
    await expect(page.getByTestId("world-tick")).toHaveText(String(saved.metrics.tick));
    await page.goto("/lab");
    await page.getByLabel("Run name").fill("Recovery workflow training");
    await page.getByLabel("Population size").fill("4");
    await page.getByLabel("Generations").fill("1");
    await page.getByLabel("Evaluation ticks").fill("40");
    await page.getByLabel("CPU workers").fill("2");
    await page.getByLabel("Arenas per genome").fill("1");
    await page.getByRole("button", { name: "Start training" }).click();
    await expect(page.getByRole("heading", { name: "Held-out assessment" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: "Transfer to Living World" }).click();
    await expect(page.getByText("lab transfer", { exact: true })).toBeVisible();
    await page.goto("/experiments");
    await page.getByLabel("Experiment name").fill("Recovery workflow comparison");
    await page.getByLabel("Evaluation ticks").fill("40");
    await page.getByLabel("Evaluation seeds").fill("711, 719");
    await page.getByRole("button", { name: "Run experiment" }).click();
    await expect(page.getByRole("heading", { name: "Outcome statistics" })).toBeVisible({ timeout: 30_000 });
    for (const label of ["CSV", "JSON"]) {
      const download = page.waitForEvent("download");
      await page.getByRole("link", { name: label, exact: true }).click();
      expect((await download).suggestedFilename()).toContain("." + label.toLowerCase());
    }
    expect(errors).toEqual([]);
  } finally {
    await stop();
    await info.attach("backend-log", { body: logs.join(""), contentType: "text/plain" });
  }
});
