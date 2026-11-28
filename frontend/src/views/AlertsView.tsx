import { useState } from "react";
import {
  BellRinging,
  Check,
  CheckCircle,
  ShieldCheck,
} from "@phosphor-icons/react";
import { apiClient } from "../api/client";
import type { AlertItem } from "../types/api";
import { formatUtcToLocal } from "../utils/format";
import { BezelCard } from "../components/ui/BezelCard";
import { HapticButton } from "../components/ui/HapticButton";
import {
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "../components/ui/StatePrimitives";

interface AlertsViewProps {
  alerts: AlertItem[];
  loading: boolean;
  error: string | null;
  onRefresh: () => Promise<void>;
}

const TABS = ["ACTIVE", "ACKNOWLEDGED", "RESOLVED", "ALL"] as const;

export function AlertsView({
  alerts,
  loading,
  error,
  onRefresh,
}: AlertsViewProps) {
  const [tab, setTab] = useState<(typeof TABS)[number]>("ACTIVE");
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const filtered =
    tab === "ALL"
      ? alerts
      : alerts.filter((a) => a.status.toUpperCase() === tab);

  const counts = {
    ACTIVE: alerts.filter((a) => a.status.toUpperCase() === "ACTIVE").length,
    ACKNOWLEDGED: alerts.filter((a) => a.status.toUpperCase() === "ACKNOWLEDGED").length,
    RESOLVED: alerts.filter((a) => a.status.toUpperCase() === "RESOLVED").length,
    ALL: alerts.length,
  };

  const handleAcknowledge = async (alertKey: string) => {
    setBusyKey(alertKey);
    setActionError(null);
    try {
      await apiClient.acknowledgeAlert(alertKey);
      await onRefresh();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to acknowledge alert.");
    } finally {
      setBusyKey(null);
    }
  };

  const handleResolve = async (alertKey: string) => {
    setBusyKey(alertKey);
    setActionError(null);
    try {
      await apiClient.resolveAlert(alertKey);
      await onRefresh();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to resolve alert.");
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <section className="space-y-6 animate-fade-up">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-[10px] font-medium uppercase tracking-[0.2em] text-zinc-400">
            <BellRinging size={12} weight="regular" className="text-emerald-400" />
            Incidents & Alerts
          </span>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-50">
            Deduplicated incident lifecycle
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            Repeated identical storage errors are grouped by alert key with occurrence counts and time windows.
          </p>
        </div>

        {/* Lifecycle Tabs */}
        <div className="flex flex-wrap gap-1.5 rounded-full border border-white/10 bg-white/[0.025] p-1">
          {TABS.map((t) => {
            const isActive = tab === t;
            return (
              <button
                key={t}
                type="button"
                onClick={() => setTab(t)}
                className={`flex items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-medium transition active:scale-[0.98] ${
                  isActive
                    ? "bg-white/10 text-zinc-50"
                    : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <span>{t}</span>
                <span className="font-mono text-[10px] tabular-nums text-zinc-400">
                  {counts[t]}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={onRefresh} /> : null}
      {actionError ? <ErrorBanner title="Action failed" message={actionError} /> : null}

      {loading && alerts.length === 0 ? (
        <div className="space-y-4">
          <SkeletonBlock className="h-28" />
          <SkeletonBlock className="h-28" />
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck size={22} weight="light" />}
          title={`No ${tab.toLowerCase()} incidents`}
          description="Storage thresholds, SMART counters, and Windows event monitors have no matching incidents in this state."
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((alert) => {
            const isBusy = busyKey === alert.alert_key;
            const upperStatus = alert.status.toUpperCase();
            return (
              <BezelCard key={alert.alert_key} innerClassName="p-5 md:p-6">
                <div className="flex flex-col justify-between gap-4 md:flex-row md:items-start">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <StatusBadge status={alert.severity} />
                      <StatusBadge status={alert.status} />
                      {alert.drive_letter ? (
                        <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 font-mono text-[11px] text-zinc-200">
                          Drive {alert.drive_letter}:
                        </span>
                      ) : null}
                      <span className="rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-0.5 font-mono text-[11px] tabular-nums text-zinc-300">
                        {alert.occurrence_count}x occurrences
                      </span>
                    </div>

                    <h2 className="text-base font-semibold text-zinc-100">{alert.title}</h2>
                    <p className="max-w-[75ch] text-xs leading-relaxed text-zinc-400">
                      {alert.message}
                    </p>

                    <div className="flex flex-wrap gap-x-5 gap-y-1 pt-1 font-mono text-[11px] tabular-nums text-zinc-500">
                      <span>Key: {alert.alert_key}</span>
                      <span>First seen: {formatUtcToLocal(alert.first_seen_utc)}</span>
                      <span>Last seen: {formatUtcToLocal(alert.last_seen_utc)}</span>
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    {upperStatus === "ACTIVE" ? (
                      <HapticButton
                        variant="secondary"
                        disabled={isBusy}
                        onClick={() => handleAcknowledge(alert.alert_key)}
                        icon={<Check size={13} weight="regular" />}
                      >
                        Acknowledge
                      </HapticButton>
                    ) : null}
                    {upperStatus !== "RESOLVED" ? (
                      <HapticButton
                        variant="primary"
                        disabled={isBusy}
                        onClick={() => handleResolve(alert.alert_key)}
                        icon={<CheckCircle size={13} weight="regular" />}
                      >
                        Resolve
                      </HapticButton>
                    ) : null}
                  </div>
                </div>
              </BezelCard>
            );
          })}
        </div>
      )}
    </section>
  );
}
