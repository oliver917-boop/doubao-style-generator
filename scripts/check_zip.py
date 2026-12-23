"""Confirm the release zip has the program and none of this computer's secrets."""

from __future__ import annotations

import sys
import zipfile


def main() -> None:
    archive = zipfile.ZipFile(sys.argv[1])
    names = [item.replace("\\", "/") for item in archive.namelist()]
    bad = [
        item
        for item in names
        if item.endswith("settings.json") or item.endswith("history.json") or item.endswith(".env")
    ]
    if bad:
        raise SystemExit("压缩包里不该有密钥或历史：" + ", ".join(bad))
    for part in (
        "豆包体生成器.exe",
        "豆包体生成器.exe.config",
        "使用说明.txt",
        "static/index.html",
        "static/app.js",
        "prompts/system.txt",
        "prompts/reply.txt",
        "WebView2Loader.dll",
        "Python.Runtime.dll",
    ):
        if not any(part in item for item in names):
            raise SystemExit("压缩包里没有 " + part)
    print("压缩包检查通过", len(names), "个文件")


if __name__ == "__main__":
    main()
