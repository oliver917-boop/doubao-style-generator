"""Desktop window for the doubao style generator.

The page still talks to the local service. The window is WebView2, not a browser tab.
"""

from __future__ import annotations

import os
import sys

# pythonw.exe has no console. Libraries that write to these streams crash if they stay None.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import threading
import time
import traceback
import urllib.request

import webview

from server import DEFAULT_HOST, DEFAULT_PORT, create_server
from webview_host import prepare_webview

WINDOW_TITLE = "豆包体生成器"
_MUTEX_NAME = "Local\\豆包体生成器"


def _message(text: str) -> None:
    import ctypes

    ctypes.windll.user32.MessageBoxW(0, text, WINDOW_TITLE, 0x10)


def _claim_single_instance() -> bool:
    """Return False when another copy is already open, and bring that window forward."""
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    # Kept for the process lifetime. Closing it would release the mutex.
    _claim_single_instance.handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)  # type: ignore[attr-defined]
    if ctypes.get_last_error() != 183:
        return True
    hwnd = _find_main_window(user32)
    if hwnd:
        user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)
    return False


def _find_main_window(user32) -> int:
    """Find the real app window. The shell also creates a tiny tab proxy with the same title."""
    import ctypes
    from ctypes import wintypes

    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):  # type: ignore[no-untyped-def]
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        if title.value != WINDOW_TITLE or not user32.IsWindowVisible(hwnd):
            return True
        class_name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, class_name, 256)
        if "TabProxy" in class_name.value:
            return True
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        if rect.right - rect.left < 400 or rect.bottom - rect.top < 300:
            return True
        found.append(int(hwnd))
        return True

    user32.EnumWindows(visit, 0)
    return found[0] if found else 0


def _wait_ready(url: str) -> None:
    health = url.rstrip("/") + "/api/health"
    deadline = time.time() + 5
    last_error = "本机服务没有起来。"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(health, timeout=0.5) as response:
                if response.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc) or last_error
            time.sleep(0.05)
    raise RuntimeError(last_error)


def main() -> None:
    if not _claim_single_instance():
        return
    prepare_webview()
    server = create_server(DEFAULT_HOST, DEFAULT_PORT)
    thread = threading.Thread(target=server.serve_forever, name="doubao-http", daemon=True)
    thread.start()
    url = f"http://{DEFAULT_HOST}:{DEFAULT_PORT}/"
    try:
        _wait_ready(url)
        webview.create_window(
            WINDOW_TITLE,
            url=url,
            width=920,
            height=780,
            min_size=(720, 640),
            text_select=True,
        )
        webview.start(gui="edgechromium")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        if exc.code not in (0, None):
            _message(str(exc) or "程序没有打开。")
    except Exception:
        trace = traceback.format_exc()
        _message("程序没有打开。\n\n" + trace[-1200:])
