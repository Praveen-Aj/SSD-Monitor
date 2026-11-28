"""Dashboard page showing target drive telemetry cards and quick actions."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Optional

from ui import (
    COLORS,
    FONTS,
    BadgeLabel,
    CapacityBar,
    Panel,
    ScrollableFrame,
    StatusDot,
    status_color,
)
from utils.helpers import format_bytes, utc_to_local_str


class DriveCard(Panel):
    """Telemetry card for a single monitored drive (C:, E:, or F:)."""

    def __init__(
        self,
        parent: tk.Misc,
        drive_letter: str,
        default_label: str,
        on_inspect: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.drive_letter = drive_letter.upper().rstrip(":")
        self.default_label = default_label
        self._on_inspect = on_inspect

        self.grid_columnconfigure(0, weight=1)

        # Header row: Dot + Drive Letter + Model + Health Badge
        hdr = tk.Frame(self, bg=COLORS["panel"])
        hdr.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))
        hdr.grid_columnconfigure(1, weight=1)

        self.dot = StatusDot(hdr, size=11, bg=COLORS["panel"], status="UNKNOWN")
        self.dot.grid(row=0, column=0, padx=(0, 8), sticky="w")

        title_frame = tk.Frame(hdr, bg=COLORS["panel"])
        title_frame.grid(row=0, column=1, sticky="ew")
        self.drive_lbl = tk.Label(
            title_frame,
            text=f"{self.drive_letter}:",
            bg=COLORS["panel"],
            fg=COLORS["text_primary"],
            font=FONTS["mono_lg"],
        )
        self.drive_lbl.pack(side="left")

        self.model_lbl = tk.Label(
            title_frame,
            text=f"  {default_label}",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["label_bold"],
            anchor="w",
        )
        self.model_lbl.pack(side="left", fill="x", expand=True)

        self.health_badge = BadgeLabel(hdr, text="UNKNOWN", status="UNKNOWN")
        self.health_badge.grid(row=0, column=2, sticky="e")

        # Divider
        tk.Frame(self, bg=COLORS["border"], height=1).grid(row=1, column=0, sticky="ew")

        # Capacity bar + stats
        cap_frame = tk.Frame(self, bg=COLORS["panel"])
        cap_frame.grid(row=2, column=0, sticky="ew", padx=14, pady=(10, 6))
        cap_frame.grid_columnconfigure(0, weight=1)

        cap_top = tk.Frame(cap_frame, bg=COLORS["panel"])
        cap_top.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        tk.Label(
            cap_top,
            text="CAPACITY / FREE SPACE",
            bg=COLORS["panel"],
            fg=COLORS["text_muted"],
            font=FONTS["small_bold"],
        ).pack(side="left")
        self.cap_val_lbl = tk.Label(
            cap_top,
            text="N/A",
            bg=COLORS["panel"],
            fg=COLORS["text_primary"],
            font=FONTS["mono_sm"],
        )
        self.cap_val_lbl.pack(side="right")

        self.cap_bar = CapacityBar(cap_frame, height=8, bg=COLORS["panel"])
        self.cap_bar.grid(row=1, column=0, sticky="ew")

        # Key-value telemetry grid
        kv = tk.Frame(self, bg=COLORS["panel"])
        kv.grid(row=3, column=0, sticky="ew", padx=14, pady=(8, 10))
        kv.grid_columnconfigure(1, weight=1)

        self._kv_labels: dict[str, tk.Label] = {}
        fields = [
            ("availability", "Availability"),
            ("temperature", "Temperature"),
            ("smart", "SMART Status"),
            ("last_update", "Last Update"),
            ("latest_error", "Latest Error"),
        ]
        for idx, (key, caption) in enumerate(fields):
            tk.Label(
                kv,
                text=caption,
                bg=COLORS["panel"],
                fg=COLORS["text_secondary"],
                font=FONTS["small"],
                anchor="w",
            ).grid(row=idx, column=0, sticky="w", pady=2, padx=(0, 12))

            val_lbl = tk.Label(
                kv,
                text="N/A",
                bg=COLORS["panel"],
                fg=COLORS["text_primary"],
                font=FONTS["mono_sm"],
                anchor="e",
                justify="right",
            )
            val_lbl.grid(row=idx, column=1, sticky="ew", pady=2)
            self._kv_labels[key] = val_lbl

        # Footer action
        tk.Frame(self, bg=COLORS["border"], height=1).grid(row=4, column=0, sticky="ew")
        ftr = tk.Frame(self, bg=COLORS["panel_alt"])
        ftr.grid(row=5, column=0, sticky="ew")
        ftr.grid_columnconfigure(0, weight=1)

        self.reason_lbl = tk.Label(
            ftr,
            text="Awaiting telemetry poll",
            bg=COLORS["panel_alt"],
            fg=COLORS["text_muted"],
            font=FONTS["small"],
            anchor="w",
        )
        self.reason_lbl.grid(row=0, column=0, sticky="ew", padx=12, pady=8)

        inspect_btn = ttk.Button(
            ftr,
            text="Details",
            style="Cockpit.TButton",
            command=self._handle_inspect,
        )
        inspect_btn.grid(row=0, column=1, padx=10, pady=6, sticky="e")

    def _handle_inspect(self) -> None:
        if self._on_inspect:
            self._on_inspect(self.drive_letter)

    def update_card(self, data: dict[str, Any]) -> None:
        """Update card fields from a normalized drive summary dictionary."""
        model = data.get("model") or self.default_label
        bus = data.get("bus_type")
        model_text = f"  {model}" + (f" [{bus}]" if bus else "")
        self.model_lbl.configure(text=model_text)

        overall_status = data.get("overall_status") or "UNKNOWN"
        is_connected = data.get("is_connected", False)
        self.dot.set_status(overall_status if is_connected else "OFFLINE")
        self.health_badge.set_status(overall_status, overall_status)

        total_b = data.get("total_bytes")
        free_b = data.get("free_bytes")
        used_pct = data.get("used_pct")
        if total_b is not None and free_b is not None:
            free_pct = max(0.0, 100.0 - float(used_pct)) if used_pct is not None else (
                (float(free_b) / float(total_b) * 100.0) if float(total_b) > 0 else 0.0
            )
            self.cap_val_lbl.configure(
                text=f"{format_bytes(free_b)} free / {format_bytes(total_b)} ({free_pct:.1f}% free)"
            )
            self.cap_bar.set_value(used_pct if used_pct is not None else (100.0 - free_pct))
        else:
            self.cap_val_lbl.configure(text="N/A")
            self.cap_bar.set_value(None)

        avail = data.get("availability_text")
        if not avail:
            avail = "ONLINE" if is_connected else "DISCONNECTED"
        self._kv_labels["availability"].configure(
            text=avail,
            fg=status_color("ONLINE" if is_connected else "OFFLINE"),
        )

        temp_c = data.get("temperature_c")
        if temp_c is not None:
            temp_val = float(temp_c)
            temp_color = (
                COLORS["critical"]
                if temp_val >= 70
                else (COLORS["warning"] if temp_val >= 55 else COLORS["text_primary"])
            )
            self._kv_labels["temperature"].configure(text=f"{temp_val:.1f} C", fg=temp_color)
        else:
            self._kv_labels["temperature"].configure(text="N/A", fg=COLORS["text_muted"])

        smart_status = data.get("smart_status") or "N/A"
        self._kv_labels["smart"].configure(
            text=smart_status,
            fg=status_color(smart_status) if smart_status != "N/A" else COLORS["text_muted"],
        )

        last_ts = data.get("last_seen_utc")
        self._kv_labels["last_update"].configure(
            text=utc_to_local_str(last_ts) if last_ts else "N/A",
            fg=COLORS["text_primary"] if last_ts else COLORS["text_muted"],
        )

        latest_err = data.get("latest_error") or "None"
        if len(latest_err) > 48:
            latest_err = latest_err[:45] + "..."
        self._kv_labels["latest_error"].configure(
            text=latest_err,
            fg=COLORS["warning"] if latest_err != "None" else COLORS["text_muted"],
        )

        reason = data.get("headline_reason") or ("Device offline or not mounted" if not is_connected else "Nominal")
        if len(reason) > 64:
            reason = reason[:61] + "..."
        self.reason_lbl.configure(text=reason)


class DashboardPage(tk.Frame):
    """Main telemetry dashboard with 3 target drive cards and global status strip."""

    DEFAULT_DRIVE_LABELS = {
        "C": "Samsung NVMe SSD (System)",
        "E": "Foxin FX 512 Pro",
        "F": "External 1 TB SSD",
    }

    def __init__(
        self,
        parent: tk.Misc,
        target_drives: Optional[list[str]] = None,
        on_refresh: Optional[Callable[[], None]] = None,
        on_export_report: Optional[Callable[[], None]] = None,
        on_inspect_drive: Optional[Callable[[str], None]] = None,
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._target_drives = [d.upper().rstrip(":") for d in (target_drives or ["C", "E", "F"])]
        self._on_refresh = on_refresh
        self._on_export_report = on_export_report
        self._on_inspect_drive = on_inspect_drive

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Top action bar
        topbar = tk.Frame(self, bg=COLORS["bg"])
        topbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 10))
        topbar.grid_columnconfigure(1, weight=1)

        tk.Label(
            topbar,
            text="STORAGE TELEMETRY // OVERVIEW",
            bg=COLORS["bg"],
            fg=COLORS["text_primary"],
            font=FONTS["header"],
        ).grid(row=0, column=0, sticky="w")

        self.last_poll_lbl = tk.Label(
            topbar,
            text="LAST POLL: --",
            bg=COLORS["bg"],
            fg=COLORS["text_secondary"],
            font=FONTS["mono_sm"],
        )
        self.last_poll_lbl.grid(row=0, column=1, sticky="e", padx=(0, 14))

        btn_box = tk.Frame(topbar, bg=COLORS["bg"])
        btn_box.grid(row=0, column=2, sticky="e")

        self.refresh_btn = ttk.Button(
            btn_box,
            text="Refresh Now",
            style="Cockpit.TButton",
            command=self._handle_refresh,
        )
        self.refresh_btn.pack(side="left", padx=(0, 8))

        self.export_btn = ttk.Button(
            btn_box,
            text="Export Report",
            style="Primary.TButton",
            command=self._handle_export,
        )
        self.export_btn.pack(side="left")

        # Scrollable content area
        scroll = ScrollableFrame(self, bg=COLORS["bg"])
        scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 12))
        content = scroll.inner
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=1)
        content.grid_columnconfigure(2, weight=1)

        self.cards: dict[str, DriveCard] = {}
        for idx, letter in enumerate(self._target_drives):
            card = DriveCard(
                content,
                drive_letter=letter,
                default_label=self.DEFAULT_DRIVE_LABELS.get(letter, f"Drive {letter}:"),
                on_inspect=self._on_inspect_drive,
            )
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 8, 0), pady=(0, 12))
            self.cards[letter] = card

        # Bottom summary strip
        summary = Panel(content)
        summary.grid(row=1, column=0, columnspan=max(1, len(self._target_drives)), sticky="ew", pady=(4, 8))
        summary.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self._summary_vals: dict[str, tk.Label] = {}
        metrics = [
            ("active_alerts", "ACTIVE ALERTS"),
            ("recent_events", "RECENT STORAGE EVENTS"),
            ("connected_count", "CONNECTED TARGETS"),
            ("db_status", "DATABASE INTEGRITY"),
        ]
        for idx, (key, title) in enumerate(metrics):
            cell = tk.Frame(summary, bg=COLORS["panel"])
            cell.grid(row=0, column=idx, sticky="nsew", padx=14, pady=12)
            tk.Label(
                cell,
                text=title,
                bg=COLORS["panel"],
                fg=COLORS["text_muted"],
                font=FONTS["small_bold"],
                anchor="w",
            ).pack(anchor="w")
            val = tk.Label(
                cell,
                text="--",
                bg=COLORS["panel"],
                fg=COLORS["text_primary"],
                font=FONTS["mono_lg"],
                anchor="w",
            )
            val.pack(anchor="w", pady=(4, 0))
            self._summary_vals[key] = val

        self.status_banner = tk.Label(
            content,
            text="",
            bg=COLORS["bg"],
            fg=COLORS["text_secondary"],
            font=FONTS["mono_sm"],
            anchor="w",
        )
        self.status_banner.grid(row=2, column=0, columnspan=max(1, len(self._target_drives)), sticky="ew")

    def _handle_refresh(self) -> None:
        if self._on_refresh:
            self.set_banner("Triggering background telemetry poll...")
            self._on_refresh()

    def _handle_export(self) -> None:
        if self._on_export_report:
            self.set_banner("Generating CSV & HTML health reports...")
            self._on_export_report()

    def set_banner(self, message: str, color: str = COLORS["text_secondary"]) -> None:
        self.status_banner.configure(text=message, fg=color)

    def update_dashboard(
        self,
        drive_summaries: dict[str, dict[str, Any]],
        summary_stats: dict[str, Any],
    ) -> None:
        """Refresh all drive cards and summary strip from latest state."""
        for letter, card in self.cards.items():
            info = drive_summaries.get(letter, {"is_connected": False, "overall_status": "UNKNOWN"})
            card.update_card(info)

        poll_ts = summary_stats.get("last_poll_utc")
        if poll_ts:
            self.last_poll_lbl.configure(text=f"LAST POLL: {utc_to_local_str(poll_ts)}")

        active_alerts = int(summary_stats.get("active_alerts", 0))
        self._summary_vals["active_alerts"].configure(
            text=str(active_alerts),
            fg=COLORS["critical"] if active_alerts > 0 else COLORS["healthy"],
        )

        recent_events = int(summary_stats.get("recent_events", 0))
        self._summary_vals["recent_events"].configure(
            text=str(recent_events),
            fg=COLORS["warning"] if recent_events > 0 else COLORS["text_primary"],
        )

        connected = summary_stats.get("connected_targets", 0)
        total_targets = len(self._target_drives)
        self._summary_vals["connected_count"].configure(
            text=f"{connected} / {total_targets}",
            fg=COLORS["healthy"] if connected == total_targets else COLORS["warning"],
        )

        db_ok = summary_stats.get("db_ok", True)
        self._summary_vals["db_status"].configure(
            text="OK (WAL)" if db_ok else "CHECK",
            fg=COLORS["healthy"] if db_ok else COLORS["critical"],
        )
