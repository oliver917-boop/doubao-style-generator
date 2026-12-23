"""Prefer Microsoft Edge WebView2, including PCs that only have Edge itself."""

from __future__ import annotations

import ctypes
import os
import sys
import winreg
from ctypes import wintypes
from pathlib import Path

_EVERGREEN = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
_EDGE = "{56EB18F8-B008-4CBD-B6D2-8C97FE7E9062}"

_EXE_CONFIG = """<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <runtime>
    <loadFromRemoteSources enabled="true"/>
  </runtime>
</configuration>
"""


def _registry_version(guid: str) -> str:
    keys = (
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
    )
    for root, path in keys:
        try:
            with winreg.OpenKey(root, path) as key:
                value, _kind = winreg.QueryValueEx(key, "pv")
        except OSError:
            continue
        text = str(value or "").strip()
        if text and text != "0.0.0.0":
            return text
    return ""


def _edge_webview_dir() -> Path | None:
    candidates: list[Path] = []
    for guid, bases in (
        (
            _EVERGREEN,
            (
                Path(r"C:\Program Files (x86)\Microsoft\EdgeWebView\Application"),
                Path(r"C:\Program Files\Microsoft\EdgeWebView\Application"),
            ),
        ),
        (
            _EDGE,
            (
                Path(r"C:\Program Files (x86)\Microsoft\Edge\Application"),
                Path(r"C:\Program Files\Microsoft\Edge\Application"),
            ),
        ),
    ):
        version = _registry_version(guid)
        for base in bases:
            if version:
                candidates.append(base / version)
            if base.is_dir():
                candidates.extend(path for path in base.iterdir() if path.is_dir())
    for root, sub in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"),
    ):
        try:
            with winreg.OpenKey(root, sub) as key:
                exe, _kind = winreg.QueryValueEx(key, "")
        except OSError:
            continue
        if exe:
            candidates.append(Path(str(exe)).parent)
    seen: set[Path] = set()
    for folder in candidates:
        if folder in seen:
            continue
        seen.add(folder)
        if (folder / "msedgewebview2.exe").is_file():
            return folder
    return None


def unblock_downloaded_files(root: Path) -> None:
    """Drop the mark Windows puts on files extracted from a downloaded zip."""
    if not getattr(sys, "frozen", False):
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.DeleteFileW.argtypes = [wintypes.LPCWSTR]
    kernel32.DeleteFileW.restype = wintypes.BOOL
    kernel32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetFileAttributesW.restype = wintypes.DWORD
    kernel32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.SetFileAttributesW.restype = wintypes.BOOL
    invalid = 0xFFFFFFFF
    readonly = 0x1
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            full = os.path.join(dirpath, name)
            attrs = kernel32.GetFileAttributesW(full)
            if attrs != invalid and attrs & readonly:
                kernel32.SetFileAttributesW(full, attrs & ~readonly)
            stream = "\\\\?\\" + os.path.abspath(full) + ":Zone.Identifier"
            kernel32.DeleteFileW(stream)


def write_exe_config(exe: Path) -> Path:
    """Allow .NET to load libraries that arrived through WeChat or a browser."""
    config = exe.parent / f"{exe.name}.config"
    current = config.read_text(encoding="utf-8") if config.is_file() else ""
    if "loadFromRemoteSources" not in current:
        config.write_text(_EXE_CONFIG, encoding="utf-8")
    return config


def prepare_webview() -> None:
    if sys.platform != "win32":
        return
    if getattr(sys, "frozen", False):
        install = Path(sys.executable).resolve().parent
        unblock_downloaded_files(install)
        write_exe_config(Path(sys.executable))
    import webview

    if _registry_version(_EVERGREEN):
        return
    folder = _edge_webview_dir()
    if folder is None:
        raise RuntimeError("这台电脑没有可用的 Microsoft Edge。请先安装 Edge，再打开本程序。")
    webview.settings["WEBVIEW2_RUNTIME_PATH"] = str(folder)
