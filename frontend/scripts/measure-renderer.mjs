import { chromium } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { performance } from "node:perf_hooks";

const software = process.env.EVOLUTIONX_RENDER_DRIVER !== "default";
const channel = process.env.EVOLUTIONX_TEST_CHANNEL || "msedge";
const browser = await chromium.launch({
  channel,
  args: software ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : [],
});
const site = "http://127.0.0.1:" + (process.env.EVOLUTIONX_FRONTEND_PORT ?? "3000");
const api = "http://127.0.0.1:" + (process.env.EVOLUTIONX_BACKEND_PORT ?? "8000");
const rows = [];
let graphicsRenderer = null;
const median = (values) => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)];
const read = async () => (await fetch(api + "/api/world")).json();
try {
  const populations = (process.env.EVOLUTIONX_BENCH_POPULATIONS ?? "48,100").split(",").map(Number);
  for (const population of populations) {
    const response = await fetch(api + "/api/world", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ population, playing: false,
        ...(process.env.EVOLUTIONX_BENCH_POPULATIONS && { predators: 0, metabolism: 0.22, food: 360 }) }),
    });
    if (!response.ok) throw Error(await response.text());
    const world = await response.json();
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    let snapshots = 0;
    page.on("websocket", (socket) => {
      if (socket.url().endsWith("/ws/world")) socket.on("framereceived", () => snapshots++);
    });
    await page.goto(site + "/world");
    const canvas = page.getByTestId("world-canvas").locator("canvas");
    await canvas.waitFor();
    graphicsRenderer ??= await canvas.evaluate((element) => {
      const context = element.getContext("webgl2") ?? element.getContext("webgl");
      const extension = context?.getExtension("WEBGL_debug_renderer_info");
      return extension && context ? context.getParameter(extension.UNMASKED_RENDERER_WEBGL) : null;
    });
    await page.getByRole("button", { name: "Play", exact: true }).click();
    await page.waitForFunction(() => Number(document.querySelector('[data-testid="world-tick"]').textContent) >= 15);
    const start = performance.now(), from = await read(), initialSnapshots = snapshots;
    const samples = [];
    for (let index = 0; index < 5; index++) {
      await new Promise((resolve) => setTimeout(resolve, 1100));
      samples.push(Number(await page.getByTestId("world-canvas").getAttribute("data-fps")));
    }
    const to = await read();
    const elapsed = (performance.now() - start) / 1000;
    if (from.epoch !== world.epoch || to.epoch !== world.epoch || !samples.every((fps) => fps > 0)) {
      throw Error("Benchmark frames are incomplete or came from another world.");
    }
    rows.push({
      startingPopulation: population, finalPopulation: to.metrics.population,
      medianFps: median(samples), fpsSamples: samples,
      simulationTicksPerSecond: (to.metrics.tick - from.metrics.tick) / elapsed,
      socketFramesPerSecond: (snapshots - initialSnapshots) / elapsed,
    });
    const stopped = await fetch(api + "/api/world/command", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ epoch: world.epoch, type: "pause" }),
    });
    if (!stopped.ok) throw Error(await stopped.text());
    await page.close();
  }
} finally {
  await browser.close();
}
const report = JSON.stringify({
  browser: `headless ${channel}`, graphics: software ? "forced SwiftShader" : "browser default",
  graphicsRenderer, viewport: [1440, 900], rows,
}, null, 2);
if (process.argv[2]) {
  await mkdir(dirname(process.argv[2]), { recursive: true });
  await writeFile(process.argv[2], report + "\n");
}
console.log(report);
