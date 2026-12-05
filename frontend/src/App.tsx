import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "./api/client";
import { FloatingNav, type NavRoute } from "./components/FloatingNav";
import { AlertsView } from "./views/AlertsView";
import { DriveDiagnosticsView } from "./views/DriveDiagnosticsView";
import { EventExplorerView } from "./views/EventExplorerView";
import { OverviewView } from "./views/OverviewView";
import { SettingsReportsView } from "./views/SettingsReportsView";
import type {
  AlertItem,
  DriveDevice,
  DriveHealthReport,
  VolumeInfo,
  WorkerStatus,
} from "./types/api";

const VALID_ROUTES: NavRoute[] = ["overview", "diagnostics", "events", "alerts", "settings"];

const ROUTE_TITLES: Record<NavRoute, string> = {
  overview: "Dashboard",
  diagnostics: "Drive Health",
  events: "Activity Log",
  alerts: "Alerts",
  settings: "Settings & Reports",
};

function parseRouteFromHash(): NavRoute {
  if (typeof window === "undefined") return "overview";
  const raw = window.location.hash.replace(/^#\/?/, "").split("?")[0] as NavRoute;
  return VALID_ROUTES.includes(raw) ? raw : "overview";
}

export function App() {
  const [route, setRouteState] = useState<NavRoute>(() => parseRouteFromHash());
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const setRoute = useCallback((next: NavRoute) => {
    setRouteState(next);
    if (typeof window !== "undefined") {
      const targetHash = `#/${next}`;
      if (window.location.hash !== targetHash) {
        window.location.hash = targetHash;
      }
    }
  }, []);

  useEffect(() => {
    const syncFromHash = () => setRouteState(parseRouteFromHash());
    window.addEventListener("hashchange", syncFromHash);
    window.addEventListener("popstate", syncFromHash);
    return () => {
      window.removeEventListener("hashchange", syncFromHash);
      window.removeEventListener("popstate", syncFromHash);
    };
  }, []);

  const [selectedDriveUid, setSelectedDriveUid] = useState<string | null>(null);
  const [drives, setDrives] = useState<DriveDevice[]>([]);
  const [volumes, setVolumes] = useState<VolumeInfo[]>([]);
  const [healthMap, setHealthMap] = useState<Record<string, DriveHealthReport>>({});
  const [workers, setWorkers] = useState<WorkerStatus[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const inFlightRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  const refreshCore = useCallback(async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const [d, v, h, w, a] = await Promise.all([
        apiClient.getDrives(controller.signal),
        apiClient.getVolumes(controller.signal),
        apiClient.getAllHealthReports(controller.signal),
        apiClient.getWorkers(controller.signal),
        apiClient.getAlerts("ALL", controller.signal),
      ]);
      if (controller.signal.aborted) return;
      setDrives(d);
      setVolumes(v);
      setHealthMap(h);
      setWorkers(w);
      setAlerts(a);
      setError(null);
    } catch (err) {
      if (
        controller.signal.aborted ||
        (err instanceof Error && err.name === "AbortError")
      ) {
        return;
      }
      setError(
        err instanceof Error ? err.message : "Unable to reach SSD Monitor backend.",
      );
    } finally {
      inFlightRef.current = false;
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void refreshCore();
    const id = window.setInterval(() => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      void refreshCore();
    }, 15000);

    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        void refreshCore();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", onVisibilityChange);
      abortControllerRef.current?.abort();
    };
  }, [refreshCore]);

  const activeAlertCount = alerts.filter((a) => a.status.toUpperCase() === "ACTIVE").length;

  const handleSelectDrive = (uid: string) => {
    setSelectedDriveUid(uid);
    setRoute("diagnostics");
  };

  return (
    <div className="min-h-[100dvh] bg-[#f8f8f8] text-[#15283c]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-[4px] focus:bg-[#ff5722] focus:px-4 focus:py-2 focus:text-xs focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>

      <FloatingNav
        activeRoute={route}
        onNavigate={setRoute}
        workers={workers}
        activeAlertCount={activeAlertCount}
        sidebarCollapsed={sidebarCollapsed}
        onToggleSidebar={() => setSidebarCollapsed((c) => !c)}
      />

      <main
        id="main-content"
        className={`min-h-[100dvh] pt-[60px] transition-all duration-300 ${
          sidebarCollapsed ? "lg:pl-[80px]" : "lg:pl-[260px]"
        }`}
      >
        {/* Pluto White Page Title Strip */}
        <div className="bg-white px-6 py-4 shadow-[0_1px_5px_rgba(0,0,0,0.08)] sm:px-8">
          <div className="mx-auto flex max-w-[1400px] items-center justify-between gap-4">
            <h2 className="text-[20px] font-medium tracking-tight text-[#15283c]">
              {ROUTE_TITLES[route]}
            </h2>
            <span className="hidden text-xs font-medium text-[#58718a] sm:inline">
              127.0.0.1:8000 · Local Telemetry
            </span>
          </div>
        </div>

        {/* Main Workspace Container */}
        <div className="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-8">
          {route === "overview" ? (
            <OverviewView
              drives={drives}
              volumes={volumes}
              healthMap={healthMap}
              workers={workers}
              alerts={alerts}
              loading={loading}
              error={error}
              onRefresh={refreshCore}
              onSelectDrive={handleSelectDrive}
              onOpenAlerts={() => setRoute("alerts")}
            />
          ) : null}

          {route === "diagnostics" ? (
            <DriveDiagnosticsView
              drives={drives}
              volumes={volumes}
              healthMap={healthMap}
              selectedUid={selectedDriveUid}
              onSelectUid={setSelectedDriveUid}
            />
          ) : null}

          {route === "events" ? <EventExplorerView /> : null}

          {route === "alerts" ? (
            <AlertsView
              alerts={alerts}
              loading={loading}
              error={error}
              onRefresh={refreshCore}
            />
          ) : null}

          {route === "settings" ? <SettingsReportsView /> : null}

          {/* Pluto Footer Card */}
          <footer className="mt-8 rounded-[6px] border border-[#e6ebf1] bg-white px-6 py-4 text-center text-xs text-[#58718a] shadow-[0_2px_10px_rgba(21,40,60,0.04)]">
            SSD Monitor · Local Windows Storage Telemetry &amp; Health Cockpit
          </footer>
        </div>
      </main>
    </div>
  );
}
export default App;
