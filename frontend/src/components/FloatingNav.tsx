import { useState } from "react";
import {
  BellRinging,
  ClockCounterClockwise,
  HardDrives,
  List,
  Pulse,
  Question,
  SlidersHorizontal,
  X,
} from "@phosphor-icons/react";
import type { WorkerStatus } from "../types/api";

export type NavRoute = "overview" | "diagnostics" | "events" | "alerts" | "settings";

interface FloatingNavProps {
  activeRoute: NavRoute;
  onNavigate: (route: NavRoute) => void;
  workers: WorkerStatus[];
  activeAlertCount: number;
  sidebarCollapsed?: boolean;
  onToggleSidebar?: () => void;
}

const NAV_ITEMS: Array<{
  id: NavRoute;
  label: string;
  icon: typeof Pulse;
  iconColor: string;
}> = [
  { id: "overview", label: "Dashboard", icon: Pulse, iconColor: "text-[#ff9800]" },
  { id: "diagnostics", label: "Drive Health", icon: HardDrives, iconColor: "text-[#2196f3]" },
  { id: "events", label: "Activity Log", icon: ClockCounterClockwise, iconColor: "text-[#9c27b0]" },
  { id: "alerts", label: "Alerts", icon: BellRinging, iconColor: "text-[#e91e63]" },
  { id: "settings", label: "Settings & Reports", icon: SlidersHorizontal, iconColor: "text-[#ff5722]" },
];

