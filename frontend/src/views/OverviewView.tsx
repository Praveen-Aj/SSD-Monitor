import { useState } from "react";
import {
  ArrowUpRight,
  ArrowsClockwise,
  BellRinging,
  CheckCircle,
  FileText,
  HardDrive,
  Plus,
  Pulse,
  ShieldCheck,
  ThermometerSimple,
  Usb,
  WarningCircle,
} from "@phosphor-icons/react";
import { apiClient } from "../api/client";
import type {
  AlertItem,
  DriveDevice,
  DriveHealthReport,
  VolumeInfo,
  WorkerStatus,
} from "../types/api";
import {
  formatBytes,
  formatMetric,
  formatShortTime,
  formatUtcToLocal,
} from "../utils/format";
import { getDriveDisplayName, getHumanHealthVerdict } from "../utils/plainEnglish";
import { BezelCard } from "../components/ui/BezelCard";
import { HapticButton } from "../components/ui/HapticButton";
import {
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "../components/ui/StatePrimitives";

interface OverviewViewProps {
  drives: DriveDevice[];
  volumes: VolumeInfo[];
  healthMap: Record<string, DriveHealthReport>;
  workers: WorkerStatus[];
  alerts: AlertItem[];
  loading: boolean;
  error: string | null;
  onRefresh: () => Promise<void>;
  onSelectDrive: (hardwareUid: string) => void;
  onOpenAlerts: () => void;
}

function getDriveLetter(drive: DriveDevice, volumes: VolumeInfo[]): string {
  if (drive.drive_letter) return drive.drive_letter.replace(":", "");
  const vol = volumes.find((v) => v.hardware_uid === drive.hardware_uid && v.drive_letter);
  return vol?.drive_letter?.replace(":", "") ?? "?";
}

function getPrimaryVolume(drive: DriveDevice, volumes: VolumeInfo[]): VolumeInfo | undefined {
  return (
    drive.volumes?.[0] ??
    volumes.find((v) => v.hardware_uid === drive.hardware_uid)
  );
}

function getPlutoHeaderColor(status: string): string {
  const s = status.toUpperCase();
  if (s === "CRITICAL" || s === "ERROR" || s === "ACTION NEEDED") return "bg-[#ff5722]";
  if (s.includes("WARN") || s === "DEGRADED") return "bg-[#ff9800]";
  if (s === "HEALTHY" || s === "ONLINE" || s === "OK") return "bg-[#1ed085]";
  if (s === "DISCONNECTED" || s === "OFFLINE") return "bg-slate-600";
  return "bg-[#2196f3]";
}

function getBarColor(usedPct: number | null, status: string): string {
  const s = status.toUpperCase();
  if (s === "CRITICAL" || (usedPct !== null && usedPct >= 90)) return "bg-[#ff5722]";
  if (s.includes("WARN") || (usedPct !== null && usedPct >= 80)) return "bg-[#ff9800]";
  return "bg-[#1ed085]";
}

export function OverviewView({
  drives,
  volumes,
  healthMap,
  workers,
  alerts,
  loading,
  error,
  onRefresh,
  onSelectDrive,
  onOpenAlerts,
}: OverviewViewProps) {
  const [discovering, setDiscovering] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [showWorkers, setShowWorkers] = useState(false);
  const [actionNotice, setActionNotice] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const handleTriggerDiscovery = async () => {
    setDiscovering(true);
    setActionNotice(null);
    try {
      await apiClient.triggerDiscovery();
      await onRefresh();
      setActionNotice({
        kind: "success",
        text: "Hardware discovery and telemetry poll completed.",
      });
    } catch (err) {
      setActionNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to run discovery.",
      });
    } finally {
      setDiscovering(false);
    }
  };

  const handleQuickExport = async () => {
    setExporting(true);
    setActionNotice(null);
    try {
      await apiClient.generateReport("both");
      setActionNotice({
        kind: "success",
        text: "Daily CSV & HTML health report saved in reports/.",
      });
    } catch (err) {
      setActionNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to generate report.",
      });
    } finally {
      setExporting(false);
    }
  };

  const activeAlerts = alerts.filter((a) => a.status.toUpperCase() === "ACTIVE");
  const healthyDrivesCount = drives.filter((d) => {
    const rep = healthMap[d.hardware_uid] ?? d.health;
    const st = (rep?.overall_status ?? "").toUpperCase();
    return st === "HEALTHY" || st === "OK";
  }).length;
  const runningWorkers = workers.filter((w) => w.running).length;
  const latestPoll = workers
    .map((w) => w.last_success_utc)
    .filter((v): v is string => Boolean(v))
    .sort()
    .pop();

  const sortedDrives = [...drives].sort((a, b) => {
    const rank = (d: DriveDevice) => {
      const rep = healthMap[d.hardware_uid] ?? d.health;
      const st = (rep?.overall_status ?? "UNKNOWN").toUpperCase();
      if (st === "CRITICAL" || st === "ERROR") return 0;
      if (st.includes("WARN") || st === "DEGRADED") return 1;
      if (!d.is_connected) return 2;
      if (st === "HEALTHY") return 3;
      return 4;
    };
    return rank(a) - rank(b);
  });

  return (
    <section className="space-y-6 animate-fade-up">
      {/* Toolbar Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs text-[#58718a]">
          {latestPoll
            ? `Last telemetry sync: ${formatShortTime(latestPoll)}`
            : "Waiting for initial telemetry cycle"}
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <HapticButton
            variant="secondary"
            onClick={handleQuickExport}
            disabled={exporting}
            icon={<FileText size={14} weight="regular" />}
          >
            {exporting ? "Exporting..." : "Export report"}
          </HapticButton>
          <HapticButton
            variant="primary"
            onClick={handleTriggerDiscovery}
            disabled={discovering}
            icon={
              <ArrowsClockwise
                size={14}
                weight="bold"
                className={discovering ? "animate-spin" : ""}
              />
            }
          >
            {discovering ? "Refreshing..." : "Refresh now"}
          </HapticButton>
        </div>
      </div>

      {error ? <ErrorBanner title="Telemetry sync error" message={error} onRetry={onRefresh} /> : null}

      {actionNotice ? (
        <div
          role="status"
          className={`flex items-center justify-between rounded-[6px] border px-4 py-3 text-xs font-medium ${
            actionNotice.kind === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          <span>{actionNotice.text}</span>
          <button
            type="button"
            onClick={() => setActionNotice(null)}
            className="text-xs font-semibold underline-offset-2 hover:underline"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {/* Row 1: 4 Pluto Counter Cards */}
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
        <BezelCard innerClassName="flex items-center gap-4 px-5 py-5">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-amber-50 text-[#ff9800]">
            <HardDrive size={28} weight="duotone" />
          </div>
          <div>
            <p className="font-mono text-2xl font-semibold tabular-nums text-[#15283c]">
              {drives.length}
            </p>
            <p className="text-xs font-medium text-[#58718a]">Monitored Drives</p>
          </div>
        </BezelCard>

        <BezelCard innerClassName="flex items-center gap-4 px-5 py-5">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-[#1ed085]">
            <ShieldCheck size={28} weight="duotone" />
          </div>
          <div>
            <p className="font-mono text-2xl font-semibold tabular-nums text-[#15283c]">
              {healthyDrivesCount}
            </p>
            <p className="text-xs font-medium text-[#58718a]">Healthy Drives</p>
          </div>
        </BezelCard>

        <BezelCard innerClassName="flex items-center gap-4 px-5 py-5">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-rose-50 text-[#ff5722]">
            <BellRinging size={28} weight="duotone" />
          </div>
          <div>
            <p className="font-mono text-2xl font-semibold tabular-nums text-[#15283c]">
              {activeAlerts.length}
            </p>
            <p className="text-xs font-medium text-[#58718a]">Active Alerts</p>
          </div>
        </BezelCard>

        <BezelCard innerClassName="flex items-center gap-4 px-5 py-5">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-sky-50 text-[#2196f3]">
            <Pulse size={28} weight="duotone" />
          </div>
          <div>
            <p className="font-mono text-2xl font-semibold tabular-nums text-[#15283c]">
              {runningWorkers}/{workers.length}
            </p>
            <p className="text-xs font-medium text-[#58718a]">Active Collectors</p>
          </div>
        </BezelCard>
      </div>

      {/* Row 2: Drive Inventory Cards (Pluto Colored-Header Style) */}
      {loading && drives.length === 0 ? (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          <SkeletonBlock className="h-56" />
          <SkeletonBlock className="h-56" />
          <SkeletonBlock className="h-56" />
        </div>
      ) : drives.length === 0 ? (
        <EmptyState
          icon={<HardDrive size={22} weight="regular" />}
          title="No storage drives discovered yet"
          description="Run hardware discovery to inspect local NVMe and USB drives."
          action={
            <HapticButton onClick={handleTriggerDiscovery}>Discover drives</HapticButton>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
          {sortedDrives.map((drive) => {
            const letter = getDriveLetter(drive, volumes);
            const vol = getPrimaryVolume(drive, volumes);
            const rep = healthMap[drive.hardware_uid] ?? drive.health;
            const status = rep?.overall_status ?? "UNKNOWN";
            const driveAlerts = activeAlerts.filter(
              (a) =>
                a.hardware_uid === drive.hardware_uid ||
                (letter !== "?" && a.drive_letter?.replace(":", "").toUpperCase() === letter.toUpperCase()),
            );
            const verdict = getHumanHealthVerdict(
              status,
              driveAlerts,
              Boolean(drive.is_connected),
            );
            const temp =
              drive.latest_smart?.temperature_c ?? drive.temperature_c ?? null;
            const totalBytes = vol?.total_bytes ?? drive.size_bytes ?? null;
            const freeBytes = vol?.free_bytes ?? null;
            const usedPct =
              vol?.used_pct ??
              (totalBytes && freeBytes !== null
                ? Number((((totalBytes - freeBytes) / totalBytes) * 100).toFixed(1))
                : null);
            const headerColor = getPlutoHeaderColor(
              drive.is_connected ? status : "DISCONNECTED",
            );

            return (
              <div
                key={drive.hardware_uid}
                className="pluto-card flex flex-col overflow-hidden transition hover:shadow-[0_10px_28px_rgba(21,40,60,0.1)]"
              >
                {/* Colored Pluto Card Header */}
                <div className={`${headerColor} flex items-center justify-between gap-2 px-5 py-4 text-white`}>
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-white/20 font-mono text-sm font-bold text-white">
                      {letter}:
                    </div>
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-semibold text-white">
                        {getDriveDisplayName(drive, volumes)}
                      </h3>
                      <p className="truncate text-[11px] text-white/85">
                        {drive.bus_type ?? "Unknown"} · {drive.model || "Physical Disk"}
                      </p>
                    </div>
                  </div>
                  <span className="shrink-0 rounded-full bg-white/20 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">
                    {verdict.label}
                  </span>
                </div>

                {/* White Lower Metrics */}
                <div className="flex flex-1 flex-col justify-between p-5">
                  <div className="grid grid-cols-3 gap-3 border-b border-slate-100 pb-4 text-center">
                    <div>
                      <p className="text-[11px] font-medium text-[#58718a]">Free</p>
                      <p className="mt-0.5 font-mono text-sm font-bold tabular-nums text-[#15283c]">
                        {formatBytes(freeBytes)}
                      </p>
                    </div>
                    <div className="border-x border-slate-100">
                      <p className="text-[11px] font-medium text-[#58718a]">Temp</p>
                      <p className="mt-0.5 flex items-center justify-center gap-1 font-mono text-sm font-bold tabular-nums text-[#15283c]">
                        <ThermometerSimple size={13} className="text-[#ff5722]" />
                        {formatMetric(temp, "°C")}
                      </p>
                    </div>
                    <div>
                      <p className="text-[11px] font-medium text-[#58718a]">Used</p>
                      <p className="mt-0.5 font-mono text-sm font-bold tabular-nums text-[#15283c]">
                        {usedPct !== null ? `${usedPct.toFixed(1)}%` : "N/A"}
                      </p>
                    </div>
                  </div>

                  <p className="mt-3 text-xs leading-relaxed text-[#58718a]">
                    {verdict.summary}
                  </p>

                  <div className="mt-4 flex items-center justify-between pt-2">
                    <span className="flex items-center gap-1.5 text-[11px] text-[#58718a]">
                      {drive.bus_type?.toUpperCase() === "USB" ? (
                        <Usb size={13} className="text-[#2196f3]" />
                      ) : (
                        <HardDrive size={13} className="text-[#1ed085]" />
                      )}
                      {drive.is_connected ? "Connected" : "Disconnected"}
                    </span>
                    <button
                      type="button"
                      onClick={() => onSelectDrive(drive.hardware_uid)}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-[#2196f3] transition hover:text-[#15283c]"
                    >
                      Details
                      <ArrowUpRight size={13} weight="bold" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Row 3: Pluto 2-Column Split (Progress Bar Card + Dark-Header Updates Card) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Left: Progress Bar Card */}
        <BezelCard innerClassName="p-6">
          <div className="mb-5 flex items-center justify-between border-b border-slate-100 pb-3">
            <h3 className="text-[16px] font-semibold text-[#15283c]">
              Storage Capacity &amp; Utilization
            </h3>
            <span className="text-xs font-medium text-[#58718a]">
              {drives.length} drives
            </span>
          </div>

          <div className="space-y-4">
            {sortedDrives.map((drive) => {
              const vol = getPrimaryVolume(drive, volumes);
              const rep = healthMap[drive.hardware_uid] ?? drive.health;
              const status = rep?.overall_status ?? "UNKNOWN";
              const totalBytes = vol?.total_bytes ?? drive.size_bytes ?? null;
              const freeBytes = vol?.free_bytes ?? null;
              const usedPct =
                vol?.used_pct ??
                (totalBytes && freeBytes !== null
                  ? Number((((totalBytes - freeBytes) / totalBytes) * 100).toFixed(1))
                  : null);
              const clampedPct = usedPct !== null ? Math.max(0, Math.min(100, usedPct)) : 0;
              const barColor = getBarColor(usedPct, status);

              return (
                <div key={drive.hardware_uid}>
                  <div className="mb-1.5 flex items-center justify-between text-xs">
                    <span className="font-medium text-[#15283c]">
                      {getDriveDisplayName(drive, volumes)}
                    </span>
                    <span className="font-mono font-semibold tabular-nums text-[#58718a]">
                      {usedPct !== null ? `${usedPct.toFixed(1)}% used` : "N/A"}
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${barColor}`}
                      style={{ width: `${clampedPct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </BezelCard>

        {/* Right: Pluto Dark-Header Updates / Active Alerts Card */}
        <div className="pluto-card overflow-hidden">
          <div className="pluto-dash-head flex items-center justify-between px-6 py-4 text-white">
            <div className="flex items-center gap-2.5">
              <BellRinging size={18} weight="fill" className="text-[#1ed085]" />
              <h3 className="text-[16px] font-medium text-white">
                Active Incidents &amp; Updates
              </h3>
            </div>
            <button
              type="button"
              aria-label="View all alerts"
              onClick={onOpenAlerts}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1ed085] text-white shadow transition hover:bg-[#19b874]"
            >
              <Plus size={16} weight="bold" />
            </button>
          </div>

          <div className="p-5">
            {activeAlerts.length === 0 ? (
              <div className="flex items-center gap-3 rounded-[6px] bg-emerald-50 p-4 text-xs text-emerald-800">
                <CheckCircle size={20} weight="fill" className="shrink-0 text-[#1ed085]" />
                <span>All monitored drives are operating within configured thresholds.</span>
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {activeAlerts.slice(0, 4).map((alert) => {
                  const isCrit = alert.severity.toUpperCase() === "CRITICAL";
                  return (
                    <li
                      key={alert.alert_key}
                      className={`flex items-start justify-between gap-3 border-l-4 py-3 pl-3 ${
                        isCrit ? "border-[#ff5722]" : "border-[#ff9800]"
                      }`}
                    >
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-[#15283c]">
                          {alert.title}
                        </p>
                        <p className="mt-0.5 line-clamp-1 text-[11px] text-[#58718a]">
                          {alert.message}
                        </p>
                      </div>
                      <span className="shrink-0 font-mono text-[10px] text-[#58718a]">
                        {formatShortTime(alert.last_seen_utc)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="mt-4 flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={() => setShowWorkers((v) => !v)}
                className="text-xs font-medium text-[#58718a] hover:text-[#15283c]"
              >
                {showWorkers ? "Hide collectors" : "Show collector status"}
              </button>
              <button
                type="button"
                onClick={onOpenAlerts}
                className="rounded-[4px] bg-[#1ed085] px-4 py-2 text-xs font-medium text-white transition hover:bg-[#19b874]"
              >
                Read More
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Collapsible Collector Health Strip */}
      {showWorkers ? (
        <BezelCard innerClassName="p-5">
          <h3 className="mb-3 text-sm font-semibold text-[#15283c]">
            Background Telemetry Collectors
          </h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {workers.map((w) => (
              <div
                key={w.name}
                className="rounded-[4px] border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold capitalize text-[#15283c]">{w.name}</span>
                  <StatusBadge status={w.last_error ? "ERROR" : w.running ? "ONLINE" : "OFFLINE"} />
                </div>
                <p className="mt-1 font-mono text-[11px] text-[#58718a]">
                  Last: {w.last_success_utc ? formatUtcToLocal(w.last_success_utc) : "Pending"}
                </p>
                {w.last_error ? (
                  <p className="mt-1 flex items-center gap-1 text-[11px] text-rose-700">
                    <WarningCircle size={12} />
                    <span className="truncate">{w.last_error}</span>
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        </BezelCard>
      ) : null}
    </section>
  );
}
