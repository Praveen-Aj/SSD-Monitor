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
  accentColor = "#1ed085",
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
      <div className="rounded-[6px] border border-[#e6ebf1] bg-white p-4">
        <div className="mb-3 flex items-center justify-between">
          <span className="text-xs font-semibold text-[#15283c]">{title}</span>
          <span className="font-mono text-xs tabular-nums text-[#58718a]">N/A</span>
        </div>
        <div className="flex h-36 items-center justify-center rounded-[4px] border border-dashed border-slate-200 bg-slate-50 px-4 text-center text-xs text-[#58718a]">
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
    <div className="rounded-[6px] border border-[#e6ebf1] bg-white p-4">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-xs font-semibold text-[#15283c]">{title}</span>
        <div className="flex items-baseline gap-2 font-mono tabular-nums">
          <span className="text-sm font-bold text-[#15283c]">
            {inspected.value.toFixed(1)}
            {unit}
          </span>
          <span className="text-[11px] text-[#58718a]">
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
        {[0, 0.5, 1].map((t) => {
          const y = padY + t * plotH;
          return (
            <line
              key={t}
              x1={padX}
              x2={width - padX}
              y1={y}
              y2={y}
              stroke="#e2e8f0"
              strokeDasharray="3 3"
            />
          );
        })}

        {segments.map((seg, segIdx) => {
          if (seg.length === 1) return null;
          const d = seg
            .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
            .join(" ");
          const areaD = `${d} L ${seg[seg.length - 1].x.toFixed(1)} ${(padY + plotH).toFixed(1)} L ${seg[0].x.toFixed(1)} ${(padY + plotH).toFixed(1)} Z`;
          return (
            <g key={segIdx}>
              <path d={areaD} fill={accentColor} fillOpacity={0.12} />
              <path
                d={d}
                fill="none"
                stroke={accentColor}
                strokeWidth={2.5}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </g>
          );
        })}

        {coords.map((pt, i) => {
          const isSelected = hoverIdx === i || (hoverIdx === null && pt.idx === latest.idx);
          return (
            <g key={`${pt.timestamp_utc}-${pt.idx}`}>
              <circle
                cx={pt.x}
                cy={pt.y}
                r={isSelected ? 4.5 : 2.5}
                fill={isSelected ? accentColor : "#ffffff"}
                stroke={accentColor}
                strokeWidth={isSelected ? 2 : 1.5}
              />
              <circle
                cx={pt.x}
                cy={pt.y}
                r={10}
                fill="transparent"
                className="cursor-pointer"
                onMouseEnter={() => setHoverIdx(i)}
                onMouseLeave={() => setHoverIdx(null)}
              />
            </g>
          );
        })}
      </svg>

      <div className="mt-2 flex items-center justify-between text-[11px] font-mono tabular-nums text-[#58718a]">
        <span>
          Min {yMin.toFixed(1)}
          {unit}
        </span>
        <span>{validPoints.length} samples</span>
        <span>
          Max {yMax.toFixed(1)}
          {unit}
        </span>
      </div>
    </div>
  );
}
