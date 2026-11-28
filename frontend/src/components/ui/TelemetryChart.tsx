import { useState } from "react";
import { formatShortTime } from "../../utils/format";

export interface TelemetryPoint {
  timestamp_utc: string;
  value: number | null | undefined;
}

interface TelemetryChartProps {
  title: string;
  unit: string;
  points: TelemetryPoint[];
  accentColor?: string;
  minFloor?: number;
  maxCeil?: number;
  emptyReason?: string;
}

export function TelemetryChart({
  title,
  unit,
  points,
  accentColor = "#10B981",
  minFloor,
  maxCeil,
  emptyReason = "No numeric samples recorded yet.",
}: TelemetryChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const ordered = [...points].reverse();
  const validPoints = ordered
    .map((pt, idx) => ({ ...pt, idx }))
    .filter((pt): pt is TelemetryPoint & { idx: number; value: number } =>
      typeof pt.value === "number" && !Number.isNaN(pt.value),
    );

  if (validPoints.length === 0) {
    return (
      <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
        <div className="mb-3 flex items-center justify-between">
          <span className="text-xs font-medium text-zinc-300">{title}</span>
          <span className="font-mono text-xs tabular-nums text-zinc-500">N/A</span>
        </div>
        <div className="flex h-36 items-center justify-center rounded-xl border border-dashed border-white/[0.07] px-4 text-center text-xs text-zinc-500">
          {emptyReason}
        </div>
      </div>
    );
  }

  const rawMin = Math.min(...validPoints.map((p) => p.value));
  const rawMax = Math.max(...validPoints.map((p) => p.value));
  const yMin = minFloor !== undefined ? Math.min(minFloor, rawMin) : rawMin;
  const yMax = maxCeil !== undefined ? Math.max(maxCeil, rawMax) : rawMax;
  const span = yMax - yMin || 1;

  const width = 420;
  const height = 140;
  const padX = 12;
  const padY = 14;
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;

  const totalSlots = Math.max(ordered.length - 1, 1);
  const coords = validPoints.map((pt) => {
    const x = padX + (pt.idx / totalSlots) * plotW;
    const y = padY + plotH - ((pt.value - yMin) / span) * plotH;
    return { ...pt, x, y };
  });

  // Build segments separated if there are null gaps in between
  const segments: Array<typeof coords> = [];
  let currentSeg: typeof coords = [];
  for (let i = 0; i < coords.length; i += 1) {
    const pt = coords[i];
    if (i > 0 && pt.idx - coords[i - 1].idx > 1) {
      if (currentSeg.length > 0) segments.push(currentSeg);
      currentSeg = [pt];
    } else {
      currentSeg.push(pt);
    }
  }
  if (currentSeg.length > 0) segments.push(currentSeg);

  const latest = validPoints[validPoints.length - 1];
  const inspected = hoverIdx !== null ? coords[hoverIdx] : coords[coords.length - 1];

  return (
    <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-xs font-medium text-zinc-300">{title}</span>
        <div className="flex items-baseline gap-2 font-mono tabular-nums">
          <span className="text-sm font-semibold text-zinc-100">
            {inspected.value.toFixed(1)}
            {unit}
          </span>
          <span className="text-[11px] text-zinc-500">
            {formatShortTime(inspected.timestamp_utc)}
          </span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-36 w-full overflow-visible"
        role="img"
        aria-label={`${title} history chart`}
      >
        {/* Horizontal reference lines */}
        {[0, 0.5, 1].map((t) => {
          const y = padY + t * plotH;
          return (
            <line
              key={t}
              x1={padX}
              x2={width - padX}
              y1={y}
              y2={y}
              stroke="rgba(255,255,255,0.06)"
              strokeDasharray="3 3"
            />
          );
        })}

        {/* Plot line segments without interpolating across missing samples */}
        {segments.map((seg, segIdx) => {
          if (seg.length === 1) return null;
          const d = seg
            .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
            .join(" ");
          return (
            <path
              key={segIdx}
              d={d}
              fill="none"
              stroke={accentColor}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          );
        })}

        {/* Data points */}
        {coords.map((pt, i) => {
          const isSelected = hoverIdx === i || (hoverIdx === null && pt.idx === latest.idx);
          return (
            <g key={`${pt.timestamp_utc}-${pt.idx}`}>
              <circle
                cx={pt.x}
                cy={pt.y}
                r={isSelected ? 4 : 2.5}
                fill={isSelected ? accentColor : "#09090B"}
                stroke={accentColor}
                strokeWidth={1.5}
                className="cursor-pointer transition-all"
                onMouseEnter={() => setHoverIdx(i)}
                onMouseLeave={() => setHoverIdx(null)}
              />
            </g>
          );
        })}
      </svg>

      <div className="mt-1 flex items-center justify-between font-mono text-[10px] tabular-nums text-zinc-500">
        <span>
          Min {rawMin.toFixed(1)}
          {unit}
        </span>
        <span>{validPoints.length} samples</span>
        <span>
          Max {rawMax.toFixed(1)}
          {unit}
        </span>
      </div>
    </div>
  );
}
