export const palettes: Record<string, [string, string, string]> = {
  teal: ["#30e5d1", "#5de9fc", "#123b44"],
  gold: ["#e9ad64", "#f8d679", "#41251e"],
  rose: ["#fb7185", "#eea09a", "#421c36"],
  violet: ["#a78bfa", "#d4a8fc", "#2b1c4e"],
  ice: ["#69a5fa", "#a5d8ff", "#17274c"],
  green: ["#8ee4a2", "#c2f38a", "#17463c"],
};

export function seeded(seed: number) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

export function haze(ctx: CanvasRenderingContext2D, x: number, y: number, radius: number, color: string) {
  const glow = ctx.createRadialGradient(x, y, 0, x, y, radius);
  glow.addColorStop(0, color);
  glow.addColorStop(1, "#0000");
  ctx.fillStyle = glow;
  ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
}

export function drawCell(ctx: CanvasRenderingContext2D, radius: number, palette: string, seed: number, fine = false) {
  const [color, highlight, shadow] = palettes[palette] ?? palettes.teal;
  const random = seeded(seed);
  const warp = random() * 7;
  const outline = (scale: number) => {
    ctx.beginPath();
    for (let i = 0; i <= 120; i++) {
      const a = (i / 120) * Math.PI * 2;
      const bend = 1 + 0.08 * Math.cos(a * 3 + warp) + 0.035 * Math.sin(a * 7 + warp)
        + 0.023 * Math.sin(a * 11);
      const r = radius * scale * bend;
      const x = Math.cos(a) * r, y = Math.sin(a) * r * (0.69 + (seed % 5) * 0.041);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.closePath();
  };
  haze(ctx, 0, 0, radius * 1.7, color + "55");
  const membrane = ctx.createLinearGradient(-radius, -radius, radius, radius);
  membrane.addColorStop(0, color + "72");
  membrane.addColorStop(0.45, shadow + "bf");
  membrane.addColorStop(1, highlight + "29");
  outline(1);
  ctx.fillStyle = membrane;
  ctx.fill();

  ctx.save();
  outline(0.96);
  ctx.clip();
  for (let i = 0; i < (fine ? 245 : 60); i++) {
    const a = random() * Math.PI * 2;
    const r = Math.sqrt(random()) * radius * 0.98;
    const x = Math.cos(a) * r, y = Math.sin(a) * r;
    ctx.fillStyle = i % 5 === 0 ? highlight + "b0" : color + "43";
    const s = (0.004 + random() * 0.014) * radius;
    ctx.beginPath();
    ctx.arc(x, y, s, 0, Math.PI * 2);
    ctx.fill();
  }
  if (fine) {
    for (let i = 0; i < 22; i++) {
      const a = random() * Math.PI * 2, r = (0.25 + random() * 0.56) * radius;
      ctx.save();
      ctx.translate(Math.cos(a) * r, Math.sin(a) * r * 0.72);
      ctx.rotate(a + random() * 3);
      ctx.beginPath();
      ctx.ellipse(0, 0, radius * (0.025 + random() * 0.095), radius * 0.032, 0, 0, Math.PI * 2);
      ctx.fillStyle = i % 4 === 0 ? "#c49df72f" : color + "24";
      ctx.fill();
      ctx.strokeStyle = i % 4 === 0 ? "#ddb6f98c" : color + "78";
      ctx.lineWidth = radius * 0.008;
      ctx.stroke();
      ctx.restore();
    }
  }
  haze(ctx, radius * 0.12, radius * -0.06, radius * 0.72, color + (fine ? "dd" : "64"));
  ctx.restore();

  const rim = ctx.createLinearGradient(-radius, -radius, radius, radius);
  rim.addColorStop(0, "#e1fff1");
  rim.addColorStop(0.3, color);
  rim.addColorStop(0.71, color + "58");
  rim.addColorStop(1, highlight + "c0");
  outline(1);
  ctx.strokeStyle = rim;
  ctx.lineWidth = radius * (fine ? 0.017 : 0.033);
  ctx.shadowColor = color;
  ctx.shadowBlur = radius * 0.08;
  ctx.stroke();
  ctx.shadowBlur = 0;
  outline(0.91);
  ctx.strokeStyle = color + "67";
  ctx.lineWidth = radius * 0.008;
  ctx.stroke();
  if (fine) {
    ctx.beginPath();
    ctx.ellipse(radius * 0.12, -radius * 0.06, radius * 0.28, radius * 0.21, 0.34, 0, Math.PI * 2);
    ctx.strokeStyle = highlight + "86";
    ctx.stroke();
    ctx.beginPath();
    ctx.ellipse(radius * 0.12, -radius * 0.06, radius * 0.24, radius * 0.17, 0.34, 0, Math.PI * 2);
    ctx.fillStyle = shadow + "df";
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.stroke();
    haze(ctx, radius * 0.15, -radius * 0.08, radius * 0.25, highlight + "cb");
  }
}

export function cellImage(palette: string, seed: number, fine = false) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = fine ? 480 : 112;
  const ctx = canvas.getContext("2d")!;
  ctx.translate(canvas.width / 2, canvas.height / 2);
  drawCell(ctx, canvas.width * 0.29, palette, seed, fine);
  return canvas;
}

export function tentacleImage(count: number, speed: number, phase: number) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 112;
  const ctx = canvas.getContext("2d")!;
  ctx.translate(56, 56);
  const radius = 17;
  const length = radius * (0.8 + speed * 0.7);
  ctx.lineCap = "round";
  for (let index = 0; index < count; index++) {
    const fan = index / (count - 1) - 0.5;
    const angle = Math.PI + fan * 2.85;
    const dx = Math.cos(angle), dy = Math.sin(angle);
    const wave = Math.sin(phase + index * 0.88) * radius * 0.29;
    const tip = Math.sin(phase + index * 0.88 + 1.35) * radius * 0.32;
    const reach = length * (1.28 - Math.abs(fan) * 0.65);
    const x = dx * (radius * 0.54 + reach) - dy * wave * 0.68;
    const y = dy * (radius * 0.54 + reach) + dx * wave * 0.68;
    const fading = ctx.createLinearGradient(dx * radius * 0.52, dy * radius * 0.52, x, y);
    fading.addColorStop(0, "#ffffff36");
    fading.addColorStop(0.38, "#ffffffd4");
    fading.addColorStop(1, "#ffffff69");
    ctx.beginPath();
    ctx.moveTo(dx * radius * 0.52, dy * radius * 0.52);
    ctx.bezierCurveTo(
      dx * reach * 0.66 - dy * wave, dy * reach * 0.66 + dx * wave,
      dx * reach - dy * tip, dy * reach + dx * tip, x, y,
    );
    ctx.strokeStyle = fading;
    ctx.lineWidth = 1.9;
    ctx.stroke();
  }
  return canvas;
}
