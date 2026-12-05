"""Windows toast notifications with silent fallback to UI callback and log."""

from __future__ import annotations

import logging
from collections.abc import Callable


class NotificationService:
    """Sends Windows 11 toast notifications via PowerShell WinRT with safe fallback."""

    def __init__(
        self,
        app_id: str = "SSD-Monitor",
        enabled: bool = True,
        ui_callback: Callable[[str, str, str], None] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.app_id = app_id
        self.enabled = enabled
        self.ui_callback = ui_callback
        self.logger = logger or logging.getLogger("ssd_monitor.application")

    def notify(self, title: str, message: str, severity: str = "INFO") -> bool:
        """Send a notification via WinRT toast; fall back silently to UI callback + log."""
        self.logger.info("[Notification][%s] %s: %s", severity, title, message)

        if self.ui_callback is not None:
            try:
                self.ui_callback(title, message, severity)
            except Exception:
                pass

        if not self.enabled:
            return False

        return self._send_windows_toast(title, message)

    def _send_windows_toast(self, title: str, message: str) -> bool:
        """Attempt PowerShell WinRT ToastNotification; never raises."""
        try:
            from utils.powershell import run_powershell
        except ImportError:
            return False

        safe_title = self._escape_xml(title).replace("@'", "").replace('"@', "").replace("'@", "")
        safe_msg = self._escape_xml(message).replace("@'", "").replace('"@', "").replace("'@", "")
        safe_app = self.app_id.replace("'", "''")

        ps_script = f"""
try {{
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
    $template = @'
<toast>
  <visual>
    <binding template="ToastText02">
      <text id="1">{safe_title}</text>
      <text id="2">{safe_msg}</text>
    </binding>
  </visual>
</toast>
'@
    $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
    $xml.LoadXml($template)
    $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
    $notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{safe_app}')
    $notifier.Show($toast)
    Write-Output "OK"
}} catch {{
    Write-Error $_.Exception.Message
    exit 1
}}
"""
        try:
            res = run_powershell(ps_script, timeout=8)
            return bool(getattr(res, "ok", False))
        except Exception:
            return False

    @staticmethod
    def _escape_xml(text: str) -> str:
        return (
            str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&apos;")
        )
