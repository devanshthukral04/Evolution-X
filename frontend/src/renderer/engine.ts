import { Application, Container, Graphics, Sprite, Text, Texture } from "pixi.js";
import { lerpAngle, usePreferences, useWorld } from "@/store/world";
import type { Creature, Frame, PlacementTool } from "@/types/world";
import { cellImage, palettes, seeded, tentacleImage } from "./specimen";
import { glowTexture, obstacleTexture, terrainTexture } from "./terrain";

export type CameraControl = { zoom: (factor: number) => void; fit: () => void };
type CellView = { body: Sprite; core: Sprite; tentacles: Sprite; color: number };
type Effect = { x: number; y: number; color: number; time: number };
const arenaPalette: Record<string, string> = { genesis: "teal", custom: "green", extreme: "ice", survival: "gold" };
const setSize = (sprite: Sprite, size: number) => { sprite.width = sprite.height = size; };
const clamp = (number: number, min: number, max: number) => Math.max(min, Math.min(max, number));
const mix = (a: number, b: number, t: number) => a + (b - a) * t;

export async function mountWorld(
  host: HTMLDivElement,
  onZoom: (zoom: number) => void,
  signal: AbortSignal,
  onPlace: (tool: PlacementTool, x: number, y: number) => void,
): Promise<CameraControl> {
  const app = new Application();
  await app.init({
    preference: "webgl", antialias: false, background: "#080d14",
    resolution: Math.min(window.devicePixelRatio || 1, 1.5), autoDensity: true,
  });
  if (signal.aborted) {
    app.destroy(true, { children: true });
    throw new DOMException("Renderer closed", "AbortError");
  }
  app.canvas.setAttribute("aria-label", "Interactive live ecosystem");
  host.appendChild(app.canvas);
  const scene = new Container();
  app.stage.addChild(scene);
  const ground = new Container(), objects = new Container(), nutrients = new Container();
  const bodyLayer = new Container(), particles = new Container(), fibers = new Container();
  const labels = new Container();
  const crossings = new Graphics(), hazards = new Graphics(), chemistry = new Graphics();
  const hud = new Graphics(), trails = new Graphics();
  scene.addChild(ground, hazards, chemistry, crossings, objects, nutrients, particles, trails, fibers, bodyLayer, labels, hud);

  const textures = new Map<string, Texture>();
  const getTexture = (name: string, create: () => HTMLCanvasElement) => {
    let texture = textures.get(name);
    if (!texture) {
      texture = Texture.from(create());
      textures.set(name, texture);
    }
    return texture;
  };
  const foodTexture = getTexture("food", () => glowTexture("#a3e635", "#eaffab"));
  const dustTexture = getTexture("dust", () => glowTexture("#8bd9df"));
  const random = seeded(141);
  const dust = Array.from({ length: 105 }, (_, index) => {
    const sprite = new Sprite(dustTexture);
    sprite.anchor.set(0.5);
    setSize(sprite, 0.7 + random() ** 3 * 4);
    sprite.alpha = 0.12 + random() * 0.44;
    if (index % 5 === 0) sprite.tint = 0xa78bfa;
    particles.addChild(sprite);
    return { sprite, x: random(), y: random(), phase: random() * 7 };
  });
  const cells = new Map<number, CellView>();
  const systemReduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const food = new Map<number, Sprite>();
  const effects: Effect[] = [];
  let lastFrame: Frame | null = null;
  let previous = new Map<number, Creature>();
  const positions = new Map<number, { x: number; y: number; radius: number }>();
  let cx = 0, cy = 0, currentZoom = 1, zoom = 1, displayScale = 1;
  let drag: { id: number; x: number; y: number; moved: boolean } | null = null;
  let rendered = 0, sampleTime = performance.now();
  let previousChemistryStyle = "";
  const zoomTo = (value: number) => {
    zoom = clamp(value, 0.65, 5);
    onZoom(zoom);
  };
  const fit = () => {
    zoomTo(1);
    useWorld.getState().follow(false);
    if (lastFrame) { cx = lastFrame.width / 2; cy = lastFrame.height / 2; }
  };
  const resize = () => {
    const resolution = usePreferences.getState().quality === "economy"
      ? Math.min(window.devicePixelRatio || 1, 0.8) : Math.min(window.devicePixelRatio || 1, 1.5);
    app.renderer.resize(Math.max(1, host.clientWidth), Math.max(1, host.clientHeight), resolution);
  };
  const unsubscribe = usePreferences.subscribe((state, prior) => { if (state.quality !== prior.quality) resize(); });
  const observer = new ResizeObserver(resize);
  observer.observe(host);
  resize();

  function refresh(frame: Frame, prior: Frame | null, time: number) {
    const reset = lastFrame?.epoch !== frame.epoch;
    if (reset) {
      cx = frame.width / 2; cy = frame.height / 2;
      zoomTo(1);
      currentZoom = 1;
      for (const layer of [ground, nutrients, fibers, bodyLayer, labels])
        for (const child of layer.removeChildren()) child.destroy();
      effects.length = 0; cells.clear(); food.clear();
      crossings.clear();
      if (frame.ecosystem) {
        for (const biome of frame.ecosystem.regions) {
          const [left, top, width, height] = biome.bounds;
          const field = new Sprite(getTexture("region-" + biome.palette, () => terrainTexture(biome.palette)));
          field.position.set(left * frame.width, top * frame.height);
          field.width = width * frame.width;
          field.height = height * frame.height;
          ground.addChild(field);
          const [color] = palettes[biome.palette];
          crossings.rect(field.x, field.y, field.width, field.height).stroke({ width: 0.35, color, alpha: 0.32 });
          const label = new Text({ text: biome.name.toUpperCase(), resolution: 3, style: {
            fontFamily: "monospace", fontSize: 4, letterSpacing: 0.45, fill: color,
            stroke: { color: 0x071019, width: 0.82 },
          } });
          label.anchor.set(0.5, 0);
          label.position.set(field.x + field.width / 2, field.y + 10);
          labels.addChild(label);
        }
      } else {
        const palette = arenaPalette[frame.preset] ?? "teal";
        const field = new Sprite(getTexture("field-" + palette, () => terrainTexture(palette)));
        field.width = frame.width; field.height = frame.height;
        ground.addChild(field);
      }
    }
    const changed = lastFrame?.obstacles.length !== frame.obstacles.length || frame.obstacles.some((item, index) => {
      const prior = lastFrame?.obstacles[index];
      return prior?.x !== item.x || prior.y !== item.y || prior.radius !== item.radius;
    });
    if (reset || changed) {
      for (const child of objects.removeChildren()) child.destroy();
      frame.obstacles.forEach((obstacle, index) => {
        const variant = index % 8;
        const sprite = new Sprite(getTexture("rock-" + variant, () => obstacleTexture(variant + 72)));
        sprite.anchor.set(0.5);
        sprite.position.set(obstacle.x, obstacle.y);
        setSize(sprite, obstacle.radius * 2.85);
        objects.addChild(sprite);
      });
    }
    hazards.clear();
    for (const event of frame.ecosystem?.hazards ?? []) {
      const bounds = frame.ecosystem?.regions.find((region) => region.id === event.region)?.bounds;
      if (!bounds) continue;
      const [left, top, width, height] = bounds;
      const color = event.kind === "toxic" ? 0xc679fa : event.kind === "flood" ? 0x378bee : 0xf0ae57;
      hazards.rect(left * frame.width, top * frame.height, width * frame.width, height * frame.height)
        .fill({ color, alpha: 0.19 * event.intensity });
    }

    const active = new Set(frame.creatures.map((creature) => creature.id));
    const old = new Map(lastFrame?.creatures.map((creature) => [creature.id, creature]));
    for (const [id, view] of cells) {
      if (active.has(id)) continue;
      const expired = old.get(id);
      if (!reset && expired) effects.push({ x: expired.x, y: expired.y, color: 0xfb7185, time });
      view.body.destroy(); view.core.destroy(); view.tentacles.destroy();
      cells.delete(id);
    }
    for (const creature of frame.creatures) {
      if (cells.has(creature.id)) continue;
      const [size, speed, sensor, efficiency] = creature.traits;
      const tone = sensor * 0.75 + efficiency * 0.25;
      const palette = tone < 0.91 ? "rose" : tone < 0.97 ? "violet" : tone < 1.025 ? "teal"
        : tone < 1.085 ? "ice" : tone < 1.13 ? "green" : "gold";
      const shape = clamp(Math.floor((speed - 0.75) * 11) + Math.floor(size * 3) % 2, 0, 5);
      const signature = `${palette}-${shape}`;
      const [color, highlight] = palettes[palette];
      const body = new Sprite(getTexture(signature, () => cellImage(palette, shape * 19 + 11)));
      const core = new Sprite(getTexture("core-" + palette, () => glowTexture(highlight, "#effff9")));
      const tint = parseInt(color.slice(1), 16);
      const tentacles = new Sprite();
      tentacles.anchor.set(0.5);
      tentacles.tint = tint;
      body.anchor.set(0.5);
      core.anchor.set(0.5);
      fibers.addChild(tentacles);
      bodyLayer.addChild(body, core);
      cells.set(creature.id, { body, core, tentacles, color: tint });
      if (!reset && creature.born > 0) effects.push({ x: creature.x, y: creature.y,
        color: creature.mutated ? 0xa78bfa : 0x7ae8ee, time });
    }
    const present = new Set<number>();
    for (const [id, x, y] of frame.food) {
      present.add(id);
      if (food.has(id)) continue;
      const sprite = new Sprite(foodTexture);
      sprite.anchor.set(0.5);
      sprite.position.set(x, y);
      setSize(sprite, 3.4 + id % 5 * 0.22);
      sprite.alpha = 0.52 + id % 7 * 0.06;
      nutrients.addChild(sprite);
      food.set(id, sprite);
    }
    for (const [id, sprite] of food) {
      if (present.has(id)) continue;
      sprite.destroy();
      food.delete(id);
    }
    previous = new Map(prior?.creatures.map((creature) => [creature.id, creature]));
    lastFrame = frame;
  }

  app.ticker.add((ticker) => {
    const state = useWorld.getState();
    const frame = state.frame;
    const prefs = usePreferences.getState();
    const time = performance.now();
    rendered++;
    if (time - sampleTime >= 1000) {
      host.dataset.fps = (rendered * 1000 / (time - sampleTime)).toFixed(1);
      rendered = 0; sampleTime = time;
    }
    scene.visible = !!frame;
    if (!frame) { lastFrame = null; return; }
    const updated = frame !== lastFrame;
    if (updated) refresh(frame, state.previous, time);
    const reduced = prefs.reduced || systemReduced.matches;
    const chemistryStyle = prefs.chemical ? `${prefs.quality}:${reduced}` : "";
    if (updated || previousChemistryStyle !== chemistryStyle) {
      previousChemistryStyle = chemistryStyle;
      chemistry.clear();
      if (prefs.chemical && frame.ecosystem) {
        const { cols, rows, cells: samples } = frame.ecosystem.chemical;
        const width = frame.width / cols, height = frame.height / rows;
        for (const [index, concentration] of samples) {
          const x = index % cols * width, y = Math.floor(index / cols) * height;
          chemistry.rect(x, y, width, height)
            .fill({ color: 0xa78bfa, alpha: concentration * 0.47 });
          if (concentration >= 0.12 && prefs.quality === "high") {
            const phase = reduced ? 0.5 : (frame.metrics.simulation_seconds * 0.85 + index / 7) % 1;
            chemistry.circle(x + width / 2, y + height / 2, 2 + phase * 11).stroke({
              color: 0xc1acff, alpha: concentration * (1 - phase) * 0.85, width: 0.45,
            });
          }
        }
      }
    }
    const runningMotion = !reduced && frame.playing;
    const motionTime = frame.metrics.simulation_seconds + (runningMotion ? (time - state.receivedAt) / 1000 : 0);
    const ratio = runningMotion
      ? clamp((time - state.receivedAt) * (frame.snapshot_hz ?? 12) / 1000, 0, 1) : 1;
    const high = prefs.quality === "high";
    trails.clear(); hud.clear();
    positions.clear();

    for (const [index, mote] of dust.entries()) {
      mote.sprite.visible = high || index % 3 === 0;
      mote.sprite.position.set(
        mote.x * frame.width + Math.sin(motionTime * 0.3 + mote.phase) * 3.2,
        mote.y * frame.height + Math.cos(motionTime * 0.28 + mote.phase) * 2.5,
      );
    }
    for (const cell of frame.creatures) {
      const prior = previous.get(cell.id) ?? cell;
      const x = mix(prior.x, cell.x, ratio), y = mix(prior.y, cell.y, ratio);
      const angle = lerpAngle(prior.heading, cell.heading, ratio);
      const view = cells.get(cell.id)!;
      const radius = cell.radius * 1.17;
      const energy = clamp(cell.energy, 0, 1);
      positions.set(cell.id, { x, y, radius });
      view.body.position.set(x, y);
      view.body.rotation = angle;
      setSize(view.body, radius * 3.65);
      view.body.alpha = 0.68 + 0.32 * cell.health;
      view.core.position.set(x + Math.cos(angle) * radius * 0.17, y + Math.sin(angle) * radius * 0.17);
      setSize(view.core, radius * (1.05 + energy * 0.78));
      view.core.alpha = 0.07 + energy * 0.93;
      const [, speed, sensing] = cell.traits;
      const count = high ? 5 + Math.round((sensing - 0.75) * 5) : 3;
      const speedBand = Math.round(speed * 6);
      const phase = (Math.floor(motionTime * 12) + cell.id * 3) % 12;
      view.tentacles.texture = getTexture(`fiber-${count}-${speedBand}-${phase}`, () =>
        tentacleImage(count, speedBand / 6, phase * Math.PI / 6));
      view.tentacles.position.set(x, y);
      view.tentacles.rotation = angle;
      setSize(view.tentacles, radius * 112 / 17);
      view.tentacles.alpha = 0.53 + energy * 0.34;
      if (cell.predator || cell.infected) {
        hud.circle(x, y, radius + 0.62).stroke({
          color: cell.infected ? 0xa3e635 : 0xfb7185, width: 0.36, alpha: 0.8,
        });
      }
      if (runningMotion && high && Math.hypot(cell.x - prior.x, cell.y - prior.y) > 0.12) {
        const tailX = x - (cell.x - prior.x) * 2.6, tailY = y - (cell.y - prior.y) * 2.6;
        trails.moveTo(x, y).lineTo(tailX, tailY).stroke({ color: view.color, width: radius * 0.66, alpha: 0.11 });
      }
      if (state.selected === cell.id) {
        hud.circle(x, y, radius + 2.15).stroke({ color: 0x80f9ec, width: 0.45, alpha: 0.9 });
        if (prefs.sensors) {
          hud.circle(x, y, cell.sensor).fill({ color: 0x30e5d1, alpha: 0.035 });
          hud.circle(x, y, cell.sensor).stroke({ color: 0x30e5d1, width: 0.45, alpha: 0.48 });
        }
        if (state.following && !drag) {
          if (zoom < 2.35) zoomTo(2.35);
          const lerp = reduced ? 1 : 1 - Math.exp(-ticker.deltaMS / 95);
          cx = mix(cx, x, lerp); cy = mix(cy, y, lerp);
        }
      }
    }
    for (let index = effects.length - 1; index >= 0; index--) {
      const effect = effects[index];
      const life = (time - effect.time) / 800;
      if (life >= 1 || reduced) { effects.splice(index, 1); continue; }
      hud.circle(effect.x, effect.y, 3 + life * 11).stroke({
        color: effect.color, width: 0.55, alpha: 0.64 * (1 - life),
      });
    }
    currentZoom = mix(currentZoom, zoom, reduced ? 1 : 1 - Math.exp(-ticker.deltaMS / 62));
    displayScale = Math.min(app.screen.width / frame.width, app.screen.height / frame.height) * currentZoom;
    labels.visible = zoom < 1.9 && displayScale > 1.55;
    scene.scale.set(displayScale);
    scene.position.set(app.screen.width / 2 - cx * displayScale, app.screen.height / 2 - cy * displayScale);
  });

  const canvas = app.canvas;
  const down = (event: PointerEvent) => {
    if (event.button !== 0) return;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY, moved: false };
    canvas.setPointerCapture(event.pointerId);
  };
  const move = (event: PointerEvent) => {
    if (!drag || drag.id !== event.pointerId || !lastFrame) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    drag.x = event.clientX; drag.y = event.clientY;
    useWorld.getState().follow(false);
    cx = clamp(cx - dx / displayScale, 0, lastFrame.width);
    cy = clamp(cy - dy / displayScale, 0, lastFrame.height);
  };
  const cancel = () => { drag = null; };
  const up = (event: PointerEvent) => {
    if (!drag || event.pointerId !== drag.id) return;
    if (!drag.moved) {
      const box = canvas.getBoundingClientRect();
      const x = (event.clientX - box.left - scene.x) / displayScale;
      const y = (event.clientY - box.top - scene.y) / displayScale;
      const tool = useWorld.getState().placement;
      if (tool && lastFrame) {
        if (x >= 0 && y >= 0 && x <= lastFrame.width && y <= lastFrame.height) onPlace(tool, x, y);
        cancel();
        return;
      }
      let best: number | null = null, gap = Infinity;
      for (const [id, point] of positions) {
        const distance = Math.hypot(point.x - x, point.y - y);
        if (distance < gap && distance <= Math.max(point.radius + 1.5, 9 / displayScale)) {
          best = id; gap = distance;
        }
      }
      useWorld.getState().select(best);
    }
    cancel();
  };
  const wheel = (event: WheelEvent) => {
    event.preventDefault();
    zoomTo(zoom * Math.exp(-event.deltaY * 0.0015));
  };
  canvas.addEventListener("pointerdown", down);
  canvas.addEventListener("pointermove", move);
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("pointercancel", cancel);
  canvas.addEventListener("wheel", wheel, { passive: false });
  signal.addEventListener("abort", () => {
    unsubscribe();
    observer.disconnect();
    app.destroy(true, { children: true });
    textures.forEach((texture) => texture.destroy(true));
  }, { once: true });
  return { zoom: (factor) => zoomTo(zoom * factor), fit };
}
