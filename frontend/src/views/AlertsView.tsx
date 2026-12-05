import { useState } from "react";
import {
  BellRinging,
  CaretDown,
  CaretUp,
  Check,
  CheckCircle,
  Clock,
  ShieldCheck,
} from "@phosphor-icons/react";
import { apiClient } from "../api/client";
import type { AlertItem } from "../types/api";
import { formatUtcToLocal } from "../utils/format";
import { translateAlert } from "../utils/plainEnglish";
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
  const [expandedKeys, setExpandedKeys] = useState<Record<string, boolean>>({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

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
    setActionNotice(null);
    try {
      await apiClient.acknowledgeAlert(alertKey);
      await onRefresh();
      setActionNotice("Alert acknowledged. Switch to ACKNOWLEDGED tab to review or resolve.");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to acknowledge alert.");
    } finally {
      setBusyKey(null);
    }
  };

  const handleSnooze = async (alertKey: string) => {
    setBusyKey(alertKey);
    setActionError(null);
    setActionNotice(null);
    try {
      await apiClient.snoozeAlert(alertKey, 24);
      await onRefresh();
      setActionNotice("Alert snoozed for 24 hours.");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to snooze alert.");
    } finally {
      setBusyKey(null);
    }
  };

  const handleResolve = async (alertKey: string) => {
    setBusyKey(alertKey);
    setActionError(null);
    setActionNotice(null);
    try {
      await apiClient.resolveAlert(alertKey);
      await onRefresh();
      setActionNotice("Alert marked as resolved.");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to resolve alert.");
    } finally {
      setBusyKey(null);
    }
  };

  const toggleEvidence = (key: string) => {
    setExpandedKeys((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <section className="space-y-6 animate-fade-up">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-[10px] font-medium uppercase tracking-[0.2em] text-zinc-400">
            <BellRinging size={12} weight="regular" className="text-emerald-400" />
            Drive Alerts
          </span>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-50">
            Issues & recommended actions
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            Clear explanations and safe next steps for anything that needs your attention.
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
      {actionNotice ? (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center justify-between gap-3 rounded-2xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200"
        >
          <div className="flex items-center gap-2">
            <CheckCircle size={16} weight="regular" />
            <span>{actionNotice}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionNotice(null)}
            className="rounded-full border border-emerald-500/30 px-2.5 py-0.5 text-[11px] font-medium text-emerald-200 hover:bg-emerald-500/20"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {loading && alerts.length === 0 ? (
        <div className="space-y-4">
          <SkeletonBlock className="h-28" />
          <SkeletonBlock className="h-28" />
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck size={22} weight="light" />}
          title={`No ${tab.toLowerCase()} alerts`}
          description="Your drives are running smoothly with no matching alerts in this view."
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((alert) => {
            const isBusy = busyKey === alert.alert_key;
            const upperStatus = alert.status.toUpperCase();
            const copy = translateAlert(alert);
            const showTech = Boolean(expandedKeys[alert.alert_key]);
            return (
              <BezelCard key={alert.alert_key} innerClassName="p-5 md:p-6">
                <div className="flex flex-col justify-between gap-4 md:flex-row md:items-start">
                  <div className="flex-1 space-y-2.5">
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

                    <h2 className="text-base font-semibold text-zinc-100">{copy.title}</h2>
                    <p className="max-w-[75ch] text-xs leading-relaxed text-zinc-400">
                      {copy.explanation}
                    </p>

                    <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/[0.06] px-3.5 py-2.5 text-xs text-emerald-100">
                      <span className="font-semibold text-emerald-300">Recommended next step: </span>
                      {copy.nextStep}
                    </div>

                    <div className="flex flex-wrap items-center gap-x-5 gap-y-1 pt-1 font-mono text-[11px] tabular-nums text-zinc-500">
                      <span>First seen: {formatUtcToLocal(alert.first_seen_utc)}</span>
                      <span>Latest: {formatUtcToLocal(alert.last_seen_utc)}</span>
                      <button
                        type="button"
                        onClick={() => toggleEvidence(alert.alert_key)}
                        className="inline-flex items-center gap-1 font-sans text-[11px] font-medium text-zinc-400 underline-offset-2 hover:text-zinc-200 hover:underline"
                      >
                        {showTech ? <CaretUp size={12} /> : <CaretDown size={12} />}
                        <span>{showTech ? "Hide technical evidence" : "Technical evidence"}</span>
                      </button>
                    </div>

                    {showTech ? (
                      <div className="rounded-xl border border-white/[0.06] bg-[#050505] p-3 font-mono text-[11px] text-zinc-400">
                        <p className="text-zinc-500">Source: {copy.technicalTag}</p>
                        <p className="mt-1 whitespace-pre-wrap text-zinc-300">{alert.message}</p>
                      </div>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {upperStatus === "ACTIVE" ? (
                      <>
                        <HapticButton
                          variant="secondary"
                          disabled={isBusy}
                          onClick={() => handleSnooze(alert.alert_key)}
                          icon={<Clock size={14} weight="regular" />}
                        >
                          Snooze 24h
                        </HapticButton>
                        <HapticButton
                          variant="secondary"
                          disabled={isBusy}
                          onClick={() => handleAcknowledge(alert.alert_key)}
                          icon={<Check size={14} weight="regular" />}
                        >
                          Acknowledge
                        </HapticButton>
                      </>
                    ) : null}
                    {upperStatus !== "RESOLVED" ? (
                      <HapticButton
                        variant="primary"
                        disabled={isBusy}
                        onClick={() => handleResolve(alert.alert_key)}
                        icon={<CheckCircle size={14} weight="regular" />}
                      >
                        Mark Resolved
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
