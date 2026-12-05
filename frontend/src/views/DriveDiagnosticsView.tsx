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
  const activeUid =
    selectedUid && drives.some((d) => d.hardware_uid === selectedUid)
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
        icon={<HardDrive size={22} weight="regular" />}
        title="No drives available"
        description="Once hardware discovery completes, select a drive here to inspect physical identity, SMART counters, and 5-dimension diagnostics."
      />
    );
  }

  const activeDrive = drives.find((d) => d.hardware_uid === activeUid) ?? drives[0];
  const mergedDrive = detail ?? activeDrive;
  const activeVols =
    detail?.volumes && detail.volumes.length > 0
      ? detail.volumes
      : volumes.filter((v) => v.hardware_uid === activeDrive.hardware_uid);
  const report = mergedDrive.health ?? healthMap[activeDrive.hardware_uid];
  const latestSmart = smartHistory[0] ?? mergedDrive.latest_smart ?? null;

  const tempPoints = smartHistory.map((s) => ({
    timestamp_utc: s.timestamp_utc,
    value: s.temperature_c,
  }));
  const wearPoints = smartHistory.map((s) => ({
    timestamp_utc: s.timestamp_utc,
    value: s.wear_pct,
  }));
  const capPoints = capHistory.map((c) => ({
    timestamp_utc: c.timestamp_utc,
    value: c.used_pct !== null && c.used_pct !== undefined ? 100 - c.used_pct : null,
  }));

  return (
    <section className="space-y-6 animate-fade-up">
      {/* Drive Selector Header */}
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="text-lg font-semibold text-[#15283c]">
            Hardware &amp; SMART Telemetry
          </h1>
          <p className="text-xs text-[#58718a]">
            Unavailable or unsupported sensors are preserved as N/A without coercion.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {drives.map((d) => {
            const vol = volumes.find((v) => v.hardware_uid === d.hardware_uid);
            const letter = (d.drive_letter ?? vol?.drive_letter ?? "?").replace(":", "");
            const isSelected = d.hardware_uid === activeDrive.hardware_uid;
            return (
              <button
                key={d.hardware_uid}
                type="button"
                aria-pressed={isSelected}
                onClick={() => onSelectUid(d.hardware_uid)}
                className={`flex items-center gap-2 rounded-[4px] border px-3.5 py-2 text-xs font-medium transition ${
                  isSelected
                    ? "border-[#15283c] bg-[#15283c] text-white shadow-sm"
                    : "border-[#dce3ec] bg-white text-[#15283c] hover:bg-slate-50"
                }`}
              >
                <span className="font-mono font-bold text-[#ff5722]">{letter}:</span>
                <span className="max-w-[160px] truncate">
                  {getDriveDisplayName(d, volumes)}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {loading && !detail ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <SkeletonBlock className="h-44 lg:col-span-2" />
          <SkeletonBlock className="h-44" />
        </div>
      ) : (
        <>
          {/* Drive Summary + 4 Pluto KPI Cards */}
          <BezelCard innerClassName="overflow-hidden">
            <div className="pluto-dash-head flex flex-wrap items-center justify-between gap-3 px-6 py-4 text-white">
              <div className="flex items-center gap-3">
                <Cpu size={20} weight="duotone" className="text-[#1ed085]" />
                <div>
                  <h2 className="text-sm font-semibold text-white">
                    {mergedDrive.model || "Physical Storage Device"}
                  </h2>
                  <p className="text-[11px] text-white/75">
                    {mergedDrive.bus_type ?? "Unknown"} · {mergedDrive.media_type ?? "SSD/HDD"} ·{" "}
                    {formatBytes(mergedDrive.size_bytes)}
                  </p>
                </div>
              </div>
              <StatusBadge status={report?.overall_status ?? "UNKNOWN"} />
            </div>

            <div className="grid grid-cols-2 gap-4 p-6 sm:grid-cols-4">
              <div className="rounded-[4px] border border-slate-200 bg-slate-50 p-3.5">
                <p className="text-[11px] font-medium text-[#58718a]">Temperature</p>
                <p className="mt-1 font-mono text-lg font-bold tabular-nums text-[#15283c]">
                  {formatMetric(latestSmart?.temperature_c ?? mergedDrive.temperature_c, "°C")}
                </p>
              </div>
              <div className="rounded-[4px] border border-slate-200 bg-slate-50 p-3.5">
                <p className="text-[11px] font-medium text-[#58718a]">Wear Level</p>
                <p className="mt-1 font-mono text-lg font-bold tabular-nums text-[#15283c]">
                  {formatMetric(latestSmart?.wear_pct ?? mergedDrive.wear_pct, "%")}
                </p>
              </div>
              <div className="rounded-[4px] border border-slate-200 bg-slate-50 p-3.5">
                <p className="text-[11px] font-medium text-[#58718a]">Power-On Hours</p>
                <p className="mt-1 font-mono text-lg font-bold tabular-nums text-[#15283c]">
                  {formatMetric(latestSmart?.power_on_hours, "h")}
                </p>
              </div>
              <div className="rounded-[4px] border border-slate-200 bg-slate-50 p-3.5">
                <p className="text-[11px] font-medium text-[#58718a]">Uncorr. Read Errors</p>
                <p className="mt-1 font-mono text-lg font-bold tabular-nums text-[#15283c]">
                  {formatMetric(latestSmart?.read_errors_uncorrected)}
                </p>
              </div>
            </div>

            {/* Technical Metadata Disclosure */}
            <div className="border-t border-slate-100 px-6 py-3">
              <button
                type="button"
                onClick={() => setShowTechnical((v) => !v)}
                className="text-xs font-semibold text-[#2196f3] hover:text-[#15283c]"
              >
                {showTechnical ? "Hide technical hardware details" : "Show technical hardware details"}
              </button>
              {showTechnical ? (
                <div className="mt-3 grid grid-cols-1 gap-2 rounded-[4px] bg-slate-50 p-3 font-mono text-[11px] text-[#58718a] sm:grid-cols-2">
                  <div>Hardware UID: {mergedDrive.hardware_uid}</div>
                  <div>Serial: {mergedDrive.serial_number || "N/A"}</div>
                  <div>SMART Query: {latestSmart?.query_status ?? "N/A"}</div>
                  <div>Last Seen: {formatUtcToLocal(mergedDrive.last_seen_utc)}</div>
                </div>
              ) : null}
            </div>
          </BezelCard>

          {/* Historical Telemetry Charts */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <TelemetryChart
              title="Temperature History"
              unit="°C"
              points={tempPoints}
              accentColor="#ff5722"
              emptyReason="Temperature sensor unavailable (run as Administrator for NVMe SMART, or USB bridge unsupported)."
            />
            <TelemetryChart
              title="SSD Wear Level"
              unit="%"
              points={wearPoints}
              accentColor="#ff9800"
              minFloor={0}
              maxCeil={100}
              emptyReason="Wear counter not exposed by controller."
            />
            <TelemetryChart
              title="Free Capacity Trend"
              unit="%"
              points={capPoints}
              accentColor="#1ed085"
              minFloor={0}
              maxCeil={100}
              emptyReason="No capacity snapshots recorded yet."
            />
          </div>

          {/* 5-Dimension Health Breakdown & Volumes */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <BezelCard className="lg:col-span-2" innerClassName="p-6">
              <div className="mb-4 flex items-center justify-between border-b border-slate-100 pb-3">
                <h3 className="text-sm font-semibold text-[#15283c]">
                  5-Dimension Health Assessment
                </h3>
                {report?.evaluated_at_utc ? (
                  <span className="font-mono text-[11px] text-[#58718a]">
                    {formatUtcToLocal(report.evaluated_at_utc)}
                  </span>
                ) : null}
              </div>

              {!report ? (
                <p className="text-xs text-[#58718a]">
                  No health evaluation report recorded for this drive yet.
                </p>
              ) : (
                <div className="space-y-3">
                  {Object.entries(report.dimensions).map(([key, dim]) => (
                    <div
                      key={key}
                      className="rounded-[4px] border border-slate-200 bg-slate-50/70 p-3.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[#15283c]">{dim.name}</span>
                        <StatusBadge status={dim.status} />
                      </div>
                      <p className="mt-1.5 text-xs text-[#58718a]">{dim.summary}</p>
                      {dim.confirmed_facts?.length > 0 ? (
                        <ul className="mt-2 space-y-1 text-[11px] text-[#58718a]">
                          {dim.confirmed_facts.map((fact, idx) => (
                            <li key={idx} className="flex items-start gap-1.5">
                              <CheckCircle size={13} className="mt-0.5 shrink-0 text-[#1ed085]" />
                              <span>{fact}</span>
                            </li>
                          ))}
                        </ul>
                      ) : null}
                      {dim.possible_causes?.length > 0 ? (
                        <ul className="mt-1.5 space-y-1 text-[11px] text-amber-800">
                          {dim.possible_causes.map((cause, idx) => (
                            <li key={idx} className="flex items-start gap-1.5">
                              <Warning size={13} className="mt-0.5 shrink-0 text-[#ff9800]" />
                              <span>{cause}</span>
                            </li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </BezelCard>

            {/* Mounted Volumes & Recommendations */}
            <div className="space-y-6">
              <BezelCard innerClassName="p-5">
                <h3 className="mb-3 border-b border-slate-100 pb-2 text-sm font-semibold text-[#15283c]">
                  Mounted Volumes
                </h3>
                {activeVols.length === 0 ? (
                  <p className="text-xs text-[#58718a]">No mounted volumes detected.</p>
                ) : (
                  <div className="space-y-3">
                    {activeVols.map((v) => {
                      const freePct =
                        v.used_pct !== null && v.used_pct !== undefined
                          ? 100 - v.used_pct
                          : null;
                      return (
                        <div
                          key={v.volume_uid}
                          className="rounded-[4px] border border-slate-200 bg-slate-50 p-3 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold text-[#15283c]">
                              {v.drive_letter ?? "?"}: {v.label ? `(${v.label})` : ""}
                            </span>
                            <StatusBadge status={v.health_status ?? "UNKNOWN"} />
                          </div>
                          <div className="mt-2 grid grid-cols-2 gap-1 text-[11px] text-[#58718a]">
                            <span>FS: {v.filesystem ?? "N/A"}</span>
                            <span>
                              Free: {formatBytes(v.free_bytes)} ({formatMetric(freePct, "%", 1)})
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </BezelCard>

              {report?.possible_causes?.length ? (
                <BezelCard innerClassName="p-5">
                  <h3 className="mb-3 flex items-center gap-2 border-b border-slate-100 pb-2 text-sm font-semibold text-[#15283c]">
                    <Warning size={16} className="text-[#ff9800]" />
                    Possible Causes
                  </h3>
                  <ul className="space-y-2 text-xs text-[#58718a]">
                    {report.possible_causes.map((cause, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <Warning size={14} className="mt-0.5 shrink-0 text-[#ff9800]" />
                        <span>{cause}</span>
                      </li>
                    ))}
                  </ul>
                </BezelCard>
              ) : null}

              {report?.recommendations?.length ? (
                <BezelCard innerClassName="p-5">
                  <h3 className="mb-3 flex items-center gap-2 border-b border-slate-100 pb-2 text-sm font-semibold text-[#15283c]">
                    <Info size={16} className="text-[#2196f3]" />
                    Recommended Actions
                  </h3>
                  <ul className="space-y-2 text-xs text-[#58718a]">
                    {report.recommendations.map((rec, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <Warning size={14} className="mt-0.5 shrink-0 text-[#ff9800]" />
                        <span>{rec}</span>
                      </li>
                    ))}
                  </ul>
                </BezelCard>
              ) : null}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
