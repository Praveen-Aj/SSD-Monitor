"""Event History page with multi-field filtering and message inspector."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Optional

from ui import COLORS, FONTS, Panel
from utils.helpers import utc_to_local_str


class EventHistoryPage(tk.Frame):
    """Filterable Windows storage/filesystem event log viewer."""

    def __init__(self, parent: tk.Misc, target_drives: Optional[list[str]] = None) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._target_drives = [d.upper().rstrip(":") for d in (target_drives or ["C", "E", "F"])]
        self._all_events: list[dict[str, Any]] = []
        self._filtered_events: list[dict[str, Any]] = []
        self._row_map: dict[str, dict[str, Any]] = {}

        self.grid_rowconfigure(2, weight=3)
        self.grid_rowconfigure(3, weight=2)
        self.grid_columnconfigure(0, weight=1)

        # Header
        hdr = tk.Frame(self, bg=COLORS["bg"])
        hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        hdr.grid_columnconfigure(0, weight=1)

        tk.Label(
            hdr,
            text="WINDOWS STORAGE EVENTS // HISTORY",
            bg=COLORS["bg"],
            fg=COLORS["text_primary"],
            font=FONTS["header"],
        ).grid(row=0, column=0, sticky="w")

        self._count_lbl = tk.Label(
            hdr,
            text="0 EVENTS",
            bg=COLORS["bg"],
            fg=COLORS["text_secondary"],
            font=FONTS["mono_sm"],
        )
        self._count_lbl.grid(row=0, column=1, sticky="e")

        # Filter bar
        flt = Panel(self)
        flt.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))

        drive_vals = ["ALL"] + [f"{d}:" for d in self._target_drives] + ["UNMAPPED"]
        self._drive_var = tk.StringVar(value="ALL")
        self._event_id_var = tk.StringVar(value="")
        self._severity_var = tk.StringVar(value="ALL")
        self._date_var = tk.StringVar(value="")

        pad_x = (12, 8)
        tk.Label(flt, text="Drive", bg=COLORS["panel"], fg=COLORS["text_secondary"], font=FONTS["small"]).pack(
            side="left", padx=pad_x, pady=10
        )
        drive_cb = ttk.Combobox(
            flt,
            textvariable=self._drive_var,
            values=drive_vals,
            state="readonly",
            width=12,
            style="Cockpit.TCombobox",
        )
        drive_cb.pack(side="left", padx=(0, 12), pady=8)
        drive_cb.bind("<<ComboboxSelected>>", lambda _e: self.apply_filters())

        tk.Label(flt, text="Event ID", bg=COLORS["panel"], fg=COLORS["text_secondary"], font=FONTS["small"]).pack(
            side="left", padx=(0, 6), pady=10
        )
        eid_entry = ttk.Entry(flt, textvariable=self._event_id_var, width=10, style="Cockpit.TEntry")
        eid_entry.pack(side="left", padx=(0, 12), pady=8)
        eid_entry.bind("<Return>", lambda _e: self.apply_filters())

        tk.Label(flt, text="Severity", bg=COLORS["panel"], fg=COLORS["text_secondary"], font=FONTS["small"]).pack(
            side="left", padx=(0, 6), pady=10
        )
        sev_cb = ttk.Combobox(
            flt,
            textvariable=self._severity_var,
            values=["ALL", "CRITICAL", "ERROR", "WARNING", "INFORMATION"],
            state="readonly",
            width=14,
            style="Cockpit.TCombobox",
        )
        sev_cb.pack(side="left", padx=(0, 12), pady=8)
        sev_cb.bind("<<ComboboxSelected>>", lambda _e: self.apply_filters())

        tk.Label(flt, text="Date (YYYY-MM-DD)", bg=COLORS["panel"], fg=COLORS["text_secondary"], font=FONTS["small"]).pack(
            side="left", padx=(0, 6), pady=10
        )
        date_entry = ttk.Entry(flt, textvariable=self._date_var, width=13, style="Cockpit.TEntry")
        date_entry.pack(side="left", padx=(0, 12), pady=8)
        date_entry.bind("<Return>", lambda _e: self.apply_filters())

        ttk.Button(flt, text="Apply", style="Cockpit.TButton", command=self.apply_filters).pack(
            side="left", padx=(0, 6), pady=8
        )
        ttk.Button(flt, text="Reset", style="Cockpit.TButton", command=self._reset_filters).pack(
            side="left", padx=(0, 12), pady=8
        )

        # Treeview table
        table_panel = Panel(self)
        table_panel.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 10))
        table_panel.grid_rowconfigure(0, weight=1)
        table_panel.grid_columnconfigure(0, weight=1)

        cols = ("timestamp", "source", "event_id", "severity", "device", "confidence", "summary")
        self._tree = ttk.Treeview(
            table_panel,
            columns=cols,
            show="headings",
            style="Cockpit.Treeview",
            selectmode="browse",
        )
        headings = {
            "timestamp": ("Local Timestamp", 160),
            "source": ("Source", 130),
            "event_id": ("ID", 65),
            "severity": ("Severity", 95),
            "device": ("Device / Drive", 130),
            "confidence": ("Correlation", 110),
            "summary": ("Message Summary", 420),
        }
        for col, (label, width) in headings.items():
            self._tree.heading(col, text=label)
            self._tree.column(col, width=width, anchor="w" if col in ("source", "summary", "device") else "center")

        vsb = ttk.Scrollbar(table_panel, orient="vertical", command=self._tree.yview, style="Cockpit.Vertical.TScrollbar")
        self._tree.configure(yscrollcommand=vsb.set)
        self._tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self._tree.bind("<<TreeviewSelect>>", self._on_select_row)

        # Message Inspector
        insp = Panel(self)
        insp.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 12))
        insp.grid_rowconfigure(1, weight=1)
        insp.grid_columnconfigure(0, weight=1)

        tk.Label(
            insp,
            text="EVENT MESSAGE INSPECTOR",
            bg=COLORS["panel"],
            fg=COLORS["text_secondary"],
            font=FONTS["small_bold"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))

        self._inspector = tk.Text(
            insp,
            height=7,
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
        self._inspector.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))

    def _reset_filters(self) -> None:
        self._drive_var.set("ALL")
        self._event_id_var.set("")
        self._severity_var.set("ALL")
        self._date_var.set("")
        self.apply_filters()

    def update_events(self, events: list[dict[str, Any]]) -> None:
        """Replace event buffer and re-apply active filters."""
        self._all_events = list(events or [])
        self.apply_filters()

    def apply_filters(self) -> None:
        drive_f = self._drive_var.get().strip().upper()
        eid_f = self._event_id_var.get().strip()
        sev_f = self._severity_var.get().strip().upper()
        date_f = self._date_var.get().strip()

        filtered: list[dict[str, Any]] = []
        for evt in self._all_events:
            dl = str(evt.get("drive_letter") or "").upper().rstrip(":")
            corr = str(evt.get("correlation_status") or "UNMAPPED").upper()
            if drive_f != "ALL":
                if drive_f == "UNMAPPED":
                    if dl or corr not in ("UNMAPPED", "UNKNOWN", ""):
                        continue
                else:
                    target_l = drive_f.rstrip(":")
                    if dl != target_l:
                        continue

            if eid_f:
                if str(evt.get("event_id") or "") != eid_f:
                    continue

            sev = str(evt.get("level") or "").upper()
            if sev_f != "ALL" and sev_f not in sev:
                continue

            local_ts = utc_to_local_str(evt.get("time_created_utc"))
            if date_f and not local_ts.startswith(date_f):
                continue

            filtered.append(evt)

        self._filtered_events = filtered
        self._render_table()

    def _render_table(self) -> None:
        self._tree.delete(*self._tree.get_children())
        self._row_map.clear()

        for idx, evt in enumerate(self._filtered_events):
            local_ts = utc_to_local_str(evt.get("time_created_utc")) or "N/A"
            provider = str(evt.get("provider") or "Unknown")
            eid = str(evt.get("event_id") or "")
            sev = str(evt.get("level") or "UNKNOWN").upper()
            dl = str(evt.get("drive_letter") or "").rstrip(":")
            hw_uid = str(evt.get("hardware_uid") or "")
            device_disp = f"{dl}:" if dl else (hw_uid[:18] if hw_uid else "Unmapped")
            corr = str(evt.get("correlation_status") or "UNMAPPED").upper()
            msg = str(evt.get("message") or "").replace("\r", " ").replace("\n", " ").strip()
            summary = msg[:110] + ("..." if len(msg) > 110 else "")

            iid = f"evt_{idx}"
            self._row_map[iid] = evt
            self._tree.insert("", "end", iid=iid, values=(local_ts, provider, eid, sev, device_disp, corr, summary))

        self._count_lbl.configure(text=f"{len(self._filtered_events)} / {len(self._all_events)} EVENTS")

    def _on_select_row(self, _event=None) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        evt = self._row_map.get(sel[0])
        if not evt:
            return

        local_ts = utc_to_local_str(evt.get("time_created_utc"))
        lines = [
            f"Provider:    {evt.get('provider', 'N/A')}   |   Event ID: {evt.get('event_id', 'N/A')}   |   Record ID: {evt.get('record_id', 'N/A')}",
            f"Local Time:  {local_ts or 'N/A'}   |   UTC: {evt.get('time_created_utc', 'N/A')}",
            f"Severity:    {evt.get('level', 'N/A')}   |   Drive: {evt.get('drive_letter') or 'N/A'}   |   Disk #: {evt.get('disk_number') if evt.get('disk_number') is not None else 'N/A'}",
            f"Correlation: {evt.get('correlation_status', 'UNMAPPED')} ({evt.get('correlation_reason') or 'No correlation note'})",
            f"Hardware UID:{evt.get('hardware_uid') or 'N/A'}",
            "-" * 88,
            str(evt.get("message") or "(No message body)"),
        ]
        self._inspector.configure(state="normal")
        self._inspector.delete("1.0", "end")
        self._inspector.insert("end", "\n".join(lines))
        self._inspector.configure(state="disabled")
