import type {
  AlertItem,
  AppSettings,
  DriveDevice,
  DriveHealthReport,
  EventsPageResponse,
  MonitoringSnapshot,
  ReportFile,
  SmartSnapshot,
  SystemHealth,
  UsbHistoryItem,
  VolumeInfo,
  WindowsEventItem,
  WorkerStatus,
} from "../types/api";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function requestJson<T>(
  url: string,
  init?: RequestInit & { signal?: AbortSignal },
): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown; message?: unknown };
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (typeof body.message === "string") {
        detail = body.message;
      } else if (body.detail) {
        detail = JSON.stringify(body.detail);
      }
    } catch {
      // keep default HTTP status message
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

function unwrapList<T>(payload: unknown, keys: string[]): T[] {
  if (Array.isArray(payload)) {
    return payload as T[];
  }
  if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    for (const k of keys) {
      if (Array.isArray(record[k])) {
        return record[k] as T[];
      }
    }
  }
  return [];
}

export interface EventQueryParams {
  page?: number;
  page_size?: number;
  drive?: string;
  provider?: string;
  event_id?: string;
  severity?: string;
  date_from?: string;
  date_to?: string;
  search?: string;
  sort_by?: string;
  sort_dir?: "asc" | "desc";
  sort?: string;
}

export const apiClient = {
  async getSystemHealth(): Promise<SystemHealth> {
    return requestJson<SystemHealth>("/api/v1/system/health");
  },

  async getWorkers(signal?: AbortSignal): Promise<WorkerStatus[]> {
    const data = await requestJson<unknown>("/api/v1/system/workers", { signal });
    if (Array.isArray(data)) {
      return data as WorkerStatus[];
    }
    if (data && typeof data === "object") {
      const obj = data as Record<string, unknown>;
      if (Array.isArray(obj.workers)) {
        return obj.workers as WorkerStatus[];
      }
      if (obj.workers && typeof obj.workers === "object") {
        return Object.entries(obj.workers as Record<string, Omit<WorkerStatus, "name">>).map(
          ([name, val]) => ({ name, ...val }),
        );
      }
    }
    return [];
  },

  async triggerDiscovery(): Promise<Record<string, unknown>> {
    return requestJson<Record<string, unknown>>("/api/v1/system/refresh", {
      method: "POST",
    });
  },

  async getDrives(signal?: AbortSignal): Promise<DriveDevice[]> {
    const data = await requestJson<unknown>("/api/v1/drives", { signal });
    return unwrapList<DriveDevice>(data, ["drives", "items"]);
  },

  async getDriveDetail(hardwareUid: string): Promise<DriveDevice> {
    const data = await requestJson<
      DriveDevice | {
        device: DriveDevice;
        volumes?: VolumeInfo[];
        smart?: SmartSnapshot | null;
        health_report?: DriveHealthReport;
        usb_history?: UsbHistoryItem[];
      }
    >(`/api/v1/drives/${encodeURIComponent(hardwareUid)}`);
    if (data && typeof data === "object" && "device" in data && data.device) {
      return {
        ...data.device,
        volumes: data.volumes ?? data.device.volumes ?? [],
        latest_smart: data.smart ?? data.device.latest_smart ?? null,
        health: data.health_report ?? data.device.health,
      };
    }
    return data as DriveDevice;
  },

  async getVolumes(signal?: AbortSignal): Promise<VolumeInfo[]> {
    const data = await requestJson<unknown>("/api/v1/volumes", { signal });
    return unwrapList<VolumeInfo>(data, ["volumes", "items"]);
  },

  async getAllHealthReports(signal?: AbortSignal): Promise<Record<string, DriveHealthReport>> {
    const data = await requestJson<unknown>("/api/v1/health", { signal });
    if (data && typeof data === "object") {
      const obj = data as Record<string, unknown>;
      if (obj.reports && typeof obj.reports === "object") {
        return obj.reports as Record<string, DriveHealthReport>;
      }
      if (Array.isArray(obj.items)) {
        const map: Record<string, DriveHealthReport> = {};
        for (const item of obj.items as DriveHealthReport[]) {
          map[item.hardware_uid] = item;
        }
        return map;
      }
    }
    return (data as Record<string, DriveHealthReport>) ?? {};
  },

  async getSmartTelemetry(hardwareUid: string, limit = 72): Promise<SmartSnapshot[]> {
    const data = await requestJson<unknown>(
      `/api/v1/telemetry/smart/${encodeURIComponent(hardwareUid)}?limit=${limit}`,
    );
    return unwrapList<SmartSnapshot>(data, ["snapshots", "items", "telemetry"]);
  },

  async getCapacityTelemetry(hardwareUid: string, limit = 72): Promise<MonitoringSnapshot[]> {
    const data = await requestJson<unknown>(
      `/api/v1/telemetry/capacity/${encodeURIComponent(hardwareUid)}?limit=${limit}`,
    );
    return unwrapList<MonitoringSnapshot>(data, ["snapshots", "items", "telemetry"]);
  },

  async getUsbTelemetry(limit = 50): Promise<UsbHistoryItem[]> {
    const data = await requestJson<unknown>(`/api/v1/telemetry/usb?limit=${limit}`);
    return unwrapList<UsbHistoryItem>(data, ["events", "items", "usb_history"]);
  },

  async getEvents(params: EventQueryParams, signal?: AbortSignal): Promise<EventsPageResponse> {
    const sp = new URLSearchParams();
    if (params.page) sp.set("page", String(params.page));
    if (params.page_size) sp.set("page_size", String(params.page_size));
    if (params.drive) sp.set("drive", params.drive);
    if (params.provider) sp.set("provider", params.provider);
    if (params.event_id) sp.set("event_id", params.event_id);
    if (params.severity) sp.set("severity", params.severity);
    if (params.date_from) sp.set("date_from", params.date_from);
    if (params.date_to) sp.set("date_to", params.date_to);
    if (params.search) sp.set("search", params.search);
    if (params.sort_by) sp.set("sort_by", params.sort_by);
    if (params.sort_dir || params.sort) sp.set("sort_dir", params.sort_dir ?? params.sort ?? "desc");

    const data = await requestJson<unknown>(`/api/v1/events?${sp.toString()}`, { signal });
    if (data && typeof data === "object") {
      const obj = data as Partial<EventsPageResponse> & { events?: WindowsEventItem[] };
      const items = obj.items ?? obj.events ?? [];
      const total = obj.total ?? items.length;
      const page = obj.page ?? (params.page ?? 1);
      const pageSize = obj.page_size ?? (params.page_size ?? 25);
      const totalPages = obj.total_pages ?? Math.max(1, Math.ceil(total / pageSize));
      return { items, total, page, page_size: pageSize, total_pages: totalPages };
    }
    return { items: [], total: 0, page: 1, page_size: 25, total_pages: 1 };
  },

  async getAlerts(status?: string, signal?: AbortSignal): Promise<AlertItem[]> {
    const qs = status && status !== "ALL" ? `?status=${encodeURIComponent(status)}` : "";
    const data = await requestJson<unknown>(`/api/v1/alerts${qs}`, { signal });
    return unwrapList<AlertItem>(data, ["alerts", "items"]);
  },

  async acknowledgeAlert(alertKey: string): Promise<AlertItem> {
    return requestJson<AlertItem>(
      `/api/v1/alerts/${encodeURIComponent(alertKey)}/acknowledge`,
      { method: "POST" },
    );
  },

  async resolveAlert(alertKey: string): Promise<AlertItem> {
    return requestJson<AlertItem>(
      `/api/v1/alerts/${encodeURIComponent(alertKey)}/resolve`,
      { method: "POST" },
    );
  },

  async snoozeAlert(alertKey: string, hours = 24): Promise<AlertItem> {
    return requestJson<AlertItem>(
      `/api/v1/alerts/${encodeURIComponent(alertKey)}/snooze?hours=${hours}`,
      { method: "POST" },
    );
  },

  async getReports(): Promise<ReportFile[]> {
    const data = await requestJson<unknown>("/api/v1/reports");
    return unwrapList<ReportFile>(data, ["reports", "items", "files"]);
  },

  async generateReport(format: "csv" | "html" | "both" = "both"): Promise<Record<string, unknown>> {
    return requestJson<Record<string, unknown>>("/api/v1/reports/generate", {
      method: "POST",
      body: JSON.stringify({ format }),
    });
  },

  getReportDownloadUrl(filename: string): string {
    return `/api/v1/reports/download/${encodeURIComponent(filename)}`;
  },

  async getSettings(): Promise<AppSettings> {
    return requestJson<AppSettings>("/api/v1/settings");
  },

  async updateSettings(settings: AppSettings): Promise<AppSettings> {
    const res = await requestJson<AppSettings | { ok: boolean; settings: AppSettings }>(
      "/api/v1/settings",
      {
        method: "PUT",
        body: JSON.stringify(settings),
      },
    );
    if (res && typeof res === "object" && "settings" in res && res.settings) {
      return res.settings;
    }
    return res as AppSettings;
  },
};
