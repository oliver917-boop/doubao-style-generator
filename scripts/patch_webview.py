"""Adjust the installed pywebview so a packaged window can open on another PC.

PyInstaller collects this library from the virtual environment. The changes
stay out of requirements.txt. Running this again does nothing once applied.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _winforms_path() -> Path:
    return Path(sys.executable).resolve().parents[1] / "Lib" / "site-packages" / "webview" / "platforms" / "winforms.py"


def _patch(text: str) -> str:
    if "import traceback\n" not in text:
        needle = "import threading\nimport winreg\n"
        if needle not in text:
            raise SystemExit("没有找到 pywebview 的导入部分。")
        text = text.replace(needle, "import threading\nimport traceback\nimport winreg\n", 1)
    if "def _hwnd(handle):" not in text:
        needle = "logger = logging.getLogger('pywebview')\ncache_dir = None\n_sigint_received = False\n"
        insert = needle + """
_window_error: list[str] = []


def _hwnd(handle):
    \"\"\"USER handles are 32-bit. ToInt32 overflows when the high bit is set.\"\"\"
    try:
        return handle.ToInt32()
    except Exception:
        value = int(handle.ToInt64()) & 0xFFFFFFFF
        if value >= 0x80000000:
            value -= 0x100000000
        return value


"""
        if needle not in text:
            raise SystemExit("没有找到 pywebview 的窗口句柄位置。")
        text = text.replace(needle, insert, 1)
    text = text.replace("self.Handle.ToInt32()", "_hwnd(self.Handle)")
    old_net = """    try:
        net_key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\\v4\\Full'
        )"""
    new_net = """    net_key = None
    try:
        net_key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\\v4\\Full'
        )"""
    if old_net in text and "net_key = None\n    try:\n        net_key = winreg.OpenKey" not in text:
        text = text.replace(old_net, new_net, 1)
    text = text.replace(
        "    finally:\n        winreg.CloseKey(net_key)\n",
        "    finally:\n        if net_key is not None:\n            winreg.CloseKey(net_key)\n",
        1,
    )
    old_create = """def create_window(window):
    def create():
        browser = BrowserView.BrowserForm(window, cache_dir)
"""
    new_create = """def create_window(window):
    def create():
        try:
            _create_browser(window)
        except Exception:
            _window_error.append(traceback.format_exc())

    def _create_browser(window):
        browser = BrowserView.BrowserForm(window, cache_dir)
"""
    if old_create in text:
        text = text.replace(old_create, new_create, 1)
    old_signal = "        signal.signal(signal.SIGINT, _sigint_handler)\n"
    new_signal = """        try:
            signal.signal(signal.SIGINT, _sigint_handler)
        except ValueError:
            pass
"""
    if old_signal in text and "except ValueError:" not in text.split("signal.signal(signal.SIGINT", 1)[-1][:80]:
        text = text.replace(old_signal, new_signal, 1)
    old_join = """        while thread.IsAlive:
            thread.Join(500)

    else:
"""
    new_join = """        while thread.IsAlive:
            thread.Join(500)
        if _window_error:
            raise RuntimeError(_window_error[-1])

    else:
"""
    if old_join in text:
        text = text.replace(old_join, new_join, 1)
    return text


def main() -> None:
    path = _winforms_path()
    if not path.is_file():
        raise SystemExit(f"找不到 {path}")
    original = path.read_text(encoding="utf-8")
    updated = _patch(original)
    if updated != original:
        path.write_text(updated, encoding="utf-8", newline="\n")
        print("patched", path)
    else:
        print("webview patch already present")
    compile(updated, str(path), "exec")


if __name__ == "__main__":
    main()
