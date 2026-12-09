export function percent(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${Math.round(value * 100)}%`;
}

export function confidenceLabel(level: string): string {
  if (level === "solid") return "Solid sample";
  if (level === "limited") return "Limited sample";
  return "Thin sample";
}

export function titleCase(value: string | null | undefined): string {
  if (!value) return "—";
  return value
    .split(/[-\s]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function toCanvas(nx: number, ny: number, width: number, height: number): { x: number; y: number } {
  return { x: nx * width, y: (1 - ny) * height };
}
