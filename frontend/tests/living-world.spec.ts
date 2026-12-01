import { expect, test } from "@playwright/test";
import type { Frame } from "../src/types/world";

const API = "http://127.0.0.1:" + (process.env.EVOLUTIONX_BACKEND_PORT ?? "8000");

test("Genesis plays from live frames, pauses, inspects, follows, zooms and resets", async ({ page, request }, info) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(`${message.text()} ${message.location().url}`);
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "EvolutionX" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Predator vs Prey/ })).toBeEnabled();
  await expect(page.getByRole("link", { name: /Training Lab/ }).first()).toBeVisible();
  await page.screenshot({ path: info.outputPath("world-library.png"), animations: "disabled" });
  const socket = page.waitForEvent("websocket", (socket) => socket.url().endsWith("/ws/world"));
  await page.getByRole("button", { name: "Quick Start" }).click();
  const stream = await socket;
  await stream.waitForEvent("framereceived");
  await expect(page.getByRole("heading", { name: "Genesis" })).toBeVisible();
  const canvas = page.getByTestId("world-canvas").locator("canvas");
  await expect(canvas).toBeVisible({ timeout: 15_000 });
  await expect.poll(async () => Number(await page.getByTestId("world-tick").innerText())).toBeGreaterThan(5);
  await page.getByRole("button", { name: "Pause" }).click();
  await expect(page.getByRole("button", { name: "Play" })).toBeEnabled();
  const state = await (await request.get(API + "/api/world")).json() as Frame;
  await expect(page.getByTestId("world-tick")).toHaveText(String(state.metrics.tick));
  await expect(page.getByTestId("population")).toHaveText(String(state.creatures.length));
  await page.screenshot({ path: info.outputPath("living-world.png") });

  const cell = state.creatures.find((cell) => cell.x > 75 && cell.x < 305 && cell.y > 60 && cell.y < 160)!;
  const box = (await canvas.boundingBox())!;
  const scale = Math.min(box.width / state.width, box.height / state.height);
  await canvas.click({ position: {
    x: box.width / 2 + (cell.x - state.width / 2) * scale,
    y: box.height / 2 + (cell.y - state.height / 2) * scale,
  } });
  await expect(page.getByRole("heading", { name: `Organism #${cell.id}` })).toBeVisible();
  await page.getByText("Genome & neural activity").click();
  await expect(page.getByRole("img", { name: "Neural topology with live activations" })).toBeVisible();
  await expect(page.getByText("Node activations")).toBeVisible();
  await page.getByRole("checkbox", { name: "Sensor overlay" }).check();
  await page.getByRole("button", { name: "Follow creature" }).click();
  await expect(page.getByText("Following", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Magnification")).toHaveText("2.4×");
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect(page.getByLabel("Magnification")).toHaveText("2.9×");
  await page.screenshot({ path: info.outputPath("creature-inspector.png") });
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 85, box.y + box.height / 2 + 15, { steps: 5 });
  await page.mouse.up();
  await expect(page.getByText("Following", { exact: true })).toBeHidden();
  await page.getByRole("button", { name: "Fit world" }).click();
  await expect(page.getByLabel("Magnification")).toHaveText("1.0×");
  await page.getByRole("button", { name: "Toggle fullscreen" }).click();
  await expect.poll(() => page.evaluate(() => !!document.fullscreenElement)).toBe(true);
  await page.getByRole("button", { name: "Toggle fullscreen" }).click();
  await expect.poll(() => page.evaluate(() => !!document.fullscreenElement)).toBe(false);
  await page.getByLabel("Simulation speed").selectOption("2");
  await expect.poll(async () => (await (await request.get(API + "/api/world")).json()).speed).toBe(2);
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(page.getByTestId("world-tick")).toHaveText("0");
  expect(errors).toEqual([]);
});

