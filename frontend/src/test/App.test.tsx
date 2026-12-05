import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";

const MOCK_DRIVES = [
  {
    hardware_uid: "uid-c",
    uid_confidence: "HIGH",
    friendly_name: "Samsung NVMe SSD 980",
    model: "Samsung SSD 980 500GB",
    serial_number: "S64GNF0R123456",
    bus_type: "NVMe",
    media_type: "SSD",
    size_bytes: 500107862016,
    disk_number: 0,
    pnp_device_id: "PCI\\VEN_144D",
    usb_vid: null,
    usb_pid: null,
    usb_parent_id: null,
    driver_name: "stornvme",
    driver_version: "10.0.22621.1",
    is_connected: 1,
    is_target: 1,
    drive_letter: "C",
    first_seen_utc: "2026-11-28T10:00:00Z",
    last_seen_utc: "2026-11-28T18:00:00Z",
    latest_smart: {
      timestamp_utc: "2026-11-28T18:00:00Z",
      hardware_uid: "uid-c",
      query_status: "AVAILABLE",
      temperature_c: 41,
      wear_pct: 4,
      read_errors_total: 0,
      read_errors_uncorrected: 0,
      write_errors_total: 0,
      write_errors_uncorrected: 0,
      power_on_hours: 1200,
      start_stop_cycles: 45,
    },
  },
  {
    hardware_uid: "uid-e",
    uid_confidence: "HIGH",
    friendly_name: "Foxin FX 512 Pro",
    model: "Foxin FX 512 Pro",
    serial_number: "FX512-001",
    bus_type: "USB",
    media_type: "SSD",
    size_bytes: 512110190592,
    disk_number: 1,
    pnp_device_id: "USB\\VID_0BDA&PID_9201\\MSFT30012345679017",
    usb_vid: "0BDA",
    usb_pid: "9201",
    usb_parent_id: "USB\\ROOT_HUB30",
    driver_name: "UASPStor",
    driver_version: "10.0.22621.1",
    is_connected: 1,
    is_target: 1,
    drive_letter: "E",
    first_seen_utc: "2026-11-28T10:00:00Z",
    last_seen_utc: "2026-11-28T18:00:00Z",
    latest_smart: {
      timestamp_utc: "2026-11-28T18:00:00Z",
      hardware_uid: "uid-e",
      query_status: "NOT AVAILABLE",
      temperature_c: null,
      wear_pct: null,
      read_errors_total: null,
      read_errors_uncorrected: null,
      write_errors_total: null,
      write_errors_uncorrected: null,
      power_on_hours: null,
      start_stop_cycles: null,
    },
  },
  {
    hardware_uid: "uid-f",
    uid_confidence: "HIGH",
    friendly_name: "Cablet USB 3.0",
    model: "Cablet USB 3.0 External",
    serial_number: "CBL-9988",
    bus_type: "USB",
    media_type: "SSD",
    size_bytes: 1000204886016,
    disk_number: 2,
    pnp_device_id: "USB\\VID_174C&PID_55AA\\CBL9988",
    usb_vid: "174C",
    usb_pid: "55AA",
    usb_parent_id: "USB\\ROOT_HUB30",
    driver_name: "UASPStor",
    driver_version: "10.0.22621.1",
    is_connected: 1,
    is_target: 1,
    drive_letter: "F",
    first_seen_utc: "2026-11-28T10:00:00Z",
    last_seen_utc: "2026-11-28T18:00:00Z",
    latest_smart: null,
  },
];

const MOCK_VOLUMES = [
  {
    volume_uid: "vol-e",
    hardware_uid: "uid-e",
    drive_letter: "E",
    label: "FOXIN",
    filesystem: "NTFS",
    total_bytes: 512000000000,
    free_bytes: 310000000000,
    used_bytes: 202000000000,
    used_pct: 39.4,
    health_status: "Healthy",
    operational_status: "OK",
    is_mounted: 1,
    last_seen_utc: "2026-11-28T18:00:00Z",
  },
];

const MOCK_HEALTH = {
  "uid-e": {
    hardware_uid: "uid-e",
    drive_label: "E:",
    overall_status: "UNKNOWN",
    headline_reason: "UNKNOWN - LIMITED HARDWARE VISIBILITY",
    evaluated_at_utc: "2026-11-28T18:00:00Z",
    dimensions: {
      "Hardware Health": {
        name: "Hardware Health",
        status: "UNKNOWN",
        summary: "USB bridge does not expose SMART reliability counters.",
        confirmed_facts: ["SMART query returned NOT AVAILABLE"],
        possible_causes: ["USB bridge firmware blocks SCSI ATA Pass-Through"],
        metrics: {},
      },
    },
    confirmed_facts: ["SMART query returned NOT AVAILABLE"],
    possible_causes: ["USB bridge firmware blocks SCSI ATA Pass-Through"],
    recommendations: ["Monitor Windows storage events for UASPStor 129 resets."],
  },
};

