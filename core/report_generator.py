"""CSV and self-contained HTML report generator using Python stdlib only."""

from __future__ import annotations

import csv
import html
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _assert_safe_output_path(path: Path) -> None:
    """Ensure reports are never written to monitored external drives E: or F:."""
    drive = path.resolve().drive.upper()
    if drive in ("E:", "F:"):
        raise ValueError(f"Refusing to write report to protected drive {drive}: {path}")


def _fmt_bytes(num: Any) -> str:
    if num is None:
        return "N/A"
    try:
        val = float(num)
    except (TypeError, ValueError):
        return "N/A"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(val) < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} PB"


class ReportGenerator:
    """Generates daily CSV reports and self-contained Dark/Clean HTML health reports."""

    def __init__(self, base_dir: str | Path = ".") -> None:
        self.base_dir = Path(base_dir)
        self.daily_dir = self.base_dir / "reports" / "daily"
        self.health_dir = self.base_dir / "reports" / "health"
        self._write_lock = threading.Lock()

    def generate_daily_csv(
        self,
        drive_rows: list[dict[str, Any]],
        output_path: str | Path | None = None,
    ) -> Path:
        """Write a daily summary CSV to reports/daily/."""
        if output_path is None:
            stamp = _utc_now().strftime("%Y-%m-%d")
            target = self.daily_dir / f"ssd_daily_report_{stamp}.csv"
        else:
            target = Path(output_path)

        _assert_safe_output_path(target)
        target.parent.mkdir(parents=True, exist_ok=True)

        fieldnames = [
            "timestamp_utc",
            "hardware_uid",
            "drive_label",
            "model",
            "bus_type",
            "is_connected",
            "availability_pct",
            "overall_status",
            "headline_reason",
            "temperature_c",
            "smart_status",
            "total_bytes",
            "free_bytes",
            "free_pct",
            "error_count",
            "reset_count",
            "filesystem_event_count",
            "active_alert_count",
        ]

        now_iso = _utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._write_lock:
            tmp_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    newline="",
                    encoding="utf-8",
                    dir=target.parent,
                    prefix=f".{target.stem}_",
                    suffix=".tmp",
                    delete=False,
                ) as f:
                    tmp_path = Path(f.name)
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    for row in drive_rows:
                        writer.writerow(
                            {
                                "timestamp_utc": row.get("timestamp_utc", now_iso),
                                "hardware_uid": row.get("hardware_uid", ""),
                                "drive_label": row.get("drive_label", ""),
                                "model": row.get("model", ""),
                                "bus_type": row.get("bus_type", ""),
                                "is_connected": row.get("is_connected", ""),
                                "availability_pct": row.get("availability_pct", ""),
                                "overall_status": row.get("overall_status", "UNKNOWN"),
                                "headline_reason": row.get("headline_reason", ""),
                                "temperature_c": row.get("temperature_c") if row.get("temperature_c") is not None else "NOT AVAILABLE",
                                "smart_status": row.get("smart_status", "NOT AVAILABLE"),
                                "total_bytes": row.get("total_bytes", ""),
                                "free_bytes": row.get("free_bytes", ""),
                                "free_pct": row.get("free_pct", ""),
                                "error_count": row.get("error_count", 0),
                                "reset_count": row.get("reset_count", 0),
                                "filesystem_event_count": row.get("filesystem_event_count", 0),
                                "active_alert_count": row.get("active_alert_count", 0),
                            }
                        )
                os.replace(tmp_path, target)
            except Exception:
                if tmp_path is not None:
                    tmp_path.unlink(missing_ok=True)
                raise

        return target

    def generate_health_html(
        self,
        drive_reports: list[dict[str, Any]],
        inventory: list[dict[str, Any]] | None = None,
        availability_stats: dict[str, float] | None = None,
        error_reset_counts: dict[str, dict[str, int]] | None = None,
        filesystem_events: list[dict[str, Any]] | None = None,
        smart_rows: list[dict[str, Any]] | None = None,
        capacity_trends: list[dict[str, Any]] | None = None,
        active_alerts: list[dict[str, Any]] | None = None,
        output_path: str | Path | None = None,
    ) -> Path:
        """Write a self-contained Dark/Clean HTML health report to reports/health/."""
        if output_path is None:
            stamp = _utc_now().strftime("%Y-%m-%d_%H%M%S")
            target = self.health_dir / f"ssd_health_report_{stamp}.html"
        else:
            target = Path(output_path)

        _assert_safe_output_path(target)
        target.parent.mkdir(parents=True, exist_ok=True)

        inventory = inventory or []
        availability_stats = availability_stats or {}
        error_reset_counts = error_reset_counts or {}
        filesystem_events = filesystem_events or []
        smart_rows = smart_rows or []
        capacity_trends = capacity_trends or []
        active_alerts = active_alerts or []

        generated_at = _utc_now().strftime("%Y-%m-%d %H:%M:%S UTC")

        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SSD Monitor — Health &amp; Diagnostics Report</title>
