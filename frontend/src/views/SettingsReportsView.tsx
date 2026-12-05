import { useEffect, useState } from "react";
import {
  CheckCircle,
  DownloadSimple,
  FileCsv,
  FileHtml,
  FloppyDisk,
  Pulse,
  SlidersHorizontal,
} from "@phosphor-icons/react";
import { apiClient } from "../api/client";
import type { AppSettings, ReportFile, SystemHealth } from "../types/api";
import { formatBytes, formatUtcToLocal } from "../utils/format";
import { BezelCard } from "../components/ui/BezelCard";
import { HapticButton } from "../components/ui/HapticButton";
import {
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "../components/ui/StatePrimitives";

export function SettingsReportsView() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [reports, setReports] = useState<ReportFile[]>([]);
  const [sysHealth, setSysHealth] = useState<SystemHealth | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, r, h] = await Promise.all([
        apiClient.getSettings(),
        apiClient.getReports(),
        apiClient.getSystemHealth(),
      ]);
      setSettings(s);
      setReports(r);
      setSysHealth(h);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load settings and reports.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setError(null);
    setNotice(null);

    if (settings.thresholds.capacity.critical_pct >= settings.thresholds.capacity.warning_pct) {
      setError("Free capacity critical (%) must be strictly less than warning (%).");
      return;
    }
    if (settings.thresholds.temperature.critical_c <= settings.thresholds.temperature.warning_c) {
      setError("Temperature critical (C) must be strictly greater than warning (C).");
      return;
    }

    setSaving(true);
    try {
      const updated = await apiClient.updateSettings(settings);
      setSettings(updated);
      setNotice("Settings validated and saved to config.json.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleGenerate = async (kind: "csv" | "html" | "both") => {
    setGenerating(true);
    setError(null);
    setNotice(null);
    try {
      await apiClient.generateReport(kind);
      const updatedReports = await apiClient.getReports();
      setReports(updatedReports);
      setNotice(`Generated ${kind.toUpperCase()} report successfully.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate report.");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <section className="space-y-8 animate-fade-up">
      <div>
        <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-[10px] font-medium uppercase tracking-[0.2em] text-zinc-400">
          <SlidersHorizontal size={12} weight="regular" className="text-emerald-400" />
          Settings & Reports
        </span>
        <h1 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-50">
          Preferences & health reports
        </h1>
      </div>

      {error ? <ErrorBanner message={error} onRetry={loadAll} /> : null}
      {notice ? (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-2 rounded-2xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200"
        >
          <CheckCircle size={16} weight="regular" />
          <span>{notice}</span>
        </div>
      ) : null}

      {/* Settings Form (Primary Configuration) */}
      {settings ? (
        <form onSubmit={handleSaveSettings}>
          <BezelCard innerClassName="p-6">
            <div className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-white/[0.06] pb-4">
              <div>
                <h2 className="text-sm font-semibold text-zinc-100">Monitoring configuration</h2>
                <p className="text-xs text-zinc-500">
                  Essential error logging to logs/error.log is permanently enforced and cannot be disabled.
                </p>
              </div>
              <HapticButton
                type="submit"
                disabled={saving}
                icon={<FloppyDisk size={14} weight="regular" />}
              >
                {saving ? "Saving..." : "Save configuration"}
              </HapticButton>
            </div>

            <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
              {/* Monitoring Pace Presets + Optional Raw Intervals */}
              <div className="space-y-3">
                <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-400">
                  Monitoring pace
                </h3>
                <div className="space-y-2">
                  {(
                    [
                      {
                        label: "Standard (Recommended)",
                        desc: "Balanced checks every 15–60s",
                        vals: { availability: 15, disk: 30, events: 10, filesystem: 60, smart: 300 },
                      },
                      {
                        label: "Battery Saver",
                        desc: "Lighter polling for laptop battery",
                        vals: { availability: 30, disk: 60, events: 20, filesystem: 120, smart: 600 },
                      },
                      {
                        label: "Intensive",
                        desc: "Faster event & temperature tracking",
                        vals: { availability: 10, disk: 15, events: 5, filesystem: 30, smart: 120 },
                      },
                    ] as const
                  ).map((preset) => {
                    const isSelected =
                      settings.intervals.disk === preset.vals.disk &&
                      settings.intervals.events === preset.vals.events;
                    return (
                      <button
                        key={preset.label}
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() =>
                          setSettings({
                            ...settings,
                            intervals: { ...settings.intervals, ...preset.vals },
                          })
                        }
                        className={`w-full rounded-xl border px-3.5 py-2.5 text-left transition ${
                          isSelected
                            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-100"
                            : "border-white/[0.06] bg-white/[0.02] text-zinc-300 hover:bg-white/[0.05]"
                        }`}
                      >
                        <p className="text-xs font-medium">{preset.label}</p>
                        <p className="text-[11px] text-zinc-400">{preset.desc}</p>
                      </button>
                    );
                  })}
                </div>

                {showAdvanced ? (
                  <div className="space-y-2 border-t border-white/[0.06] pt-3">
                    {(
                      [
                        ["availability", "Availability (s)"],
                        ["disk", "Disk status (s)"],
                        ["events", "Windows events (s)"],
                        ["filesystem", "Filesystem (s)"],
                        ["smart", "SMART counters (s)"],
                      ] as const
                    ).map(([key, label]) => (
                      <div key={key} className="flex flex-col gap-1">
                        <label
                          htmlFor={`int-${key}`}
                          className="text-[11px] text-zinc-400"
                        >
                          {label}
                        </label>
                        <input
                          id={`int-${key}`}
                          type="number"
                          min={5}
                          max={86400}
                          value={settings.intervals[key]}
                          onChange={(e) =>
                            setSettings({
                              ...settings,
                              intervals: {
                                ...settings.intervals,
                                [key]: Number(e.target.value),
                              },
                            })
                          }
                          className="rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs tabular-nums text-zinc-100 outline-none focus:border-emerald-500/50"
                        />
                        <span className="text-[10px] text-zinc-500">Range: 5–86400 s</span>
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>

              {/* Thresholds */}
              <div className="space-y-3">
                <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-400">
                  Health thresholds
                </h3>
                <div className="flex flex-col gap-1">
                  <label htmlFor="cap-warn" className="text-[11px] text-zinc-400">
                    Free capacity warning (%)
                  </label>
                  <input
                    id="cap-warn"
                    type="number"
                    min={1}
                    max={99}
                    value={settings.thresholds.capacity.warning_pct}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        thresholds: {
                          ...settings.thresholds,
                          capacity: {
                            ...settings.thresholds.capacity,
                            warning_pct: Number(e.target.value),
                          },
                        },
                      })
                    }
                    className="rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs tabular-nums text-zinc-100 outline-none focus:border-emerald-500/50"
                  />
                  <span className="text-[10px] text-zinc-500">1–99% (must exceed critical %)</span>
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor="cap-crit" className="text-[11px] text-zinc-400">
                    Free capacity critical (%)
                  </label>
                  <input
                    id="cap-crit"
                    type="number"
                    min={1}
                    max={99}
                    value={settings.thresholds.capacity.critical_pct}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        thresholds: {
                          ...settings.thresholds,
                          capacity: {
                            ...settings.thresholds.capacity,
                            critical_pct: Number(e.target.value),
                          },
                        },
                      })
                    }
                    className="rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs tabular-nums text-zinc-100 outline-none focus:border-emerald-500/50"
                  />
                  <span className="text-[10px] text-zinc-500">1–99% (must be below warning %)</span>
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor="temp-warn" className="text-[11px] text-zinc-400">
                    Temperature warning (C)
                  </label>
                  <input
                    id="temp-warn"
                    type="number"
                    min={20}
                    max={110}
                    value={settings.thresholds.temperature.warning_c}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        thresholds: {
                          ...settings.thresholds,
                          temperature: {
                            ...settings.thresholds.temperature,
                            warning_c: Number(e.target.value),
                          },
                        },
                      })
                    }
                    className="rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs tabular-nums text-zinc-100 outline-none focus:border-emerald-500/50"
                  />
                  <span className="text-[10px] text-zinc-500">20–110 °C (must be below critical °C)</span>
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor="temp-crit" className="text-[11px] text-zinc-400">
                    Temperature critical (C)
                  </label>
                  <input
                    id="temp-crit"
                    type="number"
                    min={20}
                    max={120}
                    value={settings.thresholds.temperature.critical_c}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        thresholds: {
                          ...settings.thresholds,
                          temperature: {
                            ...settings.thresholds.temperature,
                            critical_c: Number(e.target.value),
                          },
                        },
                      })
                    }
                    className="rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs tabular-nums text-zinc-100 outline-none focus:border-emerald-500/50"
                  />
                  <span className="text-[10px] text-zinc-500">20–120 °C (must exceed warning °C)</span>
                </div>
              </div>

              {/* Notifications & Retention */}
              <div className="space-y-3">
                <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-400">
                  Notifications & retention
                </h3>
                <div className="flex flex-col gap-1">
                  <label htmlFor="ret-days" className="text-[11px] text-zinc-400">
                    Database retention (days)
                  </label>
                  <input
                    id="ret-days"
                    type="number"
                    min={7}
                    max={3650}
                    value={settings.retention_days}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        retention_days: Number(e.target.value),
                      })
                    }
                    className="rounded-xl border border-white/10 bg-[#050505] px-3 py-2 font-mono text-xs tabular-nums text-zinc-100 outline-none focus:border-emerald-500/50"
                  />
                  <span className="text-[10px] text-zinc-500">Range: 7–3650 days</span>
                </div>

                {(
                  [
                    ["enabled", "Enable notifications"],
                    ["toast_on_critical", "Windows toast on critical"],
                    ["toast_on_warning", "Windows toast on warning"],
                  ] as const
                ).map(([key, label]) => (
                  <label
                    key={key}
                    className="flex cursor-pointer items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-2.5 text-xs text-zinc-200"
                  >
                    <span>{label}</span>
                    <input
                      type="checkbox"
                      checked={Boolean(settings.notifications[key])}
                      onChange={(e) =>
                        setSettings({
                          ...settings,
                          notifications: {
                            ...settings.notifications,
                            [key]: e.target.checked,
                          },
                        })
                      }
                      className="h-4 w-4 accent-emerald-500"
                    />
                  </label>
                ))}
              </div>
            </div>
          </BezelCard>
        </form>
      ) : null}

      {/* Backend Health + Reports */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <BezelCard className="lg:col-span-4" innerClassName="p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-zinc-100">Protection status</h2>
            <StatusBadge status={sysHealth?.db_ok ? "OK" : "UNKNOWN"} />
          </div>
          <p className="mt-2 text-xs leading-relaxed text-zinc-400">
            Local monitoring and history database are running normally on C:.
          </p>
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="mt-4 text-xs font-medium text-zinc-400 underline-offset-2 hover:text-zinc-200 hover:underline"
          >
            {showAdvanced ? "Hide system diagnostics" : "System & database diagnostics"}
          </button>
          {showAdvanced ? (
            loading && !sysHealth ? (
              <SkeletonBlock className="mt-4 h-32" />
            ) : sysHealth ? (
              <dl className="mt-4 space-y-2.5 border-t border-white/[0.06] pt-3 text-xs">
                <div className="flex justify-between border-b border-white/[0.05] pb-2">
                  <dt className="text-zinc-500">API Status</dt>
                  <dd className="font-mono text-zinc-200">{sysHealth.status}</dd>
                </div>
                <div className="flex justify-between border-b border-white/[0.05] pb-2">
                  <dt className="text-zinc-500">Database</dt>
                  <dd className="font-mono text-zinc-200">
                    {sysHealth.db_ok ? "WAL OK" : "Error"}
                  </dd>
                </div>
                <div className="flex justify-between border-b border-white/[0.05] pb-2">
                  <dt className="text-zinc-500">Integrity</dt>
                  <dd className="font-mono text-zinc-200">
                    {sysHealth.db_detail ?? "Verified"}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-zinc-500">Server Time</dt>
                  <dd className="font-mono tabular-nums text-zinc-300">
                    {formatUtcToLocal(sysHealth.timestamp_utc)}
                  </dd>
                </div>
              </dl>
            ) : null
          ) : null}
        </BezelCard>

        <BezelCard className="lg:col-span-8" innerClassName="p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">Exported reports</h2>
              <p className="text-xs text-zinc-500">
                Reports are written strictly to local reports/ (never to E: or F:).
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <HapticButton
                variant="secondary"
                disabled={generating}
                onClick={() => handleGenerate("csv")}
                icon={<FileCsv size={14} weight="regular" />}
              >
                CSV
              </HapticButton>
              <HapticButton
                variant="primary"
                disabled={generating}
                onClick={() => handleGenerate("both")}
                icon={<FileHtml size={14} weight="regular" />}
              >
                {generating ? "Generating..." : "Generate CSV + HTML"}
              </HapticButton>
            </div>
          </div>

          {reports.length === 0 ? (
            <EmptyState
              icon={<Pulse size={20} weight="light" />}
              title="No reports generated yet"
              description="Generate a daily CSV summary or self-contained HTML health report."
            />
          ) : (
            <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
              {reports.map((rep) => (
                <div
                  key={rep.filename}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-2.5 text-xs"
                >
                  <div>
                    <p className="font-mono font-medium text-zinc-200">{rep.filename}</p>
                    <p className="font-mono text-[11px] tabular-nums text-zinc-500">
                      {formatBytes(rep.size_bytes)} · {formatUtcToLocal(rep.modified_utc ?? rep.created_utc)}
                    </p>
                  </div>
                  <a
                    href={apiClient.getReportDownloadUrl(rep.filename)}
                    download={rep.filename}
                    className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.05] px-3 py-1.5 text-xs font-medium text-zinc-200 transition hover:bg-white/10"
                  >
                    <DownloadSimple size={13} weight="regular" />
                    <span>Download</span>
                  </a>
                </div>
              ))}
            </div>
          )}
        </BezelCard>
      </div>
    </section>
  );
}
