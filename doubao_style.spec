# -*- mode: python ; coding: utf-8 -*-
import os

from PyInstaller.utils.hooks import collect_all

spec_dir = os.path.dirname(os.path.abspath(SPEC))

datas = [
    (os.path.join(spec_dir, "static"), "static"),
    (os.path.join(spec_dir, "prompts"), "prompts"),
]
binaries = []
hiddenimports = [
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "bottle",
    "clr",
    "pythonnet",
    "clr_loader",
    "proxy_tools",
    "typing_extensions",
]

for pkg in ("webview", "pythonnet", "clr_loader"):
    collected_datas, collected_binaries, collected_hidden = collect_all(pkg)
    datas += collected_datas
    binaries += collected_binaries
    hiddenimports += collected_hidden

# Other desktop backends are not used. Leaving them in makes the build look for Qt.
_unused = (
    "webview.platforms.qt",
    "webview.platforms.cef",
    "webview.platforms.gtk",
    "webview.platforms.cocoa",
    "webview.platforms.android",
)
hiddenimports = [name for name in hiddenimports if not name.startswith(_unused)]

a = Analysis(
    [os.path.join(spec_dir, "app.py")],
    pathex=[spec_dir],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest", "IPython", "qtpy", "cefpython3"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="豆包体生成器",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="豆包体生成器",
)
