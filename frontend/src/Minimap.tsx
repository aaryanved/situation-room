import { useEffect, useRef } from "react";
import { toCanvas } from "./format";
import type { Diagram, Layers, Point } from "./types";

interface Props {
  diagram: Diagram | null;
  points: Point[];
  clusters: { nx: number; ny: number }[];
  layers: Layers;
  weak: boolean;
  roundId: string | null;
}

const US = "#b86a12";
const THEM = "#3e6674";
const PLANT = "#1c1915";
const UTILITY = "#1f6b45";

export function Minimap({ diagram, points, clusters, layers, weak, roundId }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const parent = canvas.parentElement;
    if (!parent) return;
    const width = parent.clientWidth;
    const height = Math.max(320, Math.min(width, 640));
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.floor(width * ratio);
    canvas.height = Math.floor(height * ratio);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    draw(ctx, width, height, diagram, points, clusters, layers, weak, roundId);
  }, [diagram, points, clusters, layers, weak, roundId]);

  return (
    <div className={`pitch ${weak ? "is-weak" : ""}`}>
      <canvas ref={canvasRef} role="img" aria-label="Minimap of similar rounds" />
    </div>
  );
}

function draw(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  diagram: Diagram | null,
  points: Point[],
  clusters: { nx: number; ny: number }[],
  layers: Layers,
  weak: boolean,
  roundId: string | null,
) {
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#f7f3ea";
  ctx.fillRect(0, 0, width, height);

  if (diagram?.aligned) {
    ctx.strokeStyle = "#cfc6b6";
    ctx.lineWidth = 1.5;
    for (const line of diagram.lines) {
      const a = toCanvas(line.x1, line.y1, width, height);
      const b = toCanvas(line.x2, line.y2, width, height);
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
    }
    for (const region of diagram.regions) {
      const origin = toCanvas(region.x, region.y + region.h, width, height);
      ctx.fillStyle = region.name === "Mid" ? "rgba(62, 102, 116, 0.08)" : "rgba(184, 106, 18, 0.07)";
      ctx.strokeStyle = "#b7ad9e";
      ctx.strokeRect(origin.x, origin.y, region.w * width, region.h * height);
      ctx.fillRect(origin.x, origin.y, region.w * width, region.h * height);
      ctx.fillStyle = "#6f675c";
      ctx.font = "600 13px 'Avenir Next', 'Segoe UI', sans-serif";
      ctx.fillText(region.name, origin.x + 8, origin.y + 18);
    }
  } else {
    ctx.strokeStyle = "#d9d1c3";
    ctx.strokeRect(12, 12, width - 24, height - 24);
    ctx.fillStyle = "#6f675c";
    ctx.font = "13px 'Avenir Next', 'Segoe UI', sans-serif";
    ctx.fillText("Normalised feed coordinates", 20, 32);
  }

  const visible = roundId ? points.filter((point) => point.round_id === roundId) : points;
  const alpha = weak ? 0.45 : 1;
  ctx.save();
  ctx.globalAlpha = alpha;

  if (layers.aim) {
    ctx.lineWidth = 1.25;
    for (const point of visible.filter((item) => item.kind === "ability" && item.aim_dx != null && item.aim_dy != null)) {
      if (point.relation === "us" && !layers.ourUtility) continue;
      if (point.relation === "them" && !layers.theirUtility) continue;
      const from = toCanvas(point.nx, point.ny, width, height);
      const dx = (point.aim_dx ?? 0) * width;
      const dy = -(point.aim_dy ?? 0) * height;
      const mag = Math.hypot(dx, dy) || 1;
      ctx.strokeStyle = point.relation === "us" ? UTILITY : THEM;
      ctx.beginPath();
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(from.x + (dx / mag) * 18, from.y + (dy / mag) * 18);
      ctx.stroke();
    }
  }

  for (const point of visible) {
    if (!showPoint(point, layers)) continue;
    const at = toCanvas(point.nx, point.ny, width, height);
    if (point.kind === "plant") {
      ctx.fillStyle = PLANT;
      ctx.fillRect(at.x - 4, at.y - 4, 8, 8);
      continue;
    }
    if (point.kind === "ability") {
      ctx.fillStyle = point.relation === "us" ? UTILITY : THEM;
      ctx.beginPath();
      ctx.arc(at.x, at.y, 3.5, 0, Math.PI * 2);
      ctx.fill();
      continue;
    }
    const operator = layers.operator && (point.weapon || "").toLowerCase() === "operator" && point.relation === "us";
    ctx.fillStyle = point.relation === "us" ? US : THEM;
    if (operator) {
      ctx.save();
      ctx.translate(at.x, at.y);
      ctx.rotate(Math.PI / 4);
      ctx.fillRect(-4.5, -4.5, 9, 9);
      ctx.restore();
    } else {
      ctx.beginPath();
      ctx.arc(at.x, at.y, point.relation === "us" ? 4.5 : 3.5, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  if (layers.ourDeaths) {
    ctx.strokeStyle = US;
    ctx.lineWidth = 1.5;
    for (const point of visible) {
      if (point.kind !== "kill" || point.victim_nx == null || point.victim_ny == null) continue;
      if (point.relation === "us") continue;
      const at = toCanvas(point.victim_nx, point.victim_ny, width, height);
      ctx.beginPath();
      ctx.moveTo(at.x - 4, at.y - 4);
      ctx.lineTo(at.x + 4, at.y + 4);
      ctx.moveTo(at.x + 4, at.y - 4);
      ctx.lineTo(at.x - 4, at.y + 4);
      ctx.stroke();
    }
  }
  ctx.restore();

  if (!weak && !roundId) {
    ctx.strokeStyle = "#1c1915";
    ctx.lineWidth = 1.25;
    for (const cluster of clusters) {
      const at = toCanvas(cluster.nx, cluster.ny, width, height);
      ctx.beginPath();
      ctx.arc(at.x, at.y, 11, 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  if (weak) {
    ctx.fillStyle = "rgba(28, 25, 21, 0.28)";
    ctx.fillRect(0, 0, width, height);
  }
}

function showPoint(point: Point, layers: Layers): boolean {
  if (point.kind === "plant") return layers.plants;
  if (point.kind === "ability") {
    return point.relation === "us" ? layers.ourUtility : layers.theirUtility;
  }
  if (point.kind === "kill") {
    return point.relation === "us" ? layers.ourKills : layers.theirKills;
  }
  return false;
}
