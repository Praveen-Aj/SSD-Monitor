"""Drive Details page showing identity, PnP/USB, SMART/reliability, and 5-dimension health."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Optional

from ui import (
    COLORS,
    FONTS,
    BadgeLabel,
    Panel,
    ScrollableFrame,
    status_color,
)
from utils.helpers import format_bytes, utc_to_local_str


def _fmt_na(value: Any, suffix: str = "") -> str:
    """Format value, explicitly returning 'N/A' for None/NULL (never 0)."""
    if value is None or value == "":
        return "N/A"
    return f"{value}{suffix}"


class DriveDetailsPage(tk.Frame):
    """Detailed hardware, SMART, volume, and 5-dimension health inspector."""

    def __init__(self, parent: tk.Misc, target_drives: Optional[list[str]] = None) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._target_drives = [d.upper().rstrip(":") for d in (target_drives or ["C", "E", "F"])]
        self._selected_drive: str = self._target_drives[0] if self._target_drives else "C"
        self._drive_payloads: dict[str, dict[str, Any]] = {}

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Header + drive selector
        hdr = tk.Frame(self, bg=COLORS["bg"])
        hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 10))
        hdr.grid_columnconfigure(1, weight=1)

        tk.Label(
            hdr,
            text="DRIVE DIAGNOSTICS // INSPECTOR",
            bg=COLORS["bg"],
            fg=COLORS["text_primary"],
            font=FONTS["header"],
        ).grid(row=0, column=0, sticky="w")

        selector_frame = tk.Frame(hdr, bg=COLORS["bg"])
        selector_frame.grid(row=0, column=1, sticky="e")

        tk.Label(
            selector_frame,
            text="SELECT DRIVE:",
            bg=COLORS["bg"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
        ).pack(side="left", padx=(0, 8))

        self._drive_var = tk.StringVar(value=self._selected_drive)
        self._drive_combo = ttk.Combobox(
            selector_frame,
            textvariable=self._drive_var,
            values=self._target_drives,
            state="readonly",
            width=12,
            style="Cockpit.TCombobox",
        )
        self._drive_combo.pack(side="left")
        self._drive_combo.bind("<<ComboboxSelected>>", self._on_drive_changed)

        # Scrollable 2-column body
        scroll = ScrollableFrame(self, bg=COLORS["bg"])
        scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 12))
        body = scroll.inner
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        # Left Column: Identity + PnP/USB/Driver + Volumes
        left_col = tk.Frame(body, bg=COLORS["bg"])
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left_col.grid_columnconfigure(0, weight=1)

        self._id_labels = self._build_kv_panel(
            left_col,
            row=0,
            title="PHYSICAL DISK IDENTITY",
            fields=[
                ("hardware_uid", "Hardware UID"),
                ("uid_confidence", "UID Confidence"),
                ("model", "Model"),
                ("friendly_name", "Friendly Name"),
                ("serial_number", "Serial Number"),
                ("bus_type", "Bus / Interface"),
                ("media_type", "Media Type"),
                ("disk_number", "Disk Number"),
                ("size_bytes", "Raw Capacity"),
                ("is_connected", "Connection State"),
            ],
        )

        self._pnp_labels = self._build_kv_panel(
            left_col,
            row=1,
            title="PNP / USB / DRIVER STACK",
            fields=[
                ("pnp_device_id", "PnP Device ID"),
                ("usb_vid", "USB Vendor ID (VID)"),
                ("usb_pid", "USB Product ID (PID)"),
                ("usb_parent_id", "USB Parent Instance"),
                ("driver_name", "Storage Driver"),
                ("driver_version", "Driver Version"),
            ],
        )

        # Volumes & Partitions panel
        vol_panel = Panel(left_col)
        vol_panel.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        vol_panel.grid_columnconfigure(0, weight=1)

        tk.Label(
            vol_panel,
            text="PARTITIONS & VOLUME MAPPING",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))

        self._vol_text = tk.Text(
            vol_panel,
            height=6,
            bg=COLORS["input_bg"],
            fg=COLORS["text_primary"],
            font=FONTS["mono_sm"],
            relief="flat",
            bd=0,
            padx=10,
            pady=8,
            state="disabled",
        )
        self._vol_text.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))

        # Right Column: SMART / Reliability + 5-Dimension Health
        right_col = tk.Frame(body, bg=COLORS["bg"])
        right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right_col.grid_columnconfigure(0, weight=1)

        self._smart_labels = self._build_kv_panel(
            right_col,
            row=0,
            title="SMART & RELIABILITY COUNTERS (N/A = NULL)",
            fields=[
                ("query_status", "SMART Query Status"),
                ("timestamp_utc", "Last SMART Poll"),
                ("temperature_c", "Temperature"),
                ("wear_pct", "Wear Level"),
                ("read_errors_total", "Read Errors (Total)"),
                ("read_errors_uncorrected", "Read Errors (Uncorrected)"),
                ("write_errors_total", "Write Errors (Total)"),
                ("write_errors_uncorrected", "Write Errors (Uncorrected)"),
                ("power_on_hours", "Power-On Hours"),
                ("start_stop_cycles", "Start/Stop Cycles"),
            ],
        )

        # 5-Dimension Health Explanation Panel
        health_panel = Panel(right_col)
        health_panel.grid(row=1, column=0, sticky="nsew", pady=(0, 12))
        health_panel.grid_columnconfigure(0, weight=1)

        hh_hdr = tk.Frame(health_panel, bg=COLORS["panel"])
        hh_hdr.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 8))
        hh_hdr.grid_columnconfigure(0, weight=1)

        tk.Label(
            hh_hdr,
            text="5-DIMENSION HEALTH EXPLANATION",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        self._overall_badge = BadgeLabel(hh_hdr, text="UNKNOWN", status="UNKNOWN")
        self._overall_badge.grid(row=0, column=1, sticky="e")

        self._headline_lbl = tk.Label(
            health_panel,
            text="No health evaluation recorded yet.",
            bg=COLORS["panel"],
            fg=COLORS["text_primary"],
            font=FONTS["label_bold"],
            anchor="w",
            wraplength=520,
            justify="left",
        )
        self._headline_lbl.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

        self._dim_text = tk.Text(
            health_panel,
            height=16,
            bg=COLORS["input_bg"],
            fg=COLORS["text_primary"],
            font=FONTS["mono_sm"],
            relief="flat",
            bd=0,
            padx=10,
            pady=8,
            wrap="word",
            state="disabled",
        )
        self._dim_text.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 12))

    def _build_kv_panel(
        self,
        parent: tk.Misc,
        row: int,
        title: str,
        fields: list[tuple[str, str]],
    ) -> dict[str, tk.Label]:
        panel = Panel(parent)
        panel.grid(row=row, column=0, sticky="ew", pady=(0, 12))
        panel.grid_columnconfigure(1, weight=1)

        tk.Label(
            panel,
            text=title,
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))

        labels: dict[str, tk.Label] = {}
        for idx, (key, caption) in enumerate(fields, start=1):
            tk.Label(
                panel,
                text=caption,
                bg=COLORS["panel"],
                fg=COLORS["text_secondary"],
                font=FONTS["small"],
                anchor="w",
            ).grid(row=idx, column=0, sticky="w", padx=(12, 10), pady=3)

            val = tk.Label(
                panel,
                text="N/A",
                bg=COLORS["panel"],
                fg=COLORS["text_primary"],
                font=FONTS["mono_sm"],
                anchor="e",
                justify="right",
                wraplength=360,
            )
            val.grid(row=idx, column=1, sticky="ew", padx=(0, 12), pady=3)
            labels[key] = val

        tk.Frame(panel, bg=COLORS["panel"], height=6).grid(row=len(fields) + 1, column=0)
        return labels

    def _on_drive_changed(self, _event=None) -> None:
        self._selected_drive = self._drive_var.get().upper().rstrip(":")
        self._render_selected()

    def select_drive(self, drive_letter: str) -> None:
        """Programmatically select a drive letter to inspect."""
        clean = drive_letter.upper().rstrip(":")
        if clean not in list(self._drive_combo["values"]):
            vals = list(self._drive_combo["values"]) + [clean]
            self._drive_combo.configure(values=vals)
        self._selected_drive = clean
        self._drive_var.set(clean)
        self._render_selected()

    def update_drives(self, payloads: dict[str, dict[str, Any]]) -> None:
        """Update cached per-drive diagnostic payloads and re-render active drive."""
        self._drive_payloads = payloads
        keys = sorted(set(self._target_drives) | set(payloads.keys()))
        self._drive_combo.configure(values=keys)
        self._render_selected()

    def _render_selected(self) -> None:
        data = self._drive_payloads.get(self._selected_drive, {})
        device = data.get("device") or {}
        volumes = data.get("volumes") or []
        smart = data.get("smart") or {}
        health = data.get("health_report") or {}

        # Identity
        self._id_labels["hardware_uid"].configure(text=_fmt_na(device.get("hardware_uid")))
        self._id_labels["uid_confidence"].configure(text=_fmt_na(device.get("uid_confidence")))
        self._id_labels["model"].configure(text=_fmt_na(device.get("model")))
        self._id_labels["friendly_name"].configure(text=_fmt_na(device.get("friendly_name")))
        self._id_labels["serial_number"].configure(text=_fmt_na(device.get("serial_number")))
        self._id_labels["bus_type"].configure(text=_fmt_na(device.get("bus_type")))
        self._id_labels["media_type"].configure(text=_fmt_na(device.get("media_type")))
        self._id_labels["disk_number"].configure(text=_fmt_na(device.get("disk_number")))
        size_b = device.get("size_bytes")
        self._id_labels["size_bytes"].configure(text=format_bytes(size_b) if size_b is not None else "N/A")
        conn = device.get("is_connected")
        if conn is None:
            self._id_labels["is_connected"].configure(text="UNKNOWN", fg=COLORS["unknown"])
        elif conn:
            self._id_labels["is_connected"].configure(text="CONNECTED", fg=COLORS["healthy"])
        else:
            self._id_labels["is_connected"].configure(text="DISCONNECTED", fg=COLORS["critical"])

        # PnP / USB / Driver
        self._pnp_labels["pnp_device_id"].configure(text=_fmt_na(device.get("pnp_device_id")))
        self._pnp_labels["usb_vid"].configure(text=_fmt_na(device.get("usb_vid")))
        self._pnp_labels["usb_pid"].configure(text=_fmt_na(device.get("usb_pid")))
        self._pnp_labels["usb_parent_id"].configure(text=_fmt_na(device.get("usb_parent_id")))
        self._pnp_labels["driver_name"].configure(text=_fmt_na(device.get("driver_name")))
        self._pnp_labels["driver_version"].configure(text=_fmt_na(device.get("driver_version")))

        # Volumes
        self._vol_text.configure(state="normal")
        self._vol_text.delete("1.0", "end")
        if not volumes:
            self._vol_text.insert("end", "No mapped volumes currently reported for this drive.\n")
        else:
            for v in volumes:
                letter = v.get("drive_letter") or "?"
                lbl = v.get("label") or "(No Label)"
                fs = v.get("filesystem") or "N/A"
                tot = format_bytes(v.get("total_bytes"))
                free = format_bytes(v.get("free_bytes"))
                op = v.get("operational_status") or "N/A"
                hl = v.get("health_status") or "N/A"
                self._vol_text.insert(
                    "end",
                    f"{letter}:  Label={lbl}  FS={fs}  Total={tot}  Free={free}  Op={op}  Health={hl}\n",
                )
        self._vol_text.configure(state="disabled")

        # SMART & Reliability (never show 0 for NULL)
        self._smart_labels["query_status"].configure(text=_fmt_na(smart.get("query_status")))
        ts = smart.get("timestamp_utc")
        self._smart_labels["timestamp_utc"].configure(text=utc_to_local_str(ts) if ts else "N/A")
        self._smart_labels["temperature_c"].configure(text=_fmt_na(smart.get("temperature_c"), " C"))
        self._smart_labels["wear_pct"].configure(text=_fmt_na(smart.get("wear_pct"), " %"))
        self._smart_labels["read_errors_total"].configure(text=_fmt_na(smart.get("read_errors_total")))
        self._smart_labels["read_errors_uncorrected"].configure(text=_fmt_na(smart.get("read_errors_uncorrected")))
        self._smart_labels["write_errors_total"].configure(text=_fmt_na(smart.get("write_errors_total")))
        self._smart_labels["write_errors_uncorrected"].configure(text=_fmt_na(smart.get("write_errors_uncorrected")))
        self._smart_labels["power_on_hours"].configure(text=_fmt_na(smart.get("power_on_hours"), " hrs"))
        self._smart_labels["start_stop_cycles"].configure(text=_fmt_na(smart.get("start_stop_cycles")))

        # 5-Dimension Health
        overall = health.get("overall_status") or "UNKNOWN"
        headline = health.get("headline_reason") or "Awaiting health evaluation."
        self._overall_badge.set_status(overall, overall)
        self._headline_lbl.configure(text=headline, fg=status_color(overall))

        self._dim_text.configure(state="normal")
        self._dim_text.delete("1.0", "end")
        dims = health.get("dimensions") or {}
        if not dims:
            self._dim_text.insert("end", "No 5-dimension breakdown available yet.\n")
        else:
            for dim in dims.values():
                name = dim.get("name", "Dimension")
                st = dim.get("status", "UNKNOWN")
                summary = dim.get("summary", "")
                self._dim_text.insert("end", f"[{st}] {name}\n")
                if summary:
                    self._dim_text.insert("end", f"  Summary: {summary}\n")
                for fact in dim.get("confirmed_facts") or []:
                    self._dim_text.insert("end", f"  + Fact: {fact}\n")
                for cause in dim.get("possible_causes") or []:
                    self._dim_text.insert("end", f"  ? Possible Cause: {cause}\n")
                self._dim_text.insert("end", "\n")
        self._dim_text.configure(state="disabled")
