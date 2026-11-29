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
      badge: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
      dot: "bg-emerald-400",
      text: "text-emerald-400",
      ring: "ring-emerald-500/20",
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
      badge: "bg-amber-500/10 text-amber-300 border-amber-500/25",
      dot: "bg-amber-400",
      text: "text-amber-400",
      ring: "ring-amber-500/20",
    };
  }
  if (s === "CRITICAL" || s === "ERROR" || s === "ACTIVE" || s === "OFFLINE" || s === "DISCONNECTED") {
    return {
      badge: "bg-rose-500/10 text-rose-300 border-rose-500/25",
      dot: "bg-rose-400",
      text: "text-rose-400",
      ring: "ring-rose-500/20",
    };
  }
  return {
    badge: "bg-zinc-500/10 text-zinc-300 border-zinc-500/25",
    dot: "bg-zinc-400",
    text: "text-zinc-400",
    ring: "ring-zinc-500/20",
  };
}