<style>
  :root {{
    --bg: #0d1117;
    --panel: #161b22;
    --border: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --ok: #3fb950;
    --warn: #d29922;
    --deg: #f0883e;
    --crit: #f85149;
    --unk: #8b949e;
    --accent: #58a6ff;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px;
    background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.5;
  }}
  .container {{ max-width: 1200px; margin: 0 auto; }}
  header {{
    display: flex; justify-content: space-between; align-items: baseline;
    border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 24px;
  }}
  h1 {{ margin: 0; font-size: 1.5rem; color: var(--accent); }}
  h2 {{ font-size: 1.15rem; margin: 28px 0 12px; color: var(--text); border-left: 3px solid var(--accent); padding-left: 10px; }}
  .meta {{ color: var(--muted); font-size: 0.9rem; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }}
  .card {{
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 8px; padding: 16px;
  }}
  .badge {{
    display: inline-block; padding: 2px 8px; border-radius: 12px;
    font-size: 0.78rem; font-weight: 600; letter-spacing: 0.03em;
  }}
  .st-HEALTHY {{ background: rgba(63,185,80,0.18); color: var(--ok); border: 1px solid var(--ok); }}
  .st-GOOD_WITH_WARNINGS {{ background: rgba(210,153,34,0.18); color: var(--warn); border: 1px solid var(--warn); }}
  .st-DEGRADED {{ background: rgba(240,136,62,0.18); color: var(--deg); border: 1px solid var(--deg); }}
  .st-CRITICAL {{ background: rgba(248,81,73,0.18); color: var(--crit); border: 1px solid var(--crit); }}
  .st-UNKNOWN {{ background: rgba(139,148,158,0.18); color: var(--unk); border: 1px solid var(--unk); }}
  table {{ width: 100%; border-collapse: collapse; background: var(--panel); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }}
  th, td {{ padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--border); font-size: 0.9rem; }}
  th {{ background: #1c2128; color: var(--muted); font-weight: 600; }}
  ul {{ margin: 6px 0 0 18px; padding: 0; }}
  li {{ margin-bottom: 4px; font-size: 0.9rem; }}
  .section-label {{ font-size: 0.8rem; text-transform: uppercase; color: var(--muted); margin-top: 10px; }}
  .empty {{ color: var(--muted); font-style: italic; }}
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>SSD Monitor — Health &amp; Diagnostics Report</h1>
    <div class="meta">Generated: {html.escape(generated_at)}</div>
  </header>

  <h2>5-Dimension Health Assessment</h2>
  <div class="grid">
    {self._render_health_cards(drive_reports)}
  </div>

  <h2>Drive Inventory &amp; Availability</h2>
  {self._render_inventory_table(inventory, availability_stats, error_reset_counts)}

  <h2>SMART &amp; Temperature Telemetry</h2>
  {self._render_smart_table(smart_rows)}

  <h2>Capacity Trends</h2>
  {self._render_capacity_table(capacity_trends)}

  <h2>Active Alerts</h2>
  {self._render_alerts_table(active_alerts)}

  <h2>Recent Filesystem Events</h2>
  {self._render_fs_events_table(filesystem_events)}
</div>
</body>
</html>
"""
        with self._write_lock:
            tmp_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=target.parent,
                    prefix=f".{target.stem}_",
                    suffix=".tmp",
                    delete=False,
                ) as f:
                    tmp_path = Path(f.name)
                    f.write(doc)
                os.replace(tmp_path, target)
            except Exception:
                if tmp_path is not None:
                    tmp_path.unlink(missing_ok=True)
                raise
        return target

    @staticmethod
    def _badge(status: str) -> str:
        safe = html.escape(status or "UNKNOWN")
        cls = "st-" + safe.replace(" ", "_")
        return f'<span class="badge {cls}">{safe}</span>'

    def _render_health_cards(self, reports: list[dict[str, Any]]) -> str:
        if not reports:
            return '<div class="card empty">No drive health evaluations available.</div>'
        cards: list[str] = []
        for rep in reports:
            label = html.escape(str(rep.get("drive_label", "Unknown Drive")))
            status = str(rep.get("overall_status", "UNKNOWN"))
            reason = html.escape(str(rep.get("headline_reason", "")))
            dims = rep.get("dimensions", {})
            dim_rows = "".join(
                f"<li><strong>{html.escape(str(d.get('name', k)))}:</strong> "
                f"{self._badge(str(d.get('status', 'UNKNOWN')))} — "
                f"{html.escape(str(d.get('summary', '')))}</li>"
                for k, d in dims.items()
            )
            facts = "".join(f"<li>{html.escape(str(f))}</li>" for f in rep.get("confirmed_facts", []))
            causes = "".join(f"<li>{html.escape(str(c))}</li>" for c in rep.get("possible_causes", []))
            cards.append(
                f"""<div class="card">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
    <strong>{label}</strong>
    {self._badge(status)}
  </div>
  <div class="meta" style="margin-bottom:10px;">{reason}</div>
  <div class="section-label">Dimensions</div>
  <ul>{dim_rows}</ul>
  <div class="section-label">Confirmed Facts</div>
  <ul>{facts or '<li class="empty">None recorded</li>'}</ul>
  <div class="section-label">Possible Causes</div>
  <ul>{causes or '<li class="empty">None</li>'}</ul>
</div>"""
            )
        return "\n".join(cards)

    @staticmethod
    def _render_inventory_table(
        inventory: list[dict[str, Any]],
        availability: dict[str, float],
        counts: dict[str, dict[str, int]],
    ) -> str:
        if not inventory:
            return '<div class="card empty">No drives discovered.</div>'
        rows: list[str] = []
        for dev in inventory:
            uid = str(dev.get("hardware_uid", ""))
            avail = availability.get(uid)
            avail_str = f"{avail:.1f}%" if avail is not None else "N/A"
            c = counts.get(uid, {})
            rows.append(
                "<tr>"
                f"<td>{html.escape(str(dev.get('drive_letter', '-')))}</td>"
                f"<td>{html.escape(str(dev.get('model', 'Unknown')))}</td>"
                f"<td>{html.escape(str(dev.get('bus_type', 'Unknown')))}</td>"
                f"<td>{html.escape(uid)} ({html.escape(str(dev.get('uid_confidence', 'LOW')))})</td>"
                f"<td>{'Connected' if dev.get('is_connected', True) else 'Disconnected'}</td>"
                f"<td>{avail_str}</td>"
                f"<td>{int(c.get('errors', 0))}</td>"
                f"<td>{int(c.get('resets', 0))}</td>"
                "</tr>"
            )
        return (
            "<table><thead><tr>"
            "<th>Drive</th><th>Model</th><th>Bus</th><th>Hardware UID</th>"
            "<th>State</th><th>Availability</th><th>Errors</th><th>Resets</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )

    @staticmethod
    def _render_smart_table(smart_rows: list[dict[str, Any]]) -> str:
        if not smart_rows:
            return '<div class="card empty">No SMART telemetry recorded.</div>'
        rows: list[str] = []
        for s in smart_rows:
            temp = s.get("temperature_c")
            temp_str = f"{float(temp):.1f} °C" if temp is not None else "NOT AVAILABLE"
            wear = s.get("wear")
            wear_str = f"{float(wear):.0f}%" if wear is not None else "NOT AVAILABLE"
            re_err = s.get("read_errors_total")
            wr_err = s.get("write_errors_total")
            rows.append(
                "<tr>"
                f"<td>{html.escape(str(s.get('hardware_uid', '')))}</td>"
                f"<td>{html.escape(str(s.get('status', 'NOT AVAILABLE')))}</td>"
                f"<td>{temp_str}</td>"
                f"<td>{wear_str}</td>"
                f"<td>{re_err if re_err is not None else 'NOT AVAILABLE'}</td>"
                f"<td>{wr_err if wr_err is not None else 'NOT AVAILABLE'}</td>"
                f"<td>{html.escape(str(s.get('timestamp_utc', '')))}</td>"
                "</tr>"
            )
        return (
            "<table><thead><tr>"
            "<th>Hardware UID</th><th>SMART State</th><th>Temperature</th>"
            "<th>Wear</th><th>Read Errors</th><th>Write Errors</th><th>Sampled At</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )

    @staticmethod
    def _render_capacity_table(trends: list[dict[str, Any]]) -> str:
        if not trends:
            return '<div class="card empty">No capacity data recorded.</div>'
        rows: list[str] = []
        for t in trends:
            rows.append(
                "<tr>"
                f"<td>{html.escape(str(t.get('drive_letter', '-')))}</td>"
                f"<td>{html.escape(str(t.get('filesystem', '-')))}</td>"
                f"<td>{_fmt_bytes(t.get('total_bytes'))}</td>"
                f"<td>{_fmt_bytes(t.get('used_bytes'))}</td>"
                f"<td>{_fmt_bytes(t.get('free_bytes'))}</td>"
                f"<td>{t.get('free_pct', 'N/A')}%</td>"
                f"<td>{html.escape(str(t.get('delta_text', '—')))}</td>"
                "</tr>"
            )
        return (
            "<table><thead><tr>"
            "<th>Drive</th><th>FS</th><th>Total</th><th>Used</th><th>Free</th><th>Free %</th><th>Trend</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )

    def _render_alerts_table(self, alerts: list[dict[str, Any]]) -> str:
        if not alerts:
            return '<div class="card empty">No active alerts.</div>'
        rows: list[str] = []
        for a in alerts:
            rows.append(
                "<tr>"
                f"<td>{self._badge(str(a.get('severity', 'UNKNOWN')))}</td>"
                f"<td>{html.escape(str(a.get('drive_label') or a.get('hardware_uid') or ''))}</td>"
                f"<td>{html.escape(str(a.get('title', '')))}</td>"
                f"<td>{html.escape(str(a.get('message', '')))}</td>"
                f"<td>{int(a.get('total_count') or a.get('occurrence_count') or 1)}</td>"
                f"<td>{html.escape(str(a.get('first_seen') or a.get('first_seen_utc') or ''))}</td>"
                f"<td>{html.escape(str(a.get('last_seen') or a.get('last_seen_utc') or ''))}</td>"
                f"<td>{html.escape(str(a.get('status', 'ACTIVE')))}</td>"
                "</tr>"
            )
        return (
            "<table><thead><tr>"
            "<th>Severity</th><th>Target</th><th>Title</th><th>Details</th>"
            "<th>Count</th><th>First Seen</th><th>Last Seen</th><th>Status</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )

    @staticmethod
    def _render_fs_events_table(events: list[dict[str, Any]]) -> str:
        if not events:
            return '<div class="card empty">No recent filesystem events.</div>'
        rows: list[str] = []
        for e in events[:50]:
            rows.append(
                "<tr>"
                f"<td>{html.escape(str(e.get('time_created_utc', '')))}</td>"
                f"<td>{html.escape(str(e.get('provider', '')))}</td>"
                f"<td>{html.escape(str(e.get('event_id', '')))}</td>"
                f"<td>{html.escape(str(e.get('correlation_confidence', 'UNMAPPED')))}</td>"
                f"<td>{html.escape(str(e.get('message', ''))[:200])}</td>"
                "</tr>"
            )
        return (
            "<table><thead><tr>"
            "<th>Time (UTC)</th><th>Provider</th><th>Event ID</th><th>Correlation</th><th>Message</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )
