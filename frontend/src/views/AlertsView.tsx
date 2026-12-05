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
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="text-lg font-semibold text-[#15283c]">
            Issues &amp; Recommended Actions
          </h1>
          <p className="text-xs text-[#58718a]">
            Clear explanations and safe next steps for anything that needs your attention.
          </p>
        </div>

        {/* Pluto Lifecycle Tabs */}
        <div className="flex flex-wrap gap-1.5 rounded-[6px] border border-[#e6ebf1] bg-white p-1.5 shadow-sm">
          {TABS.map((t) => {
            const isActive = tab === t;
            return (
              <button
                key={t}
                type="button"
                onClick={() => setTab(t)}
                className={`flex items-center gap-2 rounded-[4px] px-3.5 py-1.5 text-xs font-medium transition ${
                  isActive
                    ? "bg-[#15283c] text-white"
                    : "text-[#58718a] hover:bg-slate-100 hover:text-[#15283c]"
                }`}
              >
                <span>{t}</span>
                <span
                  className={`font-mono text-[10px] tabular-nums ${
                    isActive ? "text-[#1ed085]" : "text-[#58718a]"
                  }`}
                >
                  {counts[t]}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={onRefresh} /> : null}
      {actionError ? <ErrorBanner title="Alert action failed" message={actionError} /> : null}

      {actionNotice ? (
        <div
          role="status"
          aria-live="polite"
          className="flex flex-wrap items-center justify-between gap-3 rounded-[6px] border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800"
        >
          <span>{actionNotice}</span>
          <button
            type="button"
            onClick={() => setActionNotice(null)}
            className="text-xs font-semibold underline-offset-2 hover:underline"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {loading && alerts.length === 0 ? (
        <div className="space-y-3">
          <SkeletonBlock className="h-32" />
          <SkeletonBlock className="h-32" />
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck size={22} weight="regular" className="text-[#1ed085]" />}
          title={tab === "ACTIVE" ? "All clear — no active drive issues" : `No ${tab.toLowerCase()} alerts`}
          description="Your drives are running smoothly with no matching alerts in this view."
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((alert) => {
            const isBusy = busyKey === alert.alert_key;
            const isActive = alert.status.toUpperCase() === "ACTIVE";
            const isAck = alert.status.toUpperCase() === "ACKNOWLEDGED";
            const isExpanded = Boolean(expandedKeys[alert.alert_key]);
            const human = translateAlert(alert);
            const isCrit = alert.severity.toUpperCase() === "CRITICAL";

            return (
              <BezelCard
                key={alert.alert_key}
                innerClassName={`border-l-4 ${
                  isCrit ? "border-l-[#ff5722]" : "border-l-[#ff9800]"
                } p-5`}
              >
                <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={alert.severity} />
                      <StatusBadge status={alert.status} />
                      {alert.drive_letter ? (
                        <span className="rounded-[4px] bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-[#15283c]">
                          Drive {alert.drive_letter}:
                        </span>
                      ) : null}
                      {alert.occurrence_count > 1 ? (
                        <span className="rounded-[4px] bg-amber-50 px-2 py-0.5 font-mono text-[11px] font-medium text-amber-800">
                          {alert.occurrence_count}x occurrences
                        </span>
                      ) : null}
                    </div>

                    <h2 className="text-base font-semibold text-[#15283c]">{human.title}</h2>
                    <p className="text-xs leading-relaxed text-[#58718a]">{human.explanation}</p>
                    <p className="text-xs font-medium text-[#15283c]">
                      Recommended next step: <span className="font-normal text-[#58718a]">{human.nextStep}</span>
                    </p>

                    <div className="flex flex-wrap items-center gap-4 pt-1 font-mono text-[11px] text-[#58718a]">
                      <span>First seen: {formatUtcToLocal(alert.first_seen_utc)}</span>
                      <span>Last seen: {formatUtcToLocal(alert.last_seen_utc)}</span>
                    </div>

                    <button
                      type="button"
                      onClick={() => toggleEvidence(alert.alert_key)}
                      className="inline-flex items-center gap-1 pt-1 text-xs font-semibold text-[#2196f3] hover:text-[#15283c]"
                    >
                      {isExpanded ? <CaretUp size={13} /> : <CaretDown size={13} />}
                      {isExpanded ? "Hide technical evidence" : "Show technical evidence"}
                    </button>

                    {isExpanded ? (
                      <div className="mt-2 rounded-[4px] border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] text-[#58718a]">
                        <div>Key: {alert.alert_key}</div>
                        <div>Category: {alert.category}</div>
                        <div>Raw message: {alert.message}</div>
                      </div>
                    ) : null}
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    {isActive ? (
                      <>
                        <HapticButton
                          variant="secondary"
                          disabled={isBusy}
                          onClick={() => handleAcknowledge(alert.alert_key)}
                          icon={<Check size={13} weight="bold" />}
                        >
                          Acknowledge
                        </HapticButton>
                        <HapticButton
                          variant="secondary"
                          disabled={isBusy}
                          onClick={() => handleSnooze(alert.alert_key)}
                          icon={<Clock size={13} weight="bold" />}
                        >
                          Snooze 24h
                        </HapticButton>
                      </>
                    ) : null}
                    {isActive || isAck ? (
                      <HapticButton
                        variant="primary"
                        disabled={isBusy}
                        onClick={() => handleResolve(alert.alert_key)}
                        icon={<CheckCircle size={13} weight="bold" />}
                      >
                        Mark Resolved
                      </HapticButton>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#1ed085]">
                        <BellRinging size={14} />
                        Resolved
                      </span>
                    )}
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
