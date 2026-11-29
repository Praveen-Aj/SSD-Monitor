import { useEffect, useState } from "react";
import {
  CheckCircle,
  Cpu,
  HardDrive,
  Info,
  Warning,
} from "@phosphor-icons/react";
import { apiClient } from "../api/client";
import type {
  DriveDevice,
  DriveHealthReport,
  MonitoringSnapshot,
  SmartSnapshot,
  VolumeInfo,
} from "../types/api";
import { formatBytes, formatMetric, formatUtcToLocal } from "../utils/format";
import { getDriveDisplayName } from "../utils/plainEnglish";
import { BezelCard } from "../components/ui/BezelCard";
import {
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "../components/ui/StatePrimitives";
import { TelemetryChart } from "../components/ui/TelemetryChart";

interface DriveDiagnosticsViewProps {
  drives: DriveDevice[];
  volumes: VolumeInfo[];
  healthMap: Record<string, DriveHealthReport>;
  selectedUid: string | null;
  onSelectUid: (uid: string) => void;
}

export function DriveDiagnosticsView({
  drives,
  volumes,
  healthMap,
  selectedUid,
  onSelectUid,
}: DriveDiagnosticsViewProps) {
  const activeUid = selectedUid && drives.some((d) => d.hardware_uid === selectedUid)
    ? selectedUid
    : drives[0]?.hardware_uid ?? null;

  const [detail, setDetail] = useState<DriveDevice | null>(null);
  const [smartHistory, setSmartHistory] = useState<SmartSnapshot[]>([]);
  const [capHistory, setCapHistory] = useState<MonitoringSnapshot[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showTechnical, setShowTechnical] = useState(false);

  useEffect(() => {
    if (!activeUid) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    Promise.all([
      apiClient.getDriveDetail(activeUid),
      apiClient.getSmartTelemetry(activeUid, 72),
      apiClient.getCapacityTelemetry(activeUid, 72),
    ])
      .then(([d, s, c]) => {
        if (cancelled) return;
        setDetail(d);
        setSmartHistory(s);
        setCapHistory(c);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load drive diagnostics.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeUid]);

  if (drives.length === 0) {
    return (
      <EmptyState
        icon={<HardDrive size={22} weight="light" />}
        title="No drives available"
        description="Once hardware discovery completes, select a drive here to inspect physical identity, SMART counters, and 5-dimension diagnostics."
      />
    );
  }

  const baseDrive = detail ?? drives.find((d) => d.hardware_uid === activeUid);
  const health = baseDrive?.health ?? (activeUid ? healthMap[activeUid] : undefined);
  const latestSmart = baseDrive?.latest_smart ?? smartHistory[0] ?? null;
  const driveVolumes =
    baseDrive?.volumes ?? volumes.filter((v) => v.hardware_uid === activeUid);

  return (
    <section className="space-y-8 animate-fade-up">
      {/* Header + Drive Selector Pills */}
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-[10px] font-medium uppercase tracking-[0.2em] text-zinc-400">
            <Cpu size={12} weight="regular" className="text-emerald-400" />
            Drive Health
          </span>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-50">
            {baseDrive ? getDriveDisplayName(baseDrive, driveVolumes) : "Physical Drive"}
          </h1>
        </div>

        <div className="flex flex-wrap gap-2">
          {drives.map((d) => {
            const vol = volumes.find((v) => v.hardware_uid === d.hardware_uid && v.drive_letter);
            const letter = (d.drive_letter ?? vol?.drive_letter ?? "?").replace(":", "");
            const isSelected = d.hardware_uid === activeUid;
            return (
              <button
                key={d.hardware_uid}
                type="button"
                onClick={() => onSelectUid(d.hardware_uid)}
                className={`rounded-full border px-4 py-2 font-mono text-xs transition active:scale-[0.98] ${
                  isSelected
                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
                    : "border-white/10 bg-white/[0.03] text-zinc-400 hover:bg-white/[0.07] hover:text-zinc-200"
                }`}
              >
                {letter}: {d.model ? `· ${d.model.slice(0, 22)}` : ""}
              </button>
            );
          })}
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {loading && !detail ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <SkeletonBlock className="h-72 lg:col-span-5" />
          <SkeletonBlock className="h-72 lg:col-span-7" />
        </div>
      ) : baseDrive ? (
        <>
          {/* Physical Identity & SMART Counters */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <BezelCard className="lg:col-span-5" innerClassName="p-6">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-zinc-100">Drive summary</h2>
                <StatusBadge status={health?.overall_status ?? "UNKNOWN"} />
              </div>

              <dl className="space-y-3 text-xs">
                {[
                  ["Model", baseDrive.model || baseDrive.friendly_name || "Storage Drive"],
                  ["Capacity", formatBytes(baseDrive.size_bytes, 2)],
                  ["Connection", `${baseDrive.bus_type || "Storage"} · ${baseDrive.media_type || "Drive"}`],
                  ...(baseDrive.bus_type === "USB" && (baseDrive.usb_vid || baseDrive.usb_pid)
                    ? [["USB Bridge", `${baseDrive.usb_vid ?? "?"} : ${baseDrive.usb_pid ?? "?"}`]]
                    : []),
                ].map(([label, val]) => (
                  <div
                    key={label}
                    className="flex items-start justify-between gap-4 border-b border-white/[0.05] pb-2"
                  >
                    <dt className="shrink-0 text-zinc-500">{label}</dt>
                    <dd className="break-all text-right font-mono tabular-nums text-zinc-200">
                      {val}
                    </dd>
                  </div>
                ))}
              </dl>

              <button
                type="button"
                onClick={() => setShowTechnical((v) => !v)}
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-zinc-400 underline-offset-2 hover:text-zinc-200 hover:underline"
              >
                {showTechnical ? "Hide technical hardware IDs" : "Technical & hardware IDs"}
              </button>

              {showTechnical ? (
                <dl className="mt-3 space-y-2 border-t border-white/[0.06] pt-3 text-[11px]">
                  {[
                    ["Hardware UID", baseDrive.hardware_uid],
                    ["UID Confidence", baseDrive.uid_confidence],
                    ["Serial Number", baseDrive.serial_number || "Not reported"],
                    ["Disk Number", baseDrive.disk_number !== null ? String(baseDrive.disk_number) : "Unassigned"],
                    ["PnP Device ID", baseDrive.pnp_device_id || "Not reported"],
                    ...(baseDrive.bus_type === "USB" && baseDrive.usb_parent_id
                      ? [["USB Parent", baseDrive.usb_parent_id]]
                      : []),
                    [
                      "Storage Driver",
                      baseDrive.driver_name
                        ? `${baseDrive.driver_name} (${baseDrive.driver_version ?? "unknown"})`
                        : "Windows default",
                    ],
                  ].map(([label, val]) => (
                    <div key={label} className="flex items-start justify-between gap-3">
                      <dt className="shrink-0 text-zinc-500">{label}</dt>
                      <dd className="break-all text-right font-mono text-zinc-300">{val}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
            </BezelCard>

            <BezelCard className="lg:col-span-7" innerClassName="p-6">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-zinc-100">
                    Drive health sensors
                  </h2>
                  <p className="text-xs text-zinc-500">
                    Showing sensors exposed by this drive&apos;s controller.
                  </p>
                </div>
                <span className="font-mono text-[11px] text-zinc-400">
                  {latestSmart?.query_status ?? "NOT QUERIED"}
                </span>
              </div>

              {(() => {
                const allSensors: Array<[string, number | null | undefined, string]> = [
                  ["Temperature", latestSmart?.temperature_c, formatMetric(latestSmart?.temperature_c, " C", 1)],
                  ["Wear", latestSmart?.wear_pct, formatMetric(latestSmart?.wear_pct, "%", 1)],
                  ["Power-On Hours", latestSmart?.power_on_hours, formatMetric(latestSmart?.power_on_hours, " h")],
                  ["Start/Stop", latestSmart?.start_stop_cycles, formatMetric(latestSmart?.start_stop_cycles)],
                  ["Read Errors", latestSmart?.read_errors_total, formatMetric(latestSmart?.read_errors_total)],
                  ["Uncorr. Read", latestSmart?.read_errors_uncorrected, formatMetric(latestSmart?.read_errors_uncorrected)],
                  ["Write Errors", latestSmart?.write_errors_total, formatMetric(latestSmart?.write_errors_total)],
                  ["Uncorr. Write", latestSmart?.write_errors_uncorrected, formatMetric(latestSmart?.write_errors_uncorrected)],
                ];
                const exposed = allSensors.filter(([, raw]) => raw !== null && raw !== undefined);
                const unexposed = allSensors.filter(([, raw]) => raw === null || raw === undefined).map(([n]) => n);
                return (
                  <>
                    {exposed.length > 0 ? (
                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        {exposed.map(([label, , value]) => (
                          <div
                            key={label}
                            className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3.5"
                          >
                            <span className="text-[11px] text-zinc-500">{label}</span>
                            <p className="mt-1 font-mono text-base font-semibold tabular-nums text-zinc-100">
                              {value}
                            </p>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4 text-xs text-zinc-400">
                        This USB bridge does not expose SMART sensor counters to Windows. Volume health and event monitoring remain active.
                      </p>
                    )}
                    {showTechnical && unexposed.length > 0 ? (
                      <p className="mt-3 text-[11px] text-zinc-500">
                        Not exposed by hardware (NULL): {unexposed.join(", ")}.
                      </p>
                    ) : null}
                  </>
                );
              })()}

              {/* Mounted Volumes */}
              <div className="mt-6">
                <h3 className="mb-3 text-xs font-medium uppercase tracking-wider text-zinc-400">
                  Volume mapping
                </h3>
                {driveVolumes.length === 0 ? (
                  <p className="text-xs text-zinc-500">No mounted volumes mapped to this physical disk.</p>
                ) : (
                  <div className="space-y-2">
                    {driveVolumes.map((v) => (
                      <div
                        key={v.volume_uid}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-2.5 text-xs"
                      >
                        <div className="flex items-center gap-3">
                          <span className="font-mono font-semibold text-zinc-100">
                            {v.drive_letter || "?"}:
                          </span>
                          <span className="text-zinc-300">{v.label || "Unlabeled"}</span>
                          <span className="rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] text-zinc-400">
                            {v.filesystem || "RAW"}
                          </span>
                        </div>
                        <div className="font-mono tabular-nums text-zinc-300">
                          {formatBytes(v.free_bytes)} free / {formatBytes(v.total_bytes)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </BezelCard>
          </div>

          {/* Historical Telemetry Charts */}
          <BezelCard innerClassName="p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-zinc-100">Historical telemetry</h2>
                <p className="text-xs text-zinc-500">
                  Real recorded samples from SQLite telemetry history; gaps indicate missing or unsupported counters.
                </p>
              </div>
              <span className="font-mono text-[11px] text-zinc-500">
                Updated {formatUtcToLocal(baseDrive.last_seen_utc)}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <TelemetryChart
                title="Temperature"
                unit=" C"
                accentColor="#F59E0B"
                minFloor={20}
                points={smartHistory.map((s) => ({
                  timestamp_utc: s.timestamp_utc,
                  value: s.temperature_c,
                }))}
                emptyReason="Temperature counter is NULL/unsupported on this bridge."
              />
              <TelemetryChart
                title="SSD Wear"
                unit="%"
                accentColor="#10B981"
                minFloor={0}
                maxCeil={100}
                points={smartHistory.map((s) => ({
                  timestamp_utc: s.timestamp_utc,
                  value: s.wear_pct,
                }))}
                emptyReason="Wear counter is NULL/unsupported on this bridge."
              />
              <TelemetryChart
                title="Used Capacity"
                unit="%"
                accentColor="#38BDF8"
                minFloor={0}
                maxCeil={100}
                points={capHistory.map((c) => ({
                  timestamp_utc: c.timestamp_utc,
                  value: c.used_pct,
                }))}
                emptyReason="No capacity snapshots recorded yet."
              />
            </div>
          </BezelCard>

          {/* 5-Dimension Explainable Health Breakdown */}
          <BezelCard innerClassName="p-6">
            <div className="mb-5">
              <h2 className="text-sm font-semibold text-zinc-100">
                5-dimension explainable health breakdown
              </h2>
              <p className="text-xs text-zinc-500">
                Separates confirmed hardware/OS facts from possible root causes.
              </p>
            </div>

            {!health || !health.dimensions ? (
              <p className="text-xs text-zinc-500">Health evaluation pending.</p>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {Object.values(health.dimensions).map((dim) => (
                  <div
                    key={dim.name}
                    className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-4"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-xs font-semibold text-zinc-100">{dim.name}</h3>
                      <StatusBadge status={dim.status} />
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-zinc-400">{dim.summary}</p>

                    {dim.confirmed_facts.length > 0 ? (
                      <div className="mt-3 space-y-1">
                        <span className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wider text-emerald-400">
                          <CheckCircle size={12} weight="regular" />
                          Confirmed facts
                        </span>
                        <ul className="space-y-1 text-xs text-zinc-300">
                          {dim.confirmed_facts.map((fact, idx) => (
                            <li key={idx} className="leading-relaxed">
                              • {fact}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}

                    {dim.possible_causes.length > 0 ? (
                      <div className="mt-3 space-y-1">
                        <span className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wider text-amber-400">
                          <Warning size={12} weight="regular" />
                          Possible causes
                        </span>
                        <ul className="space-y-1 text-xs text-zinc-400">
                          {dim.possible_causes.map((cause, idx) => (
                            <li key={idx} className="leading-relaxed">
                              • {cause}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}

            {health?.recommendations && health.recommendations.length > 0 ? (
              <div className="mt-5 rounded-2xl border border-white/[0.07] bg-white/[0.02] p-4">
                <span className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-zinc-300">
                  <Info size={14} weight="regular" className="text-emerald-400" />
                  Recommendations
                </span>
                <ul className="mt-2 space-y-1 text-xs text-zinc-400">
                  {health.recommendations.map((rec, i) => (
                    <li key={i}>• {rec}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </BezelCard>
        </>
      ) : null}
    </section>
  );
}
