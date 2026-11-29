import { useState } from "react";
import {
  ArrowUpRight,
  ArrowsClockwise,
  CheckCircle,
  FileText,
  HardDrive,
  Pulse,
  ThermometerSimple,
  Usb,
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
  getStatusTone,
} from "../utils/format";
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

  const handleGenerateReport = async () => {
    setExporting(true);
    setActionNotice(null);
    try {
      await apiClient.generateReport("both");
      setActionNotice({
        kind: "success",
        text: "Generated daily CSV and HTML health reports in reports/.",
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

  // Spotlight E: Foxin FX 512 Pro if present, otherwise first drive
  const sortedDrives = [...drives].sort((a, b) => {
    const la = getDriveLetter(a, volumes);
    const lb = getDriveLetter(b, volumes);
    if (la === "E") return -1;
    if (lb === "E") return 1;
    return la.localeCompare(lb);
  });

  const spotlightDrive = sortedDrives[0];
  const secondaryDrives = sortedDrives.slice(1);
  const activeAlerts = alerts.filter((a) => a.status === "ACTIVE");

  return (
    <section className="space-y-8 animate-fade-up">
      {/* Header Row */}
      <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-[10px] font-medium uppercase tracking-[0.2em] text-zinc-400">
            <Pulse size={12} weight="regular" className="text-emerald-400" />
            Hardware Telemetry Cockpit
          </span>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-50 md:text-4xl">
            Storage fleet overview
          </h1>
          <p className="mt-1.5 max-w-[65ch] text-sm leading-relaxed text-zinc-400">
            Continuous read-only monitoring for internal NVMe and external USB storage bridges.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <HapticButton
            variant="secondary"
            onClick={handleGenerateReport}
            disabled={exporting}
            icon={<FileText size={14} weight="regular" />}
          >
            {exporting ? "Exporting..." : "Export report"}
          </HapticButton>
          <HapticButton
            variant="primary"
            onClick={handleTriggerDiscovery}
            disabled={discovering}
            icon={<ArrowsClockwise size={14} weight="regular" className={discovering ? "animate-spin" : ""} />}
          >
            {discovering ? "Polling..." : "Refresh now"}
          </HapticButton>
        </div>
      </div>

      {error ? (
        <ErrorBanner title="Telemetry sync error" message={error} onRetry={onRefresh} />
      ) : null}

      {actionNotice ? (
        <div
          role="status"
          aria-live="polite"
          className={`flex items-center gap-2.5 rounded-2xl border px-4 py-3 text-xs ${
            actionNotice.kind === "success"
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
              : "border-rose-500/30 bg-rose-500/10 text-rose-200"
          }`}
        >
          <CheckCircle size={16} weight="regular" className="shrink-0" />
          <span>{actionNotice.text}</span>
        </div>
      ) : null}

      {/* Asymmetrical Bento Grid */}
      {loading && drives.length === 0 ? (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-12">
          <SkeletonBlock className="h-80 md:col-span-7" />
          <div className="space-y-6 md:col-span-5">
            <SkeletonBlock className="h-36" />
            <SkeletonBlock className="h-36" />
          </div>
        </div>
      ) : drives.length === 0 ? (
        <EmptyState
          icon={<HardDrive size={22} weight="light" />}
          title="No storage devices discovered"
          description="Run hardware discovery to inspect connected internal NVMe and external USB drives."
          action={
            <HapticButton
              onClick={handleTriggerDiscovery}
              icon={<ArrowsClockwise size={14} weight="regular" />}
            >
              Run discovery
            </HapticButton>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-12">
          {/* Primary Spotlight Card (7 cols) */}
          {spotlightDrive ? (
            <div className="md:col-span-7">
              {(() => {
                const letter = getDriveLetter(spotlightDrive, volumes);
                const vol = getPrimaryVolume(spotlightDrive, volumes);
                const health = spotlightDrive.health ?? healthMap[spotlightDrive.hardware_uid];
                const smart = spotlightDrive.latest_smart;
                const tempC = smart?.temperature_c ?? spotlightDrive.temperature_c ?? null;
                const wearPct = smart?.wear_pct ?? spotlightDrive.wear_pct ?? null;
                const smartStatus = smart?.query_status ?? spotlightDrive.smart_status ?? "NO SMART";
                const status = health?.overall_status ?? (spotlightDrive.is_connected ? "UNKNOWN" : "OFFLINE");
                const tone = getStatusTone(status);
                const usedPct = vol?.used_pct ?? null;

                return (
                  <BezelCard
                    accentRing={tone.ring}
                    className="h-full"
                    innerClassName="flex flex-col justify-between p-6 md:p-8"
                  >
                    <div>
                      <div className="flex flex-wrap items-start justify-between gap-4">
                        <div className="flex items-center gap-3.5">
                          <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-white/10 bg-white/[0.04] font-mono text-lg font-semibold text-zinc-100">
                            {letter}:
                          </div>
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-[10px] font-medium uppercase tracking-[0.18em] text-zinc-500">
                                Primary diagnostic spotlight
                              </span>
                            </div>
                            <h2 className="mt-0.5 text-xl font-semibold tracking-tight text-zinc-50">
                              {spotlightDrive.friendly_name || spotlightDrive.model || "Storage Device"}
                            </h2>
                          </div>
                        </div>
                        <StatusBadge status={status} pulse={Boolean(spotlightDrive.is_connected)} />
                      </div>

                      <p className="mt-4 text-sm leading-relaxed text-zinc-400">
                        {health?.headline_reason ??
                          "Evaluating storage reliability, SMART counters, and communication stability."}
                      </p>

                      {/* Key Telemetry Metrics */}
                      <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
                        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3.5">
                          <span className="text-[11px] text-zinc-500">Connection</span>
                          <p className="mt-1 font-mono text-sm font-medium tabular-nums text-zinc-100">
                            {spotlightDrive.is_connected ? "ONLINE" : "DISCONNECTED"}
                          </p>
                          <span className="font-mono text-[10px] text-zinc-500">
                            {spotlightDrive.bus_type || "N/A"}
                          </span>
                        </div>
                        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3.5">
                          <span className="text-[11px] text-zinc-500">Temperature</span>
                          <p className="mt-1 flex items-center gap-1.5 font-mono text-sm font-medium tabular-nums text-zinc-100">
                            <ThermometerSimple size={14} weight="regular" className="text-zinc-400" />
                            {formatMetric(tempC, " C", 0)}
                          </p>
                          <span className="font-mono text-[10px] text-zinc-500">
                            {smartStatus}
                          </span>
                        </div>
                        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3.5">
                          <span className="text-[11px] text-zinc-500">Free Space</span>
                          <p className="mt-1 font-mono text-sm font-medium tabular-nums text-zinc-100">
                            {formatBytes(vol?.free_bytes)}
                          </p>
                          <span className="font-mono text-[10px] text-zinc-500">
                            of {formatBytes(vol?.total_bytes ?? spotlightDrive.size_bytes)}
                          </span>
                        </div>
                        <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3.5">
                          <span className="text-[11px] text-zinc-500">Wear Level</span>
                          <p className="mt-1 font-mono text-sm font-medium tabular-nums text-zinc-100">
                            {formatMetric(wearPct, "%", 0)}
                          </p>
                          <span className="font-mono text-[10px] text-zinc-500">
                            UID {spotlightDrive.uid_confidence}
                          </span>
                        </div>
                      </div>

                      {/* Capacity Bar */}
                      <div className="mt-6">
                        <div className="mb-2 flex items-center justify-between text-xs">
                          <span className="text-zinc-400">
                            Volume {vol?.label ? `${vol.label} (${vol.filesystem ?? "FS"})` : "allocation"}
                          </span>
                          <span className="font-mono tabular-nums text-zinc-300">
                            {usedPct !== null ? `${usedPct.toFixed(1)}% used` : "N/A"}
                          </span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.06]">
                          <div
                            className="h-full rounded-full bg-emerald-500/80 transition-all duration-700 ease-[cubic-bezier(0.32,0.72,0,1)]"
                            style={{ width: `${Math.min(Math.max(usedPct ?? 0, 0), 100)}%` }}
                          />
                        </div>
                      </div>
                    </div>

                    <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-white/[0.06] pt-5">
                      <div className="font-mono text-[11px] tabular-nums text-zinc-500">
                        Last seen {formatUtcToLocal(spotlightDrive.last_seen_utc)}
                      </div>
                      <HapticButton
                        variant="secondary"
                        onClick={() => onSelectDrive(spotlightDrive.hardware_uid)}
                        icon={<ArrowUpRight size={14} weight="regular" />}
                      >
                        Inspect diagnostics
                      </HapticButton>
                    </div>
                  </BezelCard>
                );
              })()}
            </div>
          ) : null}

          {/* Secondary Stacked Drives (5 cols) */}
          <div className="flex flex-col gap-6 md:col-span-5">
            {secondaryDrives.map((drive) => {
              const letter = getDriveLetter(drive, volumes);
              const vol = getPrimaryVolume(drive, volumes);
              const health = drive.health ?? healthMap[drive.hardware_uid];
              const smart = drive.latest_smart;
              const status = health?.overall_status ?? (drive.is_connected ? "UNKNOWN" : "OFFLINE");
              const usedPct = vol?.used_pct ?? null;

              return (
                <BezelCard
                  key={drive.hardware_uid}
                  innerClassName="flex flex-col justify-between p-5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] font-mono text-sm font-semibold text-zinc-100">
                        {letter}:
                      </div>
                      <div className="min-w-0">
                        <h3 className="truncate text-sm font-semibold text-zinc-100">
                          {drive.friendly_name || drive.model || "Storage Device"}
                        </h3>
                        <p className="flex items-center gap-1.5 font-mono text-[11px] text-zinc-500">
                          {drive.bus_type === "USB" ? <Usb size={12} weight="regular" /> : <HardDrive size={12} weight="regular" />}
                          <span>{drive.bus_type || "Unknown Bus"}</span>
                          {drive.usb_vid && drive.usb_pid ? (
                            <span>
                              · {drive.usb_vid}:{drive.usb_pid}
                            </span>
                          ) : null}
                        </p>
                      </div>
                    </div>
                    <StatusBadge status={status} />
                  </div>

                  <div className="mt-4 grid grid-cols-3 gap-2 font-mono text-xs tabular-nums">
                    <div>
                      <span className="block font-sans text-[10px] text-zinc-500">Free</span>
                      <span className="text-zinc-200">{formatBytes(vol?.free_bytes)}</span>
                    </div>
                    <div>
                      <span className="block font-sans text-[10px] text-zinc-500">Temp</span>
                      <span className="text-zinc-200">
                        {formatMetric(smart?.temperature_c ?? drive.temperature_c, " C", 0)}
                      </span>
                    </div>
                    <div>
                      <span className="block font-sans text-[10px] text-zinc-500">Used</span>
                      <span className="text-zinc-200">
                        {usedPct !== null ? `${usedPct.toFixed(1)}%` : "N/A"}
                      </span>
                    </div>
                  </div>

                  <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3">
                    <span className="truncate font-mono text-[11px] text-zinc-500">
                      {health?.headline_reason ?? "Monitoring active"}
                    </span>
                    <button
                      type="button"
                      onClick={() => onSelectDrive(drive.hardware_uid)}
                      className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-emerald-400 transition hover:text-emerald-300"
                    >
                      <span>Details</span>
                      <ArrowUpRight size={13} weight="regular" />
                    </button>
                  </div>
                </BezelCard>
              );
            })}

            {/* Active Incidents Summary Tile */}
            <BezelCard innerClassName="flex items-center justify-between p-5">
              <div>
                <span className="text-[11px] uppercase tracking-[0.16em] text-zinc-500">
                  Active incidents
                </span>
                <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-zinc-100">
                  {activeAlerts.length}
                </p>
              </div>
              <HapticButton
                variant={activeAlerts.length > 0 ? "danger" : "secondary"}
                onClick={onOpenAlerts}
                icon={<ArrowUpRight size={14} weight="regular" />}
              >
                Review alerts
              </HapticButton>
            </BezelCard>
          </div>
        </div>
      )}

      {/* Live Worker Heartbeat Strip */}
      <BezelCard innerClassName="p-5 md:p-6">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">Background monitoring workers</h2>
            <p className="text-xs text-zinc-500">
              Exception-isolated daemon threads running independently of browser sessions.
            </p>
          </div>
          <span className="font-mono text-xs tabular-nums text-zinc-400">
            {workers.filter((w) => w.running).length} active
          </span>
        </div>

        {workers.length === 0 ? (
          <p className="text-xs text-zinc-500">Worker telemetry unavailable.</p>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {workers.map((w) => (
              <div
                key={w.name}
                className="flex flex-col justify-between rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-medium text-zinc-200">{w.name}</span>
                  <span
                    className={`h-2 w-2 rounded-full ${
                      w.last_error
                        ? "bg-amber-400"
                        : w.running
                          ? "bg-emerald-400 animate-pulse-soft"
                          : "bg-rose-400"
                    }`}
                  />
                </div>
                <div className="mt-2 flex items-center justify-between font-mono text-[11px] tabular-nums text-zinc-500">
                  <span>Every {w.interval_sec}s</span>
                  <span>OK {formatShortTime(w.last_success_utc)}</span>
                </div>
                {w.last_error ? (
                  <p className="mt-1.5 truncate font-mono text-[10px] text-amber-400" title={w.last_error}>
                    Err ({w.error_count}): {w.last_error}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </BezelCard>
    </section>
  );
}
