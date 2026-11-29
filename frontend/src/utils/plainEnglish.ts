import type { AlertItem, DriveDevice, VolumeInfo, WindowsEventItem } from "../types/api";

export function getDriveDisplayName(
  drive: DriveDevice,
  volumes: VolumeInfo[] = [],
): string {
  const vol =
    drive.volumes?.find((v) => v.drive_letter) ??
    volumes.find((v) => v.hardware_uid === drive.hardware_uid && v.drive_letter);
  const letter = (drive.drive_letter ?? vol?.drive_letter ?? "").replace(":", "").toUpperCase();
  const label = vol?.label?.trim();
  const model = drive.friendly_name?.trim() || drive.model?.trim() || "Storage Drive";

  if (label && letter) return `${label} (${letter}:)`;
  if (letter) return `${model} (${letter}:)`;
  return model;
}

export function getHumanHealthVerdict(
  status: string | null | undefined,
  activeDriveAlerts: AlertItem[],
  isConnected: boolean,
): { label: string; summary: string; actionHint: string | null } {
  if (!isConnected) {
    return {
      label: "Disconnected",
      summary: "This drive is currently unplugged or powered off. Historical records remain safely stored.",
      actionHint: "Reconnect the drive when ready to resume live monitoring.",
    };
  }

  const s = (status ?? "UNKNOWN").toUpperCase();
  const hasCritical = activeDriveAlerts.some((a) => a.severity.toUpperCase() === "CRITICAL");
  const hasLowSpace = activeDriveAlerts.some((a) => a.category.toUpperCase() === "CAPACITY");

  if (s === "CRITICAL" || hasCritical) {
    return {
      label: "Action Needed",
      summary: "Windows reported a critical storage or filesystem error on this drive.",
      actionHint: "Back up important files from this drive first, then inspect the Alerts tab for guided steps.",
    };
  }
  if (s === "DEGRADED" || s === "GOOD WITH WARNINGS") {
    return {
      label: hasLowSpace ? "Low Space / Attention" : "Needs Attention",
      summary: hasLowSpace
        ? "Free space is running low or Windows logged recent storage retries."
        : "Recent USB or I/O retries were detected on this drive.",
      actionHint: hasLowSpace
        ? "Free up space above 20% to keep SSD performance and wear leveling healthy."
        : "Check the USB cable, port, and enclosure power stability.",
    };
  }
  if (s === "HEALTHY" || s === "ONLINE" || s === "OK") {
    return {
      label: "Healthy",
      summary: "All monitored checks look normal with no active filesystem or I/O warnings.",
      actionHint: null,
    };
  }
  return {
    label: "Limited Visibility",
    summary: "Volume is online, but this controller hides some internal SMART counters.",
    actionHint: null,
  };
}

export interface PlainAlertCopy {
  title: string;
  explanation: string;
  nextStep: string;
  technicalTag: string;
}

export function translateAlert(alert: AlertItem): PlainAlertCopy {
  const title = alert.title || "";
  const msg = alert.message || "";
  const driveTag = alert.drive_letter ? `${alert.drive_letter}:` : "this drive";

  if (/ntfs.*55/i.test(title) || /ntfs.*55/i.test(alert.alert_key)) {
    return {
      title: `Filesystem corruption detected on ${driveTag}`,
      explanation: "Windows NTFS detected structural corruption in the Master File Table or volume metadata.",
      nextStep: `Back up important files from ${driveTag} right away (read-only copy), then run Windows Error Checking (chkdsk ${driveTag} /scan) when safe.`,
      technicalTag: `${alert.title} · ${alert.alert_key}`,
    };
  }
  if (/ntfs.*50/i.test(title) || /delayed write failed/i.test(msg)) {
    return {
      title: `Write interrupted (connection drop) on ${driveTag}`,
      explanation: "Windows could not finish saving data because the drive stopped responding mid-write.",
      nextStep: "Avoid unplugging during transfers, test a different USB-C/3.1 cable or motherboard port, and check enclosure power.",
      technicalTag: `${alert.title} · ${alert.alert_key}`,
    };
  }
  if (/ntfs.*140/i.test(title) || /transaction log/i.test(msg)) {
    return {
      title: `Drive disconnected during write on ${driveTag}`,
      explanation: "Windows lost communication with the drive before flushing its NTFS transaction log.",
      nextStep: "Always use 'Safely Remove Hardware' before unplugging and check for loose USB connectors.",
      technicalTag: `${alert.title} · ${alert.alert_key}`,
    };
  }
  if (/disk.*51/i.test(title)) {
    return {
      title: `Temporary I/O read/write error on ${driveTag}`,
      explanation: "Windows encountered a paging or I/O error while communicating with this disk.",
      nextStep: "If this repeats alongside USB disconnects, test another USB cable or port to rule out enclosure instability.",
      technicalTag: `${alert.title} · ${alert.alert_key}`,
    };
  }
  if (/disk.*153/i.test(title)) {
    return {
      title: `Storage command retried on ${driveTag}`,
      explanation: "An I/O operation timed out and had to be retried by the Windows disk driver.",
      nextStep: "Monitor whether retries continue under heavy load; consider checking enclosure temperature and cable quality.",
      technicalTag: `${alert.title} · ${alert.alert_key}`,
    };
  }
  if (/uaspstor.*129/i.test(title) || /uaspstor.*reset/i.test(title) || /129/.test(title)) {
    return {
      title: `USB storage bridge reset (${driveTag})`,
      explanation: "The USB Attached SCSI (UASP) controller issued a device reset after a command stall.",
      nextStep: "Check USB cable/port stability and enclosure power delivery. A reset alone does not prove SSD media failure.",
      technicalTag: `${alert.title} · ${alert.alert_key}`,
    };
  }
  if (/low space/i.test(title) || alert.category.toUpperCase() === "CAPACITY") {
    return {
      title: title.replace(/Low Space Warning on/i, "Low free space on"),
      explanation: "SSDs need at least 15–20% free space for wear leveling and sustained write speeds.",
      nextStep: "Archive or remove unused large files so free space stays above 20%.",
      technicalTag: `${alert.category} · ${alert.alert_key}`,
    };
  }

  return {
    title,
    explanation: msg,
    nextStep: "Review the technical evidence below and monitor if this issue repeats.",
    technicalTag: `${alert.category} · ${alert.alert_key}`,
  };
}

export function translateEventSummary(ev: WindowsEventItem): string {
  const p = (ev.provider || "").toLowerCase();
  if (p === "uaspstor" && ev.event_id === 129) return "USB storage controller reset issued";
  if (p === "disk" && ev.event_id === 51) return "Disk paging / I/O error";
  if (p === "disk" && ev.event_id === 153) return "Disk I/O operation retried";
  if (p === "disk" && ev.event_id === 7) return "Bad block reported on disk";
  if (p.includes("ntfs") && ev.event_id === 55) return "NTFS filesystem corruption detected";
  if (p.includes("ntfs") && ev.event_id === 50) return "Delayed write failed (lost connection)";
  if (p.includes("ntfs") && ev.event_id === 140) return "NTFS failed to flush transaction log";
  if (p.includes("ntfs") && ev.event_id === 98) return "Volume health check: healthy";
  return `${ev.provider} Event ${ev.event_id}`;
}
