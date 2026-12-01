import { haze, palettes, seeded } from "./specimen";

export function terrainTexture(palette: string) {
  const canvas = document.createElement("canvas");
  const w = canvas.width = 1152, h = canvas.height = 675;
  const ctx = canvas.getContext("2d")!;
  const [color, , shadow] = palettes[palette] ?? palettes.teal;
  const biomeIndex = Object.keys(palettes).indexOf(palette);
  const random = seeded(8148 + biomeIndex * 709);
  ctx.fillStyle = "#070e19";
  ctx.fillRect(0, 0, w, h);
  haze(ctx, w * 0.49, h * 0.56, h * 0.89, shadow + "ba");
  haze(ctx, w * 0.2, h * 0.84, h * 0.70, color + "37");
  haze(ctx, w * 0.86, h * 0.17, h * 0.70, shadow + "da");

  for (let i = 0; i < 220; i++) {
    const x = random() * w, y = random() * h;
    const a = 7 + Math.floor(random() * 15);
    haze(ctx, x, y, 14 + random() * 88, color + a.toString(16).padStart(2, "0"));
  }
  for (let i = 0; i < 3200; i++) {
    const x = random() * w, y = random() * h, size = 0.25 + random() ** 4 * 1.6;
    ctx.fillStyle = i % 31 === 0 ? "#c0b5ed67" : "#85b4c638";
    ctx.fillRect(x, y, size, size);
  }
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#87ced31a";
  for (let x = 0; x <= w; x += 48) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
  }
  for (let y = 0; y <= h; y += 48) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }
  for (let i = 0; i < 22; i++) {
    const x = random() * w, y = random() * h;
    const r = 10 + random() * 72;
    ctx.beginPath();
    ctx.ellipse(x, y, r, r * 0.58, random() * 7, 0, Math.PI * 2);
    ctx.strokeStyle = i % 4 === 0 ? "#80b9bc2e" : "#6b8fb51f";
    ctx.stroke();
  }
  return canvas;
}

export function glowTexture(color: string, center = "#e8fff0") {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const ctx = canvas.getContext("2d")!;
  const gradient = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  gradient.addColorStop(0, center);
  gradient.addColorStop(0.16, color);
  gradient.addColorStop(0.38, color + "65");
  gradient.addColorStop(1, "#0000");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 64, 64);
  return canvas;
}

export function obstacleTexture(seed: number) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 180;
  const ctx = canvas.getContext("2d")!;
  const random = seeded(seed);
  haze(ctx, 90, 90, 89, "#319e9b62");
  ctx.beginPath();
  for (let i = 0; i <= 120; i++) {
    const a = i * Math.PI / 60;
    const r = 63 + 2 * Math.sin(a * 6) + 2 * Math.cos(a * 8);
    const x = 90 + Math.cos(a) * r, y = 90 + Math.sin(a) * r;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
  const fill = ctx.createRadialGradient(65, 58, 5, 90, 90, 85);
  fill.addColorStop(0, "#354b62");
  fill.addColorStop(0.7, "#111e2c");
  fill.addColorStop(1, "#0b151d");
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.strokeStyle = "#70cfba65";
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.clip();
  for (let i = 0; i < 410; i++) {
    const x = 24 + random() * 132, y = 24 + random() * 132;
    ctx.fillStyle = i % 29 === 0 ? "#7cad9f85" : "#53718b44";
    ctx.fillRect(x, y, 0.5 + random() * 2, 0.5 + random() * 2);
  }
  return canvas;
}
