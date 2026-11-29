import type { ReactNode } from "react";
import { WarningCircle } from "@phosphor-icons/react";
import { getStatusTone } from "../../utils/format";

export function StatusBadge({
  status,
  pulse = false,
}: {
  status: string | null | undefined;
  pulse?: boolean;
}) {
  const tone = getStatusTone(status);
  const label = (status ?? "UNKNOWN").toUpperCase();
  return (
    <span
      className={`inline-flex shrink-0 whitespace-nowrap items-center gap-2 rounded-full border px-2.5 py-1 text-[11px] font-medium tracking-wide uppercase ${tone.badge}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${tone.dot} ${pulse ? "animate-pulse-soft" : ""}`}
      />
      <span>{label}</span>
    </span>
  );
}

export function SkeletonBlock({ className = "h-24 w-full" }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded-2xl bg-white/[0.04] ring-1 ring-white/[0.05] ${className}`}
    />
  );
}

export function ErrorBanner({
  title = "Request failed",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200"
    >
      <div className="flex items-start gap-3">
        <WarningCircle size={18} weight="regular" className="mt-0.5 shrink-0 text-rose-400" />
        <div>
          <p className="font-medium text-rose-100">{title}</p>
          <p className="text-xs text-rose-200/80">{message}</p>
        </div>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-full border border-rose-400/30 bg-rose-500/15 px-3.5 py-1.5 text-xs font-medium text-rose-100 transition hover:bg-rose-500/25 active:scale-[0.98]"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/10 bg-white/[0.015] px-6 py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-white/[0.05] text-zinc-400 ring-1 ring-white/10">
        {icon}
      </div>
      <h3 className="text-sm font-semibold text-zinc-200">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-zinc-400">{description}</p>
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
