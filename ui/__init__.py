"""Shared UI theme, typography, and geometric cockpit widgets for SSD-Monitor."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Optional

COLORS = {
    "bg": "#09090B",
    "panel": "#18181B",
    "panel_alt": "#121215",
    "panel_hover": "#202025",
    "border": "#27272A",
    "border_strong": "#3F3F46",
    "text_primary": "#FAFAFA",
    "text_secondary": "#A1A1AA",
    "text_muted": "#71717A",
    "healthy": "#10B981",
    "healthy_bg": "#062E22",
    "warning": "#F59E0B",
    "warning_bg": "#332206",
    "critical": "#EF4444",
    "critical_bg": "#380D0D",
    "unknown": "#64748B",
    "unknown_bg": "#1E293B",
    "btn_bg": "#27272A",
    "btn_hover": "#3F3F46",
    "btn_active": "#18181B",
    "input_bg": "#111114",
    "selection": "#27272A",
}

FONTS = {
    "display": ("Segoe UI", 16, "bold"),
    "header": ("Segoe UI", 13, "bold"),
    "subheader": ("Segoe UI", 11, "bold"),
    "label": ("Segoe UI", 10),
    "label_bold": ("Segoe UI", 10, "bold"),
    "small": ("Segoe UI", 9),
    "small_bold": ("Segoe UI", 9, "bold"),
    "mono": ("Consolas", 10),
    "mono_bold": ("Consolas", 10, "bold"),
    "mono_lg": ("Consolas", 13, "bold"),
    "mono_sm": ("Consolas", 9),
}


def status_color(status: Optional[str]) -> str:
    """Return the semantic cockpit hex color for a status or severity string."""
    if not status:
        return COLORS["unknown"]
    norm = str(status).strip().upper()
    if norm in {"HEALTHY", "OK", "ONLINE", "CONNECTED", "AVAILABLE", "RESOLVED", "INFO", "INFORMATION", "HIGH"}:
        return COLORS["healthy"]
    if norm in {"GOOD WITH WARNINGS", "WARNING", "WARN", "MEDIUM", "ACKNOWLEDGED"}:
        return COLORS["warning"]
    if norm in {"DEGRADED", "CRITICAL", "ERROR", "OFFLINE", "DISCONNECTED", "MISSING", "ACTIVE", "FAILED", "UNHEALTHY"}:
        return COLORS["critical"]
    return COLORS["unknown"]


def status_bg(status: Optional[str]) -> str:
    """Return the muted dark badge background hex color for a status string."""
    color = status_color(status)
    if color == COLORS["healthy"]:
        return COLORS["healthy_bg"]
    if color == COLORS["warning"]:
        return COLORS["warning_bg"]
    if color == COLORS["critical"]:
        return COLORS["critical_bg"]
    return COLORS["unknown_bg"]


def configure_dark_theme(root: tk.Tk) -> None:
    """Configure ttk styles for the Dark Technical Cockpit palette."""
    root.configure(bg=COLORS["bg"])
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(
        ".",
        background=COLORS["bg"],
        foreground=COLORS["text_primary"],
        fieldbackground=COLORS["input_bg"],
        bordercolor=COLORS["border"],
        darkcolor=COLORS["border"],
        lightcolor=COLORS["border"],
        troughcolor=COLORS["input_bg"],
        font=FONTS["label"],
    )

    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Panel.TFrame", background=COLORS["panel"])
    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text_primary"])
    style.configure("Panel.TLabel", background=COLORS["panel"], foreground=COLORS["text_primary"])
    style.configure("Muted.TLabel", background=COLORS["panel"], foreground=COLORS["text_secondary"])

    style.configure(
        "Cockpit.TButton",
        background=COLORS["btn_bg"],
        foreground=COLORS["text_primary"],
        bordercolor=COLORS["border_strong"],
        focuscolor=COLORS["border"],
        padding=(12, 6),
        font=FONTS["label_bold"],
        relief="flat",
    )
    style.map(
        "Cockpit.TButton",
        background=[("active", COLORS["btn_hover"]), ("pressed", COLORS["btn_active"])],
        foreground=[("disabled", COLORS["text_muted"])],
    )

    style.configure(
        "Primary.TButton",
        background=COLORS["healthy_bg"],
        foreground=COLORS["healthy"],
        bordercolor=COLORS["healthy"],
        padding=(12, 6),
        font=FONTS["label_bold"],
        relief="flat",
    )
    style.map(
        "Primary.TButton",
        background=[("active", "#0A4231"), ("pressed", COLORS["healthy_bg"])],
    )

    style.configure(
        "Cockpit.TEntry",
        fieldbackground=COLORS["input_bg"],
        foreground=COLORS["text_primary"],
        insertcolor=COLORS["text_primary"],
        bordercolor=COLORS["border"],
        padding=5,
    )

    style.configure(
        "Cockpit.TCombobox",
        fieldbackground=COLORS["input_bg"],
        background=COLORS["btn_bg"],
        foreground=COLORS["text_primary"],
        arrowcolor=COLORS["text_secondary"],
        bordercolor=COLORS["border"],
        padding=4,
    )
    style.map(
        "Cockpit.TCombobox",
        fieldbackground=[("readonly", COLORS["input_bg"])],
        foreground=[("readonly", COLORS["text_primary"])],
        selectbackground=[("readonly", COLORS["input_bg"])],
        selectforeground=[("readonly", COLORS["text_primary"])],
    )

    style.configure(
        "Cockpit.TCheckbutton",
        background=COLORS["panel"],
        foreground=COLORS["text_primary"],
        focuscolor=COLORS["panel"],
        font=FONTS["label"],
    )
    style.map(
        "Cockpit.TCheckbutton",
        background=[("active", COLORS["panel"])],
    )

    style.configure(
        "Cockpit.Treeview",
        background=COLORS["panel"],
        foreground=COLORS["text_primary"],
        fieldbackground=COLORS["panel"],
        bordercolor=COLORS["border"],
        rowheight=28,
        font=FONTS["mono_sm"],
    )
    style.configure(
        "Cockpit.Treeview.Heading",
        background=COLORS["panel_alt"],
        foreground=COLORS["text_secondary"],
        bordercolor=COLORS["border"],
        relief="flat",
        font=FONTS["small_bold"],
        padding=(8, 6),
    )
    style.map(
        "Cockpit.Treeview",
        background=[("selected", COLORS["selection"])],
        foreground=[("selected", COLORS["text_primary"])],
    )
    style.map(
        "Cockpit.Treeview.Heading",
        background=[("active", COLORS["btn_bg"])],
    )

    style.configure(
        "Cockpit.Vertical.TScrollbar",
        background=COLORS["btn_bg"],
        troughcolor=COLORS["bg"],
        bordercolor=COLORS["border"],
        arrowcolor=COLORS["text_secondary"],
    )


class Panel(tk.Frame):
    """Elevated panel with 1px structural border (#18181B + #27272A)."""

    def __init__(self, parent: tk.Misc, bg: str = COLORS["panel"], border: str = COLORS["border"], **kwargs) -> None:
        super().__init__(
            parent,
            bg=bg,
            highlightbackground=border,
            highlightthickness=1,
            bd=0,
            **kwargs,
        )


class StatusDot(tk.Canvas):
    """Crisp geometric status indicator dot rendered on a Canvas."""

    def __init__(self, parent: tk.Misc, size: int = 10, bg: str = COLORS["panel"], status: str = "UNKNOWN") -> None:
        super().__init__(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
        self._size = size
        self._oval = self.create_oval(1, 1, size - 1, size - 1, fill=status_color(status), outline="")

    def set_status(self, status: Optional[str]) -> None:
        self.itemconfig(self._oval, fill=status_color(status))


class CapacityBar(tk.Canvas):
    """Geometric horizontal capacity bar with crisp 1px border."""

    def __init__(self, parent: tk.Misc, height: int = 8, bg: str = COLORS["panel"]) -> None:
        super().__init__(parent, height=height, bg=COLORS["input_bg"], highlightthickness=1, highlightbackground=COLORS["border"], bd=0)
        self._height = height
        self._pct = 0.0
        self._color = COLORS["healthy"]
        self.bind("<Configure>", self._redraw)

    def set_value(self, used_pct: Optional[float], status: Optional[str] = None) -> None:
        if used_pct is None:
            self._pct = 0.0
            self._color = COLORS["unknown"]
        else:
            self._pct = max(0.0, min(100.0, float(used_pct)))
            if status:
                self._color = status_color(status)
            elif self._pct >= 90.0:
                self._color = COLORS["critical"]
            elif self._pct >= 80.0:
                self._color = COLORS["warning"]
            else:
                self._color = COLORS["healthy"]
        self._redraw()

    def _redraw(self, _event=None) -> None:
        self.delete("bar")
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        fill_w = int((self._pct / 100.0) * w)
        if fill_w > 0:
            self.create_rectangle(0, 0, fill_w, h, fill=self._color, outline="", tags="bar")


class BadgeLabel(tk.Label):
    """Crisp uppercase text badge without emojis."""

    def __init__(self, parent: tk.Misc, text: str = "UNKNOWN", status: str = "UNKNOWN", **kwargs) -> None:
        fg = status_color(status)
        bg = status_bg(status)
        super().__init__(
            parent,
            text=text.upper(),
            fg=fg,
            bg=bg,
            font=FONTS["mono_sm"],
            padx=8,
            pady=2,
            highlightbackground=fg,
            highlightthickness=1,
            bd=0,
            **kwargs,
        )

    def set_status(self, text: str, status: Optional[str] = None) -> None:
        st = status if status is not None else text
        fg = status_color(st)
        bg = status_bg(st)
        self.configure(text=str(text).upper(), fg=fg, bg=bg, highlightbackground=fg)


class ScrollableFrame(tk.Frame):
    """Vertically scrollable container for dense cockpit views."""

    def __init__(self, parent: tk.Misc, bg: str = COLORS["bg"]) -> None:
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Cockpit.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=bg)

        self._window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

    def _on_inner_configure(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event) -> None:
        self.canvas.itemconfigure(self._window_id, width=event.width)

    def _bind_mousewheel(self, _event=None) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _event=None) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event) -> None:
        if self.canvas.winfo_exists():
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


__all__ = [
    "COLORS",
    "FONTS",
    "status_color",
    "status_bg",
    "configure_dark_theme",
    "Panel",
    "StatusDot",
    "CapacityBar",
    "BadgeLabel",
    "ScrollableFrame",
]
