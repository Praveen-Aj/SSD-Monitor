"""Alerts page with Active, Acknowledged, Resolved tabs and operator actions."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Optional

from ui import COLORS, FONTS, Panel
from utils.helpers import utc_to_local_str


def _compute_window(first_seen: Optional[str], last_seen: Optional[str]) -> str:
    if not first_seen or not last_seen:
        return "0s"
    if first_seen == last_seen:
        return "0s"
    return f"{utc_to_local_str(first_seen, '%H:%M:%S')} -> {utc_to_local_str(last_seen, '%H:%M:%S')}"


class AlertsPage(tk.Frame):
    """Deduplicated alert management view with Acknowledge and Resolve actions."""

    def __init__(
        self,
        parent: tk.Misc,
        on_acknowledge: Optional[Callable[[str], None]] = None,
        on_resolve: Optional[Callable[[str], None]] = None,
        on_refresh: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._on_acknowledge = on_acknowledge
        self._on_resolve = on_resolve
        self._on_refresh = on_refresh

        self._active_tab: str = "ACTIVE"
        self._all_alerts: list[dict[str, Any]] = []
        self._row_map: dict[str, dict[str, Any]] = {}

        self.grid_rowconfigure(2, weight=3)
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Header
        hdr = tk.Frame(self, bg=COLORS["bg"])
        hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        hdr.grid_columnconfigure(0, weight=1)

        tk.Label(
            hdr,
            text="ALERTS // DEDUPLICATED INCIDENTS",
            bg=COLORS["bg"],
            fg=COLORS["text_primary"],
            font=FONTS["header"],
        ).grid(row=0, column=0, sticky="w")

        # Tab + Action bar
        bar = Panel(self)
        bar.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))
        bar.grid_columnconfigure(1, weight=1)

        tabs_frame = tk.Frame(bar, bg=COLORS["panel"])
        tabs_frame.grid(row=0, column=0, sticky="w", padx=10, pady=8)

        self._tab_buttons: dict[str, tk.Button] = {}
        for tab_name in ("ACTIVE", "ACKNOWLEDGED", "RESOLVED", "ALL"):
            btn = tk.Button(
                tabs_frame,
                text=tab_name,
                bg=COLORS["btn_bg"],
                fg=COLORS["text_secondary"],
                activebackground=COLORS["btn_hover"],
                activeforeground=COLORS["text_primary"],
                relief="flat",
                bd=0,
                padx=12,
                pady=5,
                font=FONTS["mono_sm"],
                cursor="hand2",
                command=lambda t=tab_name: self._set_tab(t),
            )
            btn.pack(side="left", padx=(0, 6))
            self._tab_buttons[tab_name] = btn

        actions = tk.Frame(bar, bg=COLORS["panel"])
        actions.grid(row=0, column=2, sticky="e", padx=10, pady=8)

        ttk.Button(actions, text="Acknowledge", style="Cockpit.TButton", command=self._ack_selected).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(actions, text="Resolve", style="Primary.TButton", command=self._resolve_selected).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(actions, text="Refresh", style="Cockpit.TButton", command=self._handle_refresh).pack(side="left")

        # Table
        table_panel = Panel(self)
        table_panel.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 10))
        table_panel.grid_rowconfigure(0, weight=1)
        table_panel.grid_columnconfigure(0, weight=1)

        cols = ("severity", "status", "drive", "category", "title", "count", "first_seen", "last_seen", "window")
        self._tree = ttk.Treeview(
            table_panel,
            columns=cols,
            show="headings",
            style="Cockpit.Treeview",
            selectmode="browse",
        )
        col_defs = {
            "severity": ("Severity", 90),
            "status": ("Status", 110),
            "drive": ("Drive", 110),
            "category": ("Category", 95),
            "title": ("Title", 250),
            "count": ("Count", 60),
            "first_seen": ("First Seen (Local)", 150),
            "last_seen": ("Last Seen (Local)", 150),
            "window": ("Time Window", 130),
        }
        for col, (lbl, w) in col_defs.items():
            self._tree.heading(col, text=lbl)
            self._tree.column(col, width=w, anchor="w" if col in ("title", "drive") else "center")

        vsb = ttk.Scrollbar(table_panel, orient="vertical", command=self._tree.yview, style="Cockpit.Vertical.TScrollbar")
        self._tree.configure(yscrollcommand=vsb.set)
        self._tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self._tree.bind("<<TreeviewSelect>>", self._on_select_row)

        # Detail Inspector
        insp = Panel(self)
        insp.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 12))
        insp.grid_rowconfigure(1, weight=1)
        insp.grid_columnconfigure(0, weight=1)

        tk.Label(
            insp,
            text="ALERT DETAILS",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))

        self._detail_text = tk.Text(
            insp,
            height=5,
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
        self._detail_text.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))

        self._style_tabs()

    def _style_tabs(self) -> None:
        for name, btn in self._tab_buttons.items():
            if name == self._active_tab:
                btn.configure(bg=COLORS["border_strong"], fg=COLORS["text_primary"])
            else:
                btn.configure(bg=COLORS["btn_bg"], fg=COLORS["text_secondary"])

    def _set_tab(self, tab_name: str) -> None:
        self._active_tab = tab_name
        self._style_tabs()
        self._render_table()

    def _handle_refresh(self) -> None:
        if self._on_refresh:
            self._on_refresh()

    def _get_selected_alert_key(self) -> Optional[str]:
        sel = self._tree.selection()
        if not sel:
            return None
        alert = self._row_map.get(sel[0])
        if not alert:
            return None
        return str(alert.get("alert_key") or alert.get("id") or "")

    def _ack_selected(self) -> None:
        key = self._get_selected_alert_key()
        if key and self._on_acknowledge:
            self._on_acknowledge(key)

    def _resolve_selected(self) -> None:
        key = self._get_selected_alert_key()
        if key and self._on_resolve:
            self._on_resolve(key)

    def update_alerts(self, alerts: list[dict[str, Any]]) -> None:
        """Update alert list and tab counts."""
        self._all_alerts = list(alerts or [])
        counts = {"ACTIVE": 0, "ACKNOWLEDGED": 0, "RESOLVED": 0, "ALL": len(self._all_alerts)}
        for a in self._all_alerts:
            st = str(a.get("status") or "ACTIVE").upper()
            if st in counts:
                counts[st] += 1
        for name, btn in self._tab_buttons.items():
            btn.configure(text=f"{name} ({counts[name]})")
        self._render_table()

    def _render_table(self) -> None:
        self._tree.delete(*self._tree.get_children())
        self._row_map.clear()

        items = [
            a
            for a in self._all_alerts
            if self._active_tab == "ALL" or str(a.get("status") or "ACTIVE").upper() == self._active_tab
        ]

        for idx, a in enumerate(items):
            sev = str(a.get("severity") or "WARNING").upper()
            st = str(a.get("status") or "ACTIVE").upper()
            drive = str(a.get("drive_label") or a.get("drive_letter") or a.get("hardware_uid") or "System")
            cat = str(a.get("category") or "GENERAL")
            title = str(a.get("title") or a.get("alert_key") or "")
            count = str(a.get("occurrence_count") or a.get("total_count") or 1)
            first_iso = a.get("first_seen_utc") or a.get("first_seen")
            last_iso = a.get("last_seen_utc") or a.get("last_seen")
            first_local = utc_to_local_str(first_iso) or "N/A"
            last_local = utc_to_local_str(last_iso) or "N/A"
            window = a.get("time_window") or _compute_window(first_iso, last_iso)

            iid = f"alert_{idx}"
            self._row_map[iid] = a
            self._tree.insert(
                "",
                "end",
                iid=iid,
                values=(sev, st, drive, cat, title, count, first_local, last_local, window),
            )

    def _on_select_row(self, _event=None) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        a = self._row_map.get(sel[0])
        if not a:
            return
        lines = [
            f"Alert Key:  {a.get('alert_key', 'N/A')}   |   Status: {a.get('status', 'N/A')}   |   Severity: {a.get('severity', 'N/A')}",
            f"Device:     {a.get('drive_label') or a.get('drive_letter') or a.get('hardware_uid') or 'N/A'}   |   Occurrences: {a.get('occurrence_count') or a.get('total_count') or 1}",
            f"Message:    {a.get('message', '')}",
        ]
        self._detail_text.configure(state="normal")
        self._detail_text.delete("1.0", "end")
        self._detail_text.insert("end", "\n".join(lines))
        self._detail_text.configure(state="disabled")
