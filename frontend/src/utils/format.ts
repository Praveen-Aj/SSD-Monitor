export function formatBytes(bytes: number | null | undefined, precision = 1): string {
  if (bytes === null || bytes === undefined || Number.isNaN(bytes)) {
    return "N/A";
  }
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let value = Math.abs(bytes);
  let unitIdx = 0;
  while (value >= 1024 && unitIdx < units.length - 1) {
    value /= 1024;
    unitIdx += 1;
  }
  const sign = bytes < 0 ? "-" : "";
  return `${sign}${value.toFixed(precision)} ${units[unitIdx]}`;
}

function parseTimestamp(raw: string | null | undefined): Date | null {
  if (!raw) return null;
  const wmiMatch = /^\/Date\((-?\d+)(?:[+-]\d{4})?\)\/$/.exec(raw.trim());
  if (wmiMatch) {
    const ms = Number(wmiMatch[1]);
    return Number.isNaN(ms) ? null : new Date(ms);
  }
  const date = new Date(raw);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatUtcToLocal(utcIso: string | null | undefined): string {
  if (!utcIso) return "N/A";
  const date = parseTimestamp(utcIso);
  if (!date) return utcIso;
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function formatShortTime(utcIso: string | null | undefined): string {
  if (!utcIso) return "--:--:--";
  const date = parseTimestamp(utcIso);
  if (!date) return utcIso;
  return date.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function formatMetric(
  value: number | null | undefined,
  suffix = "",
  decimals = 0,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "N/A";
  }
  return `${value.toFixed(decimals)}${suffix}`;
}

export function getStatusTone(status: string | null | undefined): {
  badge: string;
  dot: string;
  text: string;
  ring: string;
} {
  const s = (status ?? "UNKNOWN").toUpperCase();
  if (s === "HEALTHY" || s === "ONLINE" || s === "OK" || s === "CONFIRMED" || s === "RESOLVED") {
    return {
      badge: "bg-emerald-50 text-emerald-700 border-emerald-200",
      dot: "bg-[#1ed085]",
      text: "text-emerald-700",
      ring: "ring-emerald-200",
    };
  }
  if (
    s === "GOOD WITH WARNINGS" ||
    s === "DEGRADED" ||
    s === "WARNING" ||
    s === "ACKNOWLEDGED" ||
    s.includes("POSSIBLE")
  ) {
    return {
      badge: "bg-amber-50 text-amber-800 border-amber-200",
      dot: "bg-[#ff9800]",
      text: "text-amber-800",
      ring: "ring-amber-200",
    };
  }
  if (s === "CRITICAL" || s === "ERROR" || s === "ACTIVE" || s === "OFFLINE" || s === "DISCONNECTED") {
    return {
      badge: "bg-rose-50 text-rose-700 border-rose-200",
      dot: "bg-[#ff5722]",
      text: "text-rose-700",
      ring: "ring-rose-200",
    };
  }
  return {
    badge: "bg-slate-100 text-slate-700 border-slate-200",
    dot: "bg-slate-400",
    text: "text-slate-600",
    ring: "ring-slate-200",
  };
}
