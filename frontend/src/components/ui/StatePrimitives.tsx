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
      className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide uppercase ${tone.badge}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${tone.dot} ${pulse ? "animate-pulse" : ""}`}
      />
      <span>{label}</span>
    </span>
  );
}

export function SkeletonBlock({ className = "h-24 w-full" }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded-[6px] bg-slate-200/70 ${className}`}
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
      className="flex flex-wrap items-center justify-between gap-4 rounded-[6px] border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
    >
      <div className="flex items-start gap-3">
        <WarningCircle size={18} weight="fill" className="mt-0.5 shrink-0 text-[#ff5722]" />
        <div>
          <p className="font-semibold text-rose-900">{title}</p>
          <p className="text-xs text-rose-700">{message}</p>
        </div>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-[4px] bg-[#ff5722] px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-[#e64a19] active:scale-[0.98]"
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
    <div className="flex flex-col items-center justify-center rounded-[6px] border border-dashed border-slate-300 bg-slate-50/70 px-6 py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-white text-[#58718a] shadow-sm ring-1 ring-slate-200">
        {icon}
      </div>
      <h3 className="text-sm font-semibold text-[#15283c]">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-[#58718a]">{description}</p>
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