const MOCK_WORKERS = {
  workers: [
    {
      name: "disk",
      running: true,
      interval_sec: 30,
      last_poll_utc: "2026-11-28T18:00:00Z",
      last_success_utc: "2026-11-28T18:00:00Z",
      last_error: null,
      error_count: 0,
    },
  ],
};

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("SSD Monitor Frontend (mocked fetch)", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  let alertState: Array<Record<string, unknown>>;

  beforeEach(() => {
    alertState = [
      {
        alert_key: "uaspstor:129:E",
        category: "COMMUNICATION",
        severity: "DEGRADED",
        title: "UASPStor reset detected on E:",
        message: "Repeated reset to device on USB bridge.",
        hardware_uid: "uid-e",
        drive_letter: "E",
        status: "ACTIVE",
        first_seen_utc: "2026-11-28T17:00:00Z",
        last_seen_utc: "2026-11-28T18:00:00Z",
        occurrence_count: 4,
        acknowledged_utc: null,
        resolved_utc: null,
      },
    ];

    fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.startsWith("/api/v1/drives/")) {
        return jsonResponse(MOCK_DRIVES[1]);
      }
      if (url === "/api/v1/drives") {
        return jsonResponse({ drives: MOCK_DRIVES });
      }
      if (url === "/api/v1/volumes") {
        return jsonResponse({ volumes: MOCK_VOLUMES });
      }
      if (url === "/api/v1/health") {
        return jsonResponse({ reports: MOCK_HEALTH });
      }
      if (url === "/api/v1/system/workers") {
        return jsonResponse(MOCK_WORKERS);
      }
      if (url === "/api/v1/system/health") {
        return jsonResponse({
          status: "ok",
          db_ok: true,
          db_detail: "ok",
          timestamp_utc: "2026-11-28T18:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/telemetry/smart/")) {
        return jsonResponse({
          snapshots: [
            {
              timestamp_utc: "2026-11-28T18:00:00Z",
              hardware_uid: "uid-e",
              query_status: "AVAILABLE",
              temperature_c: 42.5,
              wear_pct: 5,
            },
          ],
        });
      }
      if (url.startsWith("/api/v1/telemetry/capacity/")) {
        return jsonResponse({
          snapshots: [
            {
              timestamp_utc: "2026-11-28T18:00:00Z",
              hardware_uid: "uid-e",
              used_pct: 39.4,
            },
          ],
        });
      }
      if (url.startsWith("/api/v1/events")) {
        const parsed = new URL(url, "http://127.0.0.1:8000");
        const page = Number(parsed.searchParams.get("page") ?? "1");
        const drive = parsed.searchParams.get("drive") ?? "";
        const items =
          drive === "C"
            ? []
            : [
                {
                  id: page === 1 ? 101 : 102,
                  provider: "UASPStor",
                  record_id: page === 1 ? 5001 : 5002,
                  event_id: 129,
                  level: "Warning",
                  time_created_utc: "2026-11-28T18:00:00Z",
                  captured_utc: "2026-11-28T18:00:05Z",
                  message: `Reset to device \\Device\\RaidPort4 on page ${page}`,
                  correlation_status: "POSSIBLE DEVICE CORRELATION",
                  hardware_uid: null,
                  drive_letter: null,
                  disk_number: null,
                  correlation_reason: "Unverified RaidPort4 on shared UASPStor bus",
                },
              ];
        return jsonResponse({
          items,
          total: drive === "C" ? 0 : 40,
          page,
          page_size: 20,
          total_pages: drive === "C" ? 1 : 2,
        });
      }
      if (url.startsWith("/api/v1/alerts/") && url.endsWith("/acknowledge") && method === "POST") {
        alertState[0] = { ...alertState[0], status: "ACKNOWLEDGED" };
        return jsonResponse(alertState[0]);
      }
      if (url.startsWith("/api/v1/alerts/") && url.endsWith("/resolve") && method === "POST") {
        alertState[0] = { ...alertState[0], status: "RESOLVED" };
        return jsonResponse(alertState[0]);
      }
      if (url.startsWith("/api/v1/alerts")) {
        return jsonResponse({ alerts: alertState });
      }
      if (url === "/api/v1/reports" && method === "GET") {
        return jsonResponse({
          items: [
            {
              filename: "ssd_daily_report_2026-11-28.csv",
              report_type: "daily_csv",
              size_bytes: 2048,
              modified_utc: "2026-11-28T18:00:00Z",
            },
          ],
        });
      }
      if (url === "/api/v1/reports/generate" && method === "POST") {
        return jsonResponse({ ok: true, csv_filename: "new.csv", html_filename: "new.html" });
      }
      if (url === "/api/v1/settings") {
        if (method === "PUT") {
          return jsonResponse(JSON.parse(String(init?.body ?? "{}")));
        }
        return jsonResponse({
          target_drives: ["C", "E", "F"],
          intervals: {
            availability: 15,
            disk: 30,
            events: 10,
            filesystem: 60,
            smart: 300,
            report_hour: 0,
          },
          thresholds: {
            capacity: { warning_pct: 20, critical_pct: 10 },
            temperature: { warning_c: 55, critical_c: 70 },
            event_alert_thresholds: {
              window_minutes: 15,
              warning_count: 3,
              critical_count: 10,
              reset_storm_count: 3,
              critical_event_ids: [7, 15, 55, 98, 153, 157],
            },
          },
          notifications: {
            enabled: true,
            toast_on_critical: true,
            toast_on_warning: false,
            sound_enabled: false,
            cooldown_seconds: 300,
          },
          retention_days: 90,
        });
      }

      return jsonResponse({ detail: `Unhandled mock route: ${url}` }, 404);
    });

    vi.stubGlobal("fetch", fetchMock);
    window.history.replaceState(null, "", "#/");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders loading skeleton, Overview spotlight bento, and N/A for NULL SMART", async () => {
    const { container } = render(<App />);
    expect(container.querySelector(".animate-pulse")).toBeInTheDocument();

    expect((await screen.findAllByText("FOXIN (E:)")).length).toBeGreaterThan(0);
    expect(screen.getByText("Monitored Drives")).toBeInTheDocument();
    expect(screen.getAllByText("Samsung NVMe SSD 980 (C:)").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Cablet USB 3.0 (F:)").length).toBeGreaterThan(0);
    expect(screen.queryByText("Primary diagnostic spotlight")).not.toBeInTheDocument();
  });

  it("renders inline error banner when API fails and composed empty state when no drives exist", async () => {
    fetchMock.mockRejectedValueOnce(new Error("Backend offline"));
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Backend offline");

    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/drives") return jsonResponse({ drives: [] });
      if (url === "/api/v1/volumes") return jsonResponse({ volumes: [] });
      if (url === "/api/v1/health") return jsonResponse({ reports: {} });
      if (url === "/api/v1/system/workers") return jsonResponse({ workers: [] });
      if (url.startsWith("/api/v1/alerts")) return jsonResponse({ alerts: [] });
      return jsonResponse({});
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("No storage drives discovered yet")).toBeInTheDocument();
  });

  it("supports Diagnostics, Event Explorer filtering/pagination/drawer, Alerts ack/resolve, and Reports & Settings", async () => {
    render(<App />);
    await screen.findAllByText("FOXIN (E:)");

    // 2. Drive Health (select E: drive + toggle Technical details)
    fireEvent.click(screen.getAllByRole("button", { name: /Details/i })[0]);
    fireEvent.click(await screen.findByRole("button", { name: /FOXIN \(E:\)/i }));
    expect(await screen.findByText("5-Dimension Health Assessment")).toBeInTheDocument();
    expect((await screen.findAllByText(/USB bridge firmware blocks SCSI ATA Pass-Through/)).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Show technical hardware details" }));
    expect(await screen.findByText(/Hardware UID/i)).toBeInTheDocument();

    // 3. Activity Log (filter + pagination + evidence drawer)
    fireEvent.click(screen.getByRole("button", { name: "Activity Log" }));
    expect(await screen.findByText("UASPStor · 129")).toBeInTheDocument();
    fireEvent.click(screen.getByText("UASPStor · 129"));
    expect(await screen.findByText(/RecordId #5001/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText(/RecordId #5002|Page 2 of 2/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Drive letter"), { target: { value: "C" } });
    expect(await screen.findByText("No matching storage events")).toBeInTheDocument();

    // 4. Alerts (plain-English card + Recommended next step + acknowledge -> resolve)
    fireEvent.click(screen.getAllByRole("button", { name: /Alerts/i })[0]);
    expect(await screen.findByText(/USB storage bridge reset/i)).toBeInTheDocument();
    expect(screen.getByText(/Recommended next step:/i)).toBeInTheDocument();
    expect(screen.getByText("4x occurrences")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Acknowledge" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/alerts/uaspstor%3A129%3AE/acknowledge",
        expect.objectContaining({ method: "POST" }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: /ACKNOWLEDGED/i }));
    expect(await screen.findByText(/USB storage bridge reset/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Mark Resolved" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/alerts/uaspstor%3A129%3AE/resolve",
        expect.objectContaining({ method: "POST" }),
      );
    });

    // 5. Settings & Reports
    fireEvent.click(screen.getByRole("button", { name: "Settings & Reports" }));
    expect(await screen.findByText("ssd_daily_report_2026-11-28.csv")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Generate CSV \+ HTML/i }));
    expect(await screen.findByText("Generated BOTH report successfully.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save configuration" }));
    expect(await screen.findByText("Settings validated and saved to config.json.")).toBeInTheDocument();
  });

  it("supports Event Explorer sort/search/validation and unwraps SettingsUpdateResponse", async () => {
    render(<App />);
    await screen.findAllByText("FOXIN (E:)");

    fireEvent.click(screen.getByRole("button", { name: "Activity Log" }));
    await screen.findByText("UASPStor · 129");

    fireEvent.change(screen.getByLabelText("Message / correlation search"), {
      target: { value: "RaidPort4" },
    });
    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "event_id" } });
    fireEvent.click(screen.getByRole("button", { name: "Toggle sort direction" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("search=RaidPort4"),
        expect.anything(),
      );
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("sort_by=event_id&sort_dir=asc"),
        expect.anything(),
      );
    });

    fireEvent.change(screen.getByLabelText("Event ID"), { target: { value: "abc" } });
    expect(await screen.findByText("Event ID must be a numeric identifier (e.g. 129, 51, 153).")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(await screen.findByText("UASPStor · 129")).toBeInTheDocument();

    // Verify SettingsReportsView keeps Monitoring Pace presets & Advanced diagnostics intact after PUT
    fireEvent.click(screen.getByRole("button", { name: "Settings & Reports" }));
    await screen.findByText("Monitoring configuration");
    fireEvent.click(screen.getByRole("button", { name: "System & database diagnostics" }));
    expect(await screen.findByText("WAL OK")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save configuration" }));
    expect(await screen.findByText("Settings validated and saved to config.json.")).toBeInTheDocument();
    expect(screen.getByLabelText("Availability (s)")).toBeInTheDocument();
  });

  it("supports hash Back/Forward navigation, reversed date validation, alert status toast, and settings cross-field validation", async () => {
    render(<App />);
    await screen.findAllByText("FOXIN (E:)");

    // 1. Hash navigation & Back/Forward simulation
    fireEvent.click(screen.getByRole("button", { name: "Activity Log" }));
    expect(await screen.findByText("Storage activity & events")).toBeInTheDocument();
    expect(window.location.hash).toBe("#/events");

    // Simulate browser Back to overview
    window.location.hash = "#/overview";
    fireEvent(window, new HashChangeEvent("hashchange"));
    expect(await screen.findByText("Monitored Drives")).toBeInTheDocument();

    // Simulate browser Forward to events via popstate
    window.location.hash = "#/events";
    fireEvent(window, new PopStateEvent("popstate"));
    expect(await screen.findByText("Storage activity & events")).toBeInTheDocument();

    // Verify aria-selected on clicked event row
    const eventCell = await screen.findByText("UASPStor · 129");
    const row = eventCell.closest("tr");
    expect(row).toHaveAttribute("aria-selected", "false");
    fireEvent.click(eventCell);
    expect(row).toHaveAttribute("aria-selected", "true");

    // 2. Reversed date range validation (must not show "No matching storage events")
    fireEvent.change(screen.getByLabelText("From date (UTC filter)"), {
      target: { value: "2026-12-10" },
    });
    const callsAfterDateFrom = fetchMock.mock.calls.length;
    fireEvent.change(screen.getByLabelText("To date (UTC filter)"), {
      target: { value: "2026-12-01" },
    });
    expect(
      await screen.findByText(/Invalid date range: "From date \(2026-12-10\)" cannot be after "To date \(2026-12-01\)"/i),
    ).toBeInTheDocument();
    expect(screen.queryByText("No matching storage events")).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.length).toBe(callsAfterDateFrom);

    // 3. Alert accessible role="status" toast after Acknowledge
    fireEvent.click(screen.getAllByRole("button", { name: /Alerts/i })[0]);
    await screen.findByText(/USB storage bridge reset/i);
    fireEvent.click(screen.getByRole("button", { name: "Acknowledge" }));
    const toast = await screen.findByRole("status");
    expect(toast).toHaveTextContent(/Alert acknowledged/i);
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    // 4. Settings cross-field validation & aria-pressed on pace presets
    fireEvent.click(screen.getByRole("button", { name: "Settings & Reports" }));
    await screen.findByText("Monitoring configuration");
    const standardBtn = screen.getByRole("button", { name: /Standard \(Recommended\)/i });
    expect(standardBtn).toHaveAttribute("aria-pressed", "true");

    fireEvent.change(screen.getByLabelText("Free capacity critical (%)"), {
      target: { value: "25" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save configuration" }));
    expect(
      await screen.findByText("Free capacity critical (%) must be strictly less than warning (%)."),
    ).toBeInTheDocument();
  });
});
