import { expect, test } from "@playwright/test";

const API = "http://127.0.0.1:" + (process.env.EVOLUTIONX_BACKEND_PORT ?? "8000");

test("training remains responsive, displays measured generations and transfers its champion", async ({ page, request }, info) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const created = await request.post(API + "/api/world", {data: {population: 20, playing: true}});
  expect(created.ok()).toBeTruthy();
  await page.goto("/lab");
  await page.getByLabel("Run name").fill("Browser training verification");
  await page.getByLabel("Population size").fill("4");
  await page.getByLabel("Generations").fill("2");
  await page.getByLabel("Evaluation ticks").fill("60");
  await page.getByLabel("CPU workers").fill("2");
  await page.getByLabel("Arenas per genome").fill("1");
  const stream = page.waitForEvent("websocket", (socket) => socket.url().includes("/ws/research/lab/"));
  await page.getByRole("button", { name: "Start training" }).click();
  await stream;
  await expect(page.getByRole("heading", { name: "Browser training verification" })).toBeVisible();
  expect((await request.get(API + "/api/health")).ok()).toBeTruthy();
  expect((await (await request.get(API + "/api/world")).json()).metrics.tick).toBeGreaterThan(0);
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("dialog", { name: "Settings" })).toBeVisible();
  await page.getByRole("button", { name: "Close dialog" }).click();
  await expect(page.getByRole("heading", { name: "Held-out assessment" })).toBeVisible({timeout: 25000});
  await expect(page.getByRole("heading", { name: "Fitness progression" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Best evolved network neural topology" })).toBeVisible();
  await page.getByLabel("Best evolved network neuron").selectOption("-1");
  await expect(page.getByText(/Food forward · Activation/)).toBeVisible();
  await page.getByText("Recorded evaluation frame", {exact: true}).last().click();
  await expect(page.getByRole("img", {name: /Recorded evaluation positions/}).last()).toBeVisible();
  await page.screenshot({path: info.outputPath("training-lab.png"), fullPage: true});
  await page.getByRole("button", { name: "Transfer to Living World" }).click();
  await expect(page).toHaveURL(/\/world$/);
  await expect(page.getByText("lab transfer", {exact: true})).toBeVisible();
  await page.getByText("Creator interventions", {exact: true}).click();
  await page.getByRole("button", {name: "Save genome", exact: true}).click();
  await expect(page.getByText("Genome saved to the champion library.")).toBeVisible();
  expect(errors).toEqual([]);
});

test("runs a matched experiment and downloads CSV and JSON", async ({ page }, info) => {
  await page.goto("/experiments");
  await page.getByLabel("Experiment name").fill("Browser matched-seed comparison");
  await page.getByLabel("Evaluation seeds").fill("5201, 5203");
  await page.getByLabel("Evaluation ticks").fill("60");
  await page.getByRole("button", { name: "Run experiment" }).click();
  await expect(page.getByRole("heading", { name: "Browser matched-seed comparison" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Outcome statistics" })).toBeVisible({timeout: 23000});
  await page.getByLabel("Outcome metric").selectOption("efficiency");
  await expect(page.getByRole("columnheader", { name: "Energy efficiency mean" })).toBeVisible();
  for (const extension of ["CSV", "JSON"]) {
    const download = page.waitForEvent("download");
    await page.getByRole("link", { name: extension, exact: true }).click();
    expect((await download).suggestedFilename()).toMatch(new RegExp(`\\.${extension.toLowerCase()}$`));
  }
  await page.screenshot({path: info.outputPath("experiments.png"), fullPage: true});
  await page.setViewportSize({width: 410, height: 860});
  await page.screenshot({path: info.outputPath("experiments-mobile.png"), fullPage: true});
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(410);
  await page.goto("/lab");
  await expect(page.getByRole("heading", {name: "Training Lab", exact: true})).toBeVisible();
  await page.screenshot({path: info.outputPath("training-lab-mobile.png"), fullPage: true});
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(410);
});
