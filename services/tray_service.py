"""Native Windows System Tray and frameless browser App Window launcher (stdlib only)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from collections.abc import Callable

from utils.logger import get_logger, log_essential_error

_logger = get_logger("tray")


def open_app_window(url: str = "http://127.0.0.1:8000") -> bool:
    """Open SSD-Monitor in a dedicated frameless Edge/Chrome app window, or default browser."""
    candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            try:
                subprocess.Popen(
                    [exe, f"--app={url}", "--window-size=1360,860"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
            except Exception as exc:
                log_essential_error("Tray Popen failed for %s: %s", exe, exc, exc_info=True)
                continue
    return webbrowser.open(url)


class WindowsTrayIcon:
    """Lightweight Win32 Shell_NotifyIconW tray icon using Python stdlib ctypes."""

    WM_USER = 0x0400
    WM_TRAYICON = WM_USER + 20
    WM_COMMAND = 0x0111
    WM_DESTROY = 0x0002
    WM_LBUTTONDBLCLK = 0x0203
    WM_RBUTTONUP = 0x0205

    NIM_ADD = 0x00000000
    NIM_MODIFY = 0x00000001
    NIM_DELETE = 0x00000002
    NIF_MESSAGE = 0x00000001
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004

    ID_OPEN = 1001
    ID_STATUS = 1002
    ID_QUIT = 1003

    def __init__(
        self,
        url: str = "http://127.0.0.1:8000",
        status_provider: Callable[[], str] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self.url = url
        self.status_provider = status_provider or (lambda: "SSD-Monitor: Monitoring Active")
        self.on_quit = on_quit
        self._thread: threading.Thread | None = None
        self._hwnd: int | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        if sys.platform != "win32":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="SSDMonitorTray", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if sys.platform == "win32" and self._hwnd:
            try:
                import ctypes
                ctypes.windll.user32.PostMessageW(self._hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception as exc:
                log_essential_error("Tray PostMessageW(WM_CLOSE) failed: %s", exc, exc_info=True)
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            shell32 = ctypes.windll.shell32
            kernel32 = ctypes.windll.kernel32

            WNDPROC = ctypes.WINFUNCTYPE(wintypes.LPARAM, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.DefWindowProcW.restype = wintypes.LPARAM

            class WNDCLASS(ctypes.Structure):
                _fields_ = [
                    ("style", wintypes.UINT),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                ]

            class NOTIFYICONDATA(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("hWnd", wintypes.HWND),
                    ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT),
                    ("hIcon", wintypes.HICON),
                    ("szTip", wintypes.WCHAR * 128),
                ]

            def _wnd_proc(hwnd, msg, wparam, lparam):
                if msg == self.WM_TRAYICON:
                    if lparam == self.WM_LBUTTONDBLCLK:
                        open_app_window(self.url)
                    elif lparam == self.WM_RBUTTONUP:
                        menu = user32.CreatePopupMenu()
                        tip_text = self.status_provider()[:60]
                        user32.AppendMenuW(menu, 0x00000001, self.ID_STATUS, tip_text)  # MF_GRAYED
                        user32.AppendMenuW(menu, 0x00000800, 0, None)  # MF_SEPARATOR
                        user32.AppendMenuW(menu, 0x00000000, self.ID_OPEN, "Open SSD-Monitor")
                        user32.AppendMenuW(menu, 0x00000000, self.ID_QUIT, "Quit SSD-Monitor")
                        pt = wintypes.POINT()
                        user32.GetCursorPos(ctypes.byref(pt))
                        user32.SetForegroundWindow(hwnd)
                        user32.TrackPopupMenu(menu, 0x0100, pt.x, pt.y, 0, hwnd, None)
                        user32.DestroyMenu(menu)
                    return 0
                if msg == self.WM_COMMAND:
                    cmd = wparam & 0xFFFF
                    if cmd == self.ID_OPEN:
                        open_app_window(self.url)
                    elif cmd == self.ID_QUIT:
                        user32.DestroyWindow(hwnd)
                        if self.on_quit:
                            self.on_quit()
                    return 0
                if msg == self.WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            wnd_proc_ref = WNDPROC(_wnd_proc)
            hinst = kernel32.GetModuleHandleW(None)
            class_name = "SSDMonitorTrayClass"

            wc = WNDCLASS()
            wc.lpfnWndProc = wnd_proc_ref
            wc.hInstance = hinst
            wc.lpszClassName = class_name
            user32.RegisterClassW(ctypes.byref(wc))

            hwnd = user32.CreateWindowExW(0, class_name, "SSD-Monitor Tray", 0, 0, 0, 0, 0, None, None, hinst, None)
            self._hwnd = hwnd
            if not hwnd:
                _logger.warning("CreateWindowExW returned null HWND for tray icon.")
                return

            hicon = user32.LoadIconW(None, 32516)  # IDI_INFORMATION
            nid = NOTIFYICONDATA()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATA)
            nid.hWnd = hwnd
            nid.uID = 1
            nid.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
            nid.uCallbackMessage = self.WM_TRAYICON
            nid.hIcon = hicon
            nid.szTip = "SSD-Monitor — Storage Health"
            shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid))

            msg = wintypes.MSG()
            while not self._stop_event.is_set() and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(nid))
        except Exception as exc:
            log_essential_error("Tray _run_loop failed: %s", exc, exc_info=True)
        finally:
            self._hwnd = None
