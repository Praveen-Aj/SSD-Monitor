import { useState } from "react";
import {
  BellRinging,
  ClockCounterClockwise,
  HardDrives,
  Pulse,
  SlidersHorizontal,
} from "@phosphor-icons/react";
import type { WorkerStatus } from "../types/api";

export type NavRoute = "overview" | "diagnostics" | "events" | "alerts" | "settings";

interface FloatingNavProps {
  activeRoute: NavRoute;
  onNavigate: (route: NavRoute) => void;
  workers: WorkerStatus[];
  activeAlertCount: number;
}

const NAV_ITEMS: Array<{
  id: NavRoute;
  label: string;
  icon: typeof Pulse;
}> = [
  { id: "overview", label: "Overview", icon: Pulse },
  { id: "diagnostics", label: "Drive Health", icon: HardDrives },
  { id: "events", label: "Activity Log", icon: ClockCounterClockwise },
  { id: "alerts", label: "Alerts", icon: BellRinging },
  { id: "settings", label: "Settings", icon: SlidersHorizontal },
];

export function FloatingNav({
  activeRoute,
  onNavigate,
  workers,
  activeAlertCount,
}: FloatingNavProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const runningCount = workers.filter((w) => w.running).length;
  const erroredCount = workers.filter((w) => Boolean(w.last_error)).length;
  const heartbeatColor =
    workers.length === 0
      ? "bg-zinc-500"
      : erroredCount > 0
        ? "bg-amber-400"
        : runningCount > 0
          ? "bg-emerald-400"
          : "bg-rose-400";

  return (
    <>
      <header className="sticky top-4 z-40 mx-auto w-full max-w-[1400px] px-4">
        <nav
          aria-label="Primary navigation"
          className="mx-auto flex max-w-full items-center justify-between gap-2 rounded-full border border-white/10 bg-[#09090B]/85 p-1.5 shadow-[0_20px_50px_-15px_rgba(0,0,0,0.85)] backdrop-blur-xl md:max-w-fit md:gap-2 lg:gap-4"
        >
          {/* Brand mark */}
          <button
            type="button"
            onClick={() => onNavigate("overview")}
            className="flex items-center gap-2.5 rounded-full py-1.5 pl-3 pr-2 text-left transition hover:bg-white/[0.04]"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-emerald-500/15 ring-1 ring-emerald-500/30">
              <span className={`h-2 w-2 rounded-full ${heartbeatColor} animate-pulse-soft`} />
            </span>
            <span className="whitespace-nowrap text-xs font-semibold tracking-tight text-zinc-100">
              SSD Monitor
            </span>
          </button>

          {/* Desktop pill routes */}
          <div className="hidden items-center gap-0.5 md:flex lg:gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeRoute === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onNavigate(item.id)}
                  className={`relative flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-xs font-medium transition-all duration-300 ease-[cubic-bezier(0.32,0.72,0,1)] active:scale-[0.98] lg:gap-2 lg:px-3.5 ${
                    isActive
                      ? "bg-white/10 text-zinc-50 shadow-[inset_0_1px_0_rgba(255,255,255,0.14)]"
                      : "text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200"
                  }`}
                >
                  <Icon size={15} weight="regular" className="shrink-0" />
                  <span className="whitespace-nowrap">{item.label}</span>
                  {item.id === "alerts" && activeAlertCount > 0 ? (
                    <span className="ml-0.5 rounded-full bg-rose-500/20 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-rose-300 ring-1 ring-rose-500/30">
                      {activeAlertCount}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </div>

          {/* Live monitoring status pill */}
          <div className="hidden items-center gap-2 rounded-full border border-white/[0.07] bg-white/[0.03] px-3 py-1.5 lg:flex">
            <span className={`h-1.5 w-1.5 rounded-full ${heartbeatColor}`} />
            <span className="whitespace-nowrap text-[11px] font-medium text-zinc-300">
              {erroredCount > 0 ? "Check Status" : runningCount > 0 ? "Monitoring Active" : "Paused"}
            </span>
          </div>

          {/* Mobile hamburger button with fluid X morph */}
          <button
            type="button"
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((prev) => !prev)}
            className="relative flex h-9 w-9 items-center justify-center rounded-full bg-white/[0.06] text-zinc-200 ring-1 ring-white/10 md:hidden"
          >
            <span
              className={`absolute h-[1.5px] w-4 bg-current transition-transform duration-300 ease-[cubic-bezier(0.32,0.72,0,1)] ${
                mobileOpen ? "translate-y-0 rotate-45" : "-translate-y-1.5"
              }`}
            />
            <span
              className={`absolute h-[1.5px] w-4 bg-current transition-opacity duration-200 ${
                mobileOpen ? "opacity-0" : "opacity-100"
              }`}
            />
            <span
              className={`absolute h-[1.5px] w-4 bg-current transition-transform duration-300 ease-[cubic-bezier(0.32,0.72,0,1)] ${
                mobileOpen ? "translate-y-0 -rotate-45" : "translate-y-1.5"
              }`}
            />
          </button>
        </nav>
      </header>

      {/* Mobile full-screen glass overlay */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-30 flex flex-col justify-center bg-[#050505]/92 px-6 backdrop-blur-3xl md:hidden">
          <div className="mx-auto flex w-full max-w-sm flex-col gap-3">
            {NAV_ITEMS.map((item, idx) => {
              const Icon = item.icon;
              const isActive = activeRoute === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  style={{ animationDelay: `${idx * 45}ms` }}
                  onClick={() => {
                    onNavigate(item.id);
                    setMobileOpen(false);
                  }}
                  className={`animate-fade-up flex items-center justify-between rounded-2xl border px-5 py-4 text-left text-base font-medium transition ${
                    isActive
                      ? "border-emerald-500/30 bg-emerald-500/10 text-zinc-50"
                      : "border-white/10 bg-white/[0.03] text-zinc-300"
                  }`}
                >
                  <span className="flex items-center gap-3">
                    <Icon size={20} weight="regular" />
                    {item.label}
                  </span>
                  {item.id === "alerts" && activeAlertCount > 0 ? (
                    <span className="rounded-full bg-rose-500/20 px-2 py-0.5 font-mono text-xs tabular-nums text-rose-300">
                      {activeAlertCount}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </div>
        </div>
      ) : null}
    </>
  );
}