test("biomes and Creator tools control the same real ecosystem", async ({ page, request }, info) => {
  const response = await request.post(API + "/api/world", {
    data: { preset: "custom", playing: false, population: 1, food: 0, predators: 0 },
  });
  expect(response.ok()).toBeTruthy();
  const initial = await response.json() as Frame;
  const read = async () => await (await request.get(API + "/api/world")).json() as Frame;
  await page.goto("/world");
  await expect(page.getByRole("heading", { name: "Custom Sandbox", level: 1 })).toBeVisible();
  await page.getByText("Creator tools", { exact: true }).click();
  await page.getByLabel("Biome", { exact: true }).selectOption("frozen");
  await page.getByLabel("Environmental event").selectOption("flood");
  await page.getByRole("button", { name: "Trigger event" }).click();
  await expect.poll(async () => (await read()).ecosystem?.hazards).toEqual(
    [expect.objectContaining({ kind: "flood", region: "frozen" })],
  );
  const canvas = page.getByTestId("world-canvas").locator("canvas");
  await expect(canvas).toBeVisible();
  await expect(page.getByTestId("world-canvas")).toHaveAttribute("data-fps", /\d/, { timeout: 15_000 });
  const box = (await canvas.boundingBox())!;
  const scale = Math.min(box.width / initial.width, box.height / initial.height);
  const point = { x: box.width / 2 + (198 - initial.width / 2) * scale,
    y: box.height / 2 + (83 - initial.height / 2) * scale };
  await page.getByLabel("Placement tool").selectOption("food");
  await canvas.click({ position: point });
  await expect.poll(async () => (await read()).metrics.food).toBe(1);
  await page.getByLabel("Placement tool").selectOption("obstacle");
  await canvas.click({ position: point });
  await expect.poll(async () => (await read()).obstacles.length).toBe(1);
  await page.getByLabel("Placement tool").selectOption("remove_obstacle");
  await canvas.click({ position: point });
  await expect.poll(async () => (await read()).obstacles.length).toBe(0);
  await page.getByLabel("Placement tool").selectOption("");
  await page.getByLabel("Active organism").selectOption("1");
  await expect(page.getByRole("heading", { name: "Organism #1" })).toBeVisible();
  await page.getByText("Creator interventions", { exact: true }).click();
  await page.getByRole("button", { name: "Infect", exact: true }).click();
  await expect.poll(async () => (await read()).metrics.ecology?.infected).toBe(1);
  await page.getByRole("button", { name: "Clone", exact: true }).click();
  await expect.poll(async () => (await read()).metrics.population).toBe(2);
  await page.getByRole("checkbox", { name: "Chemical overlay" }).check();
  await page.screenshot({ path: info.outputPath("ecosystem-creator.png") });
});

test("custom world inputs reach Python and display preferences persist", async ({ page, request }, info) => {
  await page.setViewportSize({ width: 430, height: 900 });
  await page.goto("/");
  await page.getByRole("button", { name: "Create New World" }).click();
  await page.getByRole("button", { name: /Custom Sandbox/ }).click();
  const dialog = page.getByRole("dialog", { name: "Custom Sandbox" });
  await dialog.getByLabel("Random seed").fill("27");
  await dialog.getByLabel("Initial population").fill("12");
  await dialog.getByRole("button", { name: "Initialize ecosystem" }).click();
  await expect(page.getByRole("heading", { name: "Custom Sandbox", level: 1 })).toBeVisible();
  const state = await (await request.get(API + "/api/world")).json() as Frame;
  expect(state.seed).toBe(27);
  await expect(page.getByTestId("population")).toHaveText("12");
  await expect(page.getByTestId("world-canvas").locator("canvas")).toBeVisible({ timeout: 15_000 });
  await page.screenshot({ path: info.outputPath("living-world-mobile.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(430);
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByLabel("Reduced motion").check();
  await page.getByLabel("Graphics quality").selectOption("economy");
  await page.getByRole("button", { name: "Close dialog" }).click();
  await page.reload();
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByLabel("Reduced motion")).toBeChecked();
  await expect(page.getByLabel("Graphics quality")).toHaveValue("economy");
});