export function FloatingNav({
  activeRoute,
  onNavigate,
  workers,
  activeAlertCount,
  sidebarCollapsed = false,
  onToggleSidebar,
}: FloatingNavProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const runningCount = workers.filter((w) => w.running).length;
  const erroredCount = workers.filter((w) => Boolean(w.last_error)).length;
  const statusLabel =
    workers.length === 0
      ? "Connecting"
      : erroredCount > 0
        ? "Degraded"
        : runningCount > 0
          ? "Online"
          : "Paused";
  const statusDot =
    workers.length === 0
      ? "bg-slate-400"
      : erroredCount > 0
        ? "bg-[#ff9800]"
        : runningCount > 0
          ? "bg-[#1ed085]"
          : "bg-[#ff5722]";

  const handleNavClick = (route: NavRoute) => {
    onNavigate(route);
    setMobileOpen(false);
  };

  return (
    <>
      {/* Fixed Pluto Topbar */}
      <header
        className={`fixed inset-x-0 top-0 z-30 flex h-[60px] items-center justify-between bg-[#15283c] text-white shadow-sm transition-all duration-300 ${
          sidebarCollapsed ? "lg:pl-[80px]" : "lg:pl-[260px]"
        }`}
      >
        <div className="flex items-center">
          {/* Orange sidebar toggle button (desktop collapse / mobile drawer) */}
          <button
            type="button"
            aria-label={mobileOpen ? "Close menu" : "Toggle sidebar"}
            onClick={() => {
              if (window.innerWidth < 1024) {
                setMobileOpen((v) => !v);
              } else {
                onToggleSidebar?.();
              }
            }}
            className="flex h-[60px] w-[62px] items-center justify-center bg-[#ff5722] text-white transition hover:bg-[#e64a19]"
          >
            {mobileOpen ? <X size={20} weight="bold" /> : <List size={22} weight="bold" />}
          </button>

          {/* Brand mark */}
          <button
            type="button"
            onClick={() => handleNavClick("overview")}
            className="flex items-center gap-2.5 px-4 py-2 text-left transition hover:opacity-90"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-full border-2 border-[#ff5722] bg-[#214162]">
              <span className={`h-2.5 w-2.5 rounded-full ${statusDot}`} />
            </span>
            <span className="text-lg font-bold tracking-tight text-white">SSD Monitor</span>
          </button>
        </div>

        {/* Right topbar icons & status chip */}
        <div className="flex items-center gap-2 pr-0">
          <button
            type="button"
            aria-label="Open Alerts"
            onClick={() => handleNavClick("alerts")}
            className="relative flex h-9 w-9 items-center justify-center rounded-full text-white/90 transition hover:bg-white/10"
          >
            <BellRinging size={19} weight="regular" />
            {activeAlertCount > 0 ? (
              <span className="absolute -right-0.5 -top-0.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[#ff5722] px-1 text-[10px] font-semibold text-white">
                {activeAlertCount}
              </span>
            ) : null}
          </button>

          <button
            type="button"
            aria-label="Open Settings"
            onClick={() => handleNavClick("settings")}
            className="hidden h-9 w-9 items-center justify-center rounded-full text-white/90 transition hover:bg-white/10 sm:flex"
          >
            <Question size={19} weight="regular" />
          </button>

          <button
            type="button"
            onClick={() => handleNavClick("diagnostics")}
            className="ml-2 flex h-[60px] items-center gap-2.5 bg-[#ff5722] px-4 text-xs font-medium text-white transition hover:bg-[#e64a19]"
          >
            <span className={`h-2 w-2 rounded-full bg-white`} />
            <span className="hidden sm:inline">Local Telemetry</span>
          </button>
        </div>
      </header>

      {/* Mobile backdrop */}
      {mobileOpen ? (
        <div
          aria-hidden="true"
          onClick={() => setMobileOpen(false)}
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
        />
      ) : null}

      {/* Fixed Pluto Sidebar */}
      <aside
        aria-label="Primary navigation"
        className={`pluto-sidebar-bg fixed inset-y-0 left-0 z-40 flex flex-col text-white shadow-[0_0_8px_rgba(0,0,0,0.35)] transition-all duration-300 ${
          sidebarCollapsed ? "lg:w-[80px]" : "lg:w-[260px]"
        } ${mobileOpen ? "w-[260px] translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        {/* User / System Profile Block */}
        <div className="bg-[#214162]/95 px-5 py-4">
          <div className="flex items-center gap-3.5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full border-2 border-[#1ed085]/50 bg-[#15283c] text-white shadow-inner">
              <HardDrives size={22} weight="duotone" className="text-[#1ed085]" />
            </div>
            {!sidebarCollapsed || mobileOpen ? (
              <div className="min-w-0">
                <h6 className="truncate text-[15px] font-semibold text-white">Windows Host</h6>
                <p className="mt-0.5 flex items-center gap-1.5 text-xs font-medium text-[#1ed085]">
                  <span className={`h-2.5 w-2.5 rounded-full ${statusDot} animate-pulse`} />
                  <span>{statusLabel}</span>
                </p>
              </div>
            ) : null}
          </div>
        </div>

        {/* Section Header */}
        <div className="border-b border-[#ff5722] bg-[#15283c]/95 px-6 py-3.5">
          {!sidebarCollapsed || mobileOpen ? (
            <h4 className="text-sm font-medium tracking-wide text-white">General</h4>
          ) : (
            <h4 className="text-center text-xs font-semibold text-white">NAV</h4>
          )}
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto py-3">
          <ul className="space-y-0.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeRoute === item.id;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => handleNavClick(item.id)}
                    title={item.label}
                    className={`flex w-full items-center justify-between px-6 py-3.5 text-left text-[13.5px] font-normal transition ${
                      isActive
                        ? "bg-[#214162] font-medium text-white border-l-4 border-[#ff5722] pl-5"
                        : "text-white/85 hover:bg-white/[0.06] hover:text-white"
                    }`}
                  >
                    <span className="flex items-center gap-4">
                      <Icon size={19} weight={isActive ? "fill" : "regular"} className={`shrink-0 ${item.iconColor}`} />
                      {!sidebarCollapsed || mobileOpen ? (
                        <span className="whitespace-nowrap">{item.label}</span>
                      ) : null}
                    </span>
                    {item.id === "alerts" && activeAlertCount > 0 && (!sidebarCollapsed || mobileOpen) ? (
                      <span className="rounded-full bg-[#ff5722] px-2 py-0.5 text-[10px] font-semibold text-white">
                        {activeAlertCount}
                      </span>
                    ) : null}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        {/* Bottom worker summary */}
        {!sidebarCollapsed || mobileOpen ? (
          <div className="border-t border-white/10 bg-[#15283c]/90 px-6 py-3 text-[11px] text-white/65">
            {runningCount}/{workers.length || 0} workers active
          </div>
        ) : null}
      </aside>
    </>
  );
}
