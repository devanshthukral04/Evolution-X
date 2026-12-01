"use client";
import { useEffect, useRef } from "react";
import { cellImage, haze, palettes, seeded } from "@/renderer/specimen";
import { usePreferences } from "@/store/world";

export function SpecimenArt({ palette = "teal", seed = 12, hero = false }: {
  palette?: string; seed?: number; hero?: boolean;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const reduced = usePreferences((state) => state.reduced);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const w = canvas.width = hero ? 880 : 360;
    const h = canvas.height = hero ? 490 : 144;
    const [color, highlight, shadow] = palettes[palette] ?? palettes.teal;
    const background = document.createElement("canvas");
    background.width = w;
    background.height = h;
    const layer = background.getContext("2d")!;
    const cx = w * (hero ? 0.59 : 0.58), cy = h * 0.47;
    haze(layer, cx, cy, h * 0.91, shadow + "f5");
    haze(layer, w * 0.85, h * 0.8, h * 0.56, color + "23");
    if (hero) {
      layer.strokeStyle = "#3bb8bc15";
      layer.lineWidth = 1;
      for (let x = 0; x < w; x += 31) {
        layer.beginPath(); layer.moveTo(x, 0); layer.lineTo(x, h); layer.stroke();
      }
      for (let y = 0; y < h; y += 31) {
        layer.beginPath(); layer.moveTo(0, y); layer.lineTo(w, y); layer.stroke();
      }
      for (const factor of [0.33, 0.41, 0.49]) {
        layer.beginPath();
        layer.ellipse(cx, cy, h * factor, h * factor * 0.84, -0.45, 0, Math.PI * 2);
        layer.strokeStyle = color + (factor === 0.41 ? "45" : "25");
        layer.stroke();
      }
    }
    const random = seeded(seed);
    const particles = Array.from({ length: hero ? 190 : 100 }, () => ({
      x: random() * w, y: random() * h, size: (0.4 + random() ** 3 * 2.2),
      alpha: Math.round(12 + random() * 125).toString(16).padStart(2, "0"),
    }));
    const image = cellImage(palette, seed, true);
    const neighbors = [
      { x: 0.79, y: 0.23, r: 0.32, a: 0.3, art: cellImage("violet", seed + 1) },
      { x: 0.34, y: 0.76, r: 0.22, a: 0.45, art: cellImage("teal", seed + 3) },
      { x: 0.88, y: 0.74, r: 0.27, a: 0.22, art: cellImage("ice", seed + 5) },
    ];
    const still = reduced || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let last = -100;
    function draw(now: number) {
      if (now - last < 33) {
        frame = requestAnimationFrame(draw);
        return;
      }
      last = now;
      const t = still ? 0 : now / 1000;
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(background, 0, 0);
      for (const p of particles) {
        ctx.beginPath();
        ctx.arc(p.x + Math.sin(t * 0.22 + p.y) * 4, p.y + Math.cos(t * 0.3 + p.x) * 3, p.size, 0, 7);
        ctx.fillStyle = highlight + p.alpha;
        ctx.fill();
      }
      for (const n of neighbors) {
        ctx.globalAlpha = n.a;
        const size = h * n.r;
        ctx.drawImage(n.art, n.x * w - size / 2, n.y * h - size / 2 + Math.sin(t + n.y) * 6, size, size);
      }
      ctx.globalAlpha = 1;
      const size = h * (hero ? 1.27 : 1.62);
      ctx.save();
      ctx.translate(cx, cy + Math.sin(t * 0.65) * 6);
      ctx.rotate(-0.36 + Math.sin(t * 0.42) * 0.065);
      const r = size * 0.29;
      ctx.lineCap = "round";
      for (let i = 0; i < (hero ? 39 : 18); i++) {
        const a = (i / (hero ? 39 : 18)) * Math.PI * 2;
        const x = Math.cos(a), y = Math.sin(a) * 0.76;
        const flow = Math.sin(3 * a + t * 1.7) * 0.16;
        const reach = 1.13 + 0.22 * Math.sin(i * 9.16) ** 2;
        ctx.beginPath();
        ctx.moveTo(x * r * 0.83, y * r * 0.83);
        ctx.bezierCurveTo(
          x * r * 1.18, (y + flow) * r,
          (x - flow / 2) * r * 1.1, y * r * 1.3,
          (x + flow / 2) * r * reach, y * r * reach,
        );
        ctx.lineWidth = hero ? 1.7 : 0.95;
        ctx.strokeStyle = i % 4 === 0 ? "#bca6ffab" : color + "83";
        ctx.shadowBlur = hero ? 6 : 3;
        ctx.shadowColor = color;
        ctx.stroke();
      }
      ctx.shadowBlur = 0;
      ctx.drawImage(image, -size / 2, -size / 2, size, size);
      ctx.restore();
      if (hero && !still) frame = requestAnimationFrame(draw);
    }
    draw(0);
    return () => cancelAnimationFrame(frame);
  }, [palette, seed, hero, reduced]);
  return <canvas className={hero ? "hero-art" : "preset-art"} aria-hidden="true" ref={ref} />;
}
