"""Settings page for intervals, thresholds, notifications, Task Scheduler startup, and log retention."""

from __future__ import annotations

import copy
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Optional

from services.scheduler import (
    is_startup_task_registered,
    register_startup_task,
    unregister_startup_task,
)
from ui import COLORS, FONTS, Panel, ScrollableFrame


class SettingsPage(tk.Frame):
    """Configuration editor persisted to config.json and config_history."""

    def __init__(
        self,
        parent: tk.Misc,
        config: dict[str, Any],
        on_save: Optional[Callable[[dict[str, Any]], tuple[bool, str]]] = None,
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._config = copy.deepcopy(config)
        self._on_save = on_save

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Header
        hdr = tk.Frame(self, bg=COLORS["bg"])
        hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        hdr.grid_columnconfigure(0, weight=1)

        tk.Label(
            hdr,
            text="SETTINGS // SYSTEM CONFIGURATION",
            bg=COLORS["bg"],
            fg=COLORS["text_primary"],
            font=FONTS["header"],
        ).grid(row=0, column=0, sticky="w")

        ttk.Button(hdr, text="Save Settings", style="Primary.TButton", command=self._save).grid(
            row=0, column=1, sticky="e"
        )

        # Scrollable form
        scroll = ScrollableFrame(self, bg=COLORS["bg"])
        scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 12))
        body = scroll.inner
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)

        self._vars: dict[str, tk.Variable] = {}

        intervals = self._config.get("intervals", {})
        self._build_section(
            body,
            row=0,
            col=0,
            title="MONITORING INTERVALS (SECONDS)",
            fields=[
                ("int_availability", "Availability Poll (s)", str(intervals.get("availability", 15))),
                ("int_disk", "Disk Identity Poll (s)", str(intervals.get("disk", 30))),
                ("int_events", "Windows Event Poll (s)", str(intervals.get("events", 10))),
                ("int_filesystem", "Filesystem Poll (s)", str(intervals.get("filesystem", 60))),
                ("int_smart", "SMART / Reliability Poll (s)", str(intervals.get("smart", 300))),
                ("int_report_hour", "Daily Report Hour (0-23 Local)", str(intervals.get("report_hour", 0))),
            ],
        )

        thresholds = self._config.get("thresholds", {})
        cap = thresholds.get("capacity", {})
        temp = thresholds.get("temperature", {})
        evt = thresholds.get("event_alert_thresholds", {})
        self._build_section(
            body,
            row=0,
            col=1,
            title="CAPACITY, TEMPERATURE & EVENT THRESHOLDS",
            fields=[
                ("cap_warn", "Capacity Warning Free %", str(cap.get("warning_pct", 20))),
                ("cap_crit", "Capacity Critical Free %", str(cap.get("critical_pct", 10))),
                ("temp_warn", "Temperature Warning (C)", str(temp.get("warning_c", 55))),
                ("temp_crit", "Temperature Critical (C)", str(temp.get("critical_c", 70))),
                ("evt_win", "Event Window (minutes)", str(evt.get("window_minutes", 15))),
                ("evt_warn", "Event Warning Count", str(evt.get("warning_count", 3))),
                ("evt_crit", "Event Critical Count", str(evt.get("critical_count", 10))),
                ("evt_reset", "Reset Storm Count", str(evt.get("reset_storm_count", 3))),
            ],
        )

        # Notifications panel
        notif = self._config.get("notifications", {})
        notif_panel = Panel(body)
        notif_panel.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 12))
        notif_panel.grid_columnconfigure(1, weight=1)

        tk.Label(
            notif_panel,
            text="NOTIFICATIONS",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))

        self._vars["notif_enabled"] = tk.BooleanVar(value=bool(notif.get("enabled", True)))
        self._vars["notif_crit"] = tk.BooleanVar(value=bool(notif.get("toast_on_critical", True)))
        self._vars["notif_warn"] = tk.BooleanVar(value=bool(notif.get("toast_on_warning", False)))
        self._vars["notif_sound"] = tk.BooleanVar(value=bool(notif.get("sound_enabled", False)))
        self._vars["notif_cooldown"] = tk.StringVar(value=str(notif.get("cooldown_seconds", 300)))

        checks = [
            ("notif_enabled", "Enable Windows Toast Notifications"),
            ("notif_crit", "Toast on CRITICAL / DEGRADED Alerts"),
            ("notif_warn", "Toast on WARNING Alerts"),
            ("notif_sound", "Enable Notification Sound"),
        ]
        for idx, (k, lbl) in enumerate(checks, start=1):
            ttk.Checkbutton(notif_panel, text=lbl, variable=self._vars[k], style="Cockpit.TCheckbutton").grid(
                row=idx, column=0, columnspan=2, sticky="w", padx=12, pady=3
            )

        tk.Label(
            notif_panel,
            text="Cooldown (seconds)",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small"],
        ).grid(row=5, column=0, sticky="w", padx=12, pady=(6, 12))
        ttk.Entry(notif_panel, textvariable=self._vars["notif_cooldown"], width=12, style="Cockpit.TEntry").grid(
            row=5, column=1, sticky="e", padx=12, pady=(6, 12)
        )

        # Startup & Log Retention panel
        sys_panel = Panel(body)
        sys_panel.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(0, 12))
        sys_panel.grid_columnconfigure(1, weight=1)

        tk.Label(
            sys_panel,
            text="STARTUP & LOG RETENTION",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))

        self._vars["startup_enabled"] = tk.BooleanVar(value=is_startup_task_registered())
        ttk.Checkbutton(
            sys_panel,
            text="Start at Windows Logon (Task Scheduler)",
            variable=self._vars["startup_enabled"],
            style="Cockpit.TCheckbutton",
            command=self._toggle_startup,
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=12, pady=4)

        self._vars["retention_days"] = tk.StringVar(value=str(self._config.get("retention_days", 90)))
        tk.Label(
            sys_panel,
            text="History Retention (days)",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small"],
        ).grid(row=2, column=0, sticky="w", padx=12, pady=4)
        ttk.Entry(sys_panel, textvariable=self._vars["retention_days"], width=12, style="Cockpit.TEntry").grid(
            row=2, column=1, sticky="e", padx=12, pady=4
        )

        log_cfg = self._config.get("logging", {})
        self._vars["log_level"] = tk.StringVar(value=str(log_cfg.get("level", "INFO")).upper())
        tk.Label(
            sys_panel,
            text="Application Log Level",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small"],
        ).grid(row=3, column=0, sticky="w", padx=12, pady=4)
        ttk.Combobox(
            sys_panel,
            textvariable=self._vars["log_level"],
            values=["DEBUG", "INFO", "WARNING", "ERROR"],
            state="readonly",
            width=12,
            style="Cockpit.TCombobox",
        ).grid(row=3, column=1, sticky="e", padx=12, pady=4)

        tk.Label(
            sys_panel,
            text="Essential error logging (logs/error.log) is permanently enforced and cannot be disabled.",
            bg=COLORS["panel"],
            fg=COLORS["healthy"],
            font=FONTS["small"],
            wraplength=360,
            justify="left",
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 12))

        self._status_lbl = tk.Label(
            body,
            text="",
            bg=COLORS["bg"],
            fg=COLORS["text_secondary"],
            font=FONTS["mono_sm"],
            anchor="w",
        )
        self._status_lbl.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 8))

    def _build_section(
        self,
        parent: tk.Misc,
        row: int,
        col: int,
        title: str,
        fields: list[tuple[str, str, str]],
    ) -> None:
        panel = Panel(parent)
        panel.grid(row=row, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 8 if col == 0 else 0), pady=(0, 12))
        panel.grid_columnconfigure(1, weight=1)

        tk.Label(
            panel,
            text=title,
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))

        for idx, (key, label, default_val) in enumerate(fields, start=1):
            tk.Label(
                panel,
                text=label,
                bg=COLORS["panel"],
                fg=COLORS["text_secondary"],
                font=FONTS["small"],
            ).grid(row=idx, column=0, sticky="w", padx=12, pady=4)
            var = tk.StringVar(value=default_val)
            self._vars[key] = var
            ttk.Entry(panel, textvariable=var, width=12, style="Cockpit.TEntry").grid(
                row=idx, column=1, sticky="e", padx=12, pady=4
            )
        tk.Frame(panel, bg=COLORS["panel"], height=6).grid(row=len(fields) + 1, column=0)

    def _toggle_startup(self) -> None:
        want = bool(self._vars["startup_enabled"].get())
        if want:
            ok, msg = register_startup_task()
        else:
            ok, msg = unregister_startup_task()
        if not ok:
            self._vars["startup_enabled"].set(is_startup_task_registered())
            self._status_lbl.configure(text=f"Task Scheduler error: {msg}", fg=COLORS["critical"])
        else:
            self._status_lbl.configure(text=f"Startup task updated: {msg}", fg=COLORS["healthy"])

    def _save(self) -> None:
        try:
            updated = copy.deepcopy(self._config)
            updated.setdefault("intervals", {})
            updated["intervals"]["availability"] = max(5, int(self._vars["int_availability"].get()))
            updated["intervals"]["disk"] = max(5, int(self._vars["int_disk"].get()))
            updated["intervals"]["events"] = max(5, int(self._vars["int_events"].get()))
            updated["intervals"]["filesystem"] = max(10, int(self._vars["int_filesystem"].get()))
            updated["intervals"]["smart"] = max(30, int(self._vars["int_smart"].get()))
            updated["intervals"]["report_hour"] = min(23, max(0, int(self._vars["int_report_hour"].get())))

            updated.setdefault("thresholds", {})
            updated["thresholds"].setdefault("capacity", {})
            updated["thresholds"]["capacity"]["warning_pct"] = float(self._vars["cap_warn"].get())
            updated["thresholds"]["capacity"]["critical_pct"] = float(self._vars["cap_crit"].get())

            updated["thresholds"].setdefault("temperature", {})
            updated["thresholds"]["temperature"]["warning_c"] = float(self._vars["temp_warn"].get())
            updated["thresholds"]["temperature"]["critical_c"] = float(self._vars["temp_crit"].get())

            updated["thresholds"].setdefault("event_alert_thresholds", {})
            updated["thresholds"]["event_alert_thresholds"]["window_minutes"] = max(1, int(self._vars["evt_win"].get()))
            updated["thresholds"]["event_alert_thresholds"]["warning_count"] = max(1, int(self._vars["evt_warn"].get()))
            updated["thresholds"]["event_alert_thresholds"]["critical_count"] = max(1, int(self._vars["evt_crit"].get()))
            updated["thresholds"]["event_alert_thresholds"]["reset_storm_count"] = max(1, int(self._vars["evt_reset"].get()))

            updated.setdefault("notifications", {})
            updated["notifications"]["enabled"] = bool(self._vars["notif_enabled"].get())
            updated["notifications"]["toast_on_critical"] = bool(self._vars["notif_crit"].get())
            updated["notifications"]["toast_on_warning"] = bool(self._vars["notif_warn"].get())
            updated["notifications"]["sound_enabled"] = bool(self._vars["notif_sound"].get())
            updated["notifications"]["cooldown_seconds"] = max(0, int(self._vars["notif_cooldown"].get()))

            updated["retention_days"] = max(1, int(self._vars["retention_days"].get()))
            updated.setdefault("logging", {})
            updated["logging"]["level"] = str(self._vars["log_level"].get()).upper()
        except ValueError as exc:
            self._status_lbl.configure(text=f"Invalid numeric setting: {exc}", fg=COLORS["critical"])
            return

        self._config = updated
        if self._on_save:
            ok, msg = self._on_save(updated)
            self._status_lbl.configure(
                text=msg,
                fg=COLORS["healthy"] if ok else COLORS["critical"],
            )
        else:
            self._status_lbl.configure(text="Settings validated.", fg=COLORS["healthy"])
