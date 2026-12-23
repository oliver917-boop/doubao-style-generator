#!/usr/bin/env python3
"""豆包体生成器：本机界面 + 本机服务。页面不持有厂商密钥。"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
DATA_DIR = APP_DIR / "data"
SETTINGS_PATH = DATA_DIR / "settings.json"
PROMPT_PATH = APP_DIR / "prompts" / "system.txt"
ENV_PATH = APP_DIR / ".env"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
DEFAULT_MODEL = "qwen-plus"
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
CHAT_URL = QWEN_BASE_URL.rstrip("/") + "/chat/completions"
REQUEST_TIMEOUT_SEC = 90
MAX_INPUT_CHARS = 4000

_settings_lock = threading.Lock()


def load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def read_system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def _empty_settings() -> dict[str, str]:
    return {"apiKey": "", "model": ""}


def load_settings_file() -> dict[str, str]:
    if not SETTINGS_PATH.is_file():
        return _empty_settings()
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_settings()
    if not isinstance(data, dict):
        return _empty_settings()
    api_key = data.get("apiKey")
    model = data.get("model")
    return {
        "apiKey": api_key.strip() if isinstance(api_key, str) else "",
        "model": model.strip() if isinstance(model, str) else "",
    }


def save_settings_file(api_key: str, model: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"apiKey": api_key, "model": model}
    tmp = SETTINGS_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    tmp.replace(SETTINGS_PATH)
    os.chmod(SETTINGS_PATH, stat.S_IRUSR | stat.S_IWUSR)


def key_hint(api_key: str) -> str:
    if not api_key:
        return ""
    if len(api_key) <= 4:
        return "****"
    return "****" + api_key[-4:]


def resolve_config() -> dict[str, Any]:
    stored = load_settings_file()
    env_key = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
    env_model = (os.environ.get("QWEN_MODEL") or "").strip()

    if stored["apiKey"]:
        api_key = stored["apiKey"]
        key_source = "settings"
    elif env_key:
        api_key = env_key
        key_source = "env"
    else:
        api_key = ""
        key_source = None

    if stored["model"]:
        model = stored["model"]
        model_source = "settings"
    elif env_model:
        model = env_model
        model_source = "env"
    else:
        model = DEFAULT_MODEL
        model_source = "default"

    return {
        "apiKey": api_key,
        "model": model,
        "hasApiKey": bool(api_key),
        "keySource": key_source,
        "modelSource": model_source,
        "storedModel": stored["model"],
        "keyHint": key_hint(api_key) if api_key else "",
        "baseUrl": QWEN_BASE_URL,
        "provider": "qwen",
        "providerLabel": "通义千问",
    }


def public_status() -> dict[str, Any]:
    cfg = resolve_config()
    return {
        "ok": True,
        "hasApiKey": cfg["hasApiKey"],
        "keySource": cfg["keySource"],
        "keyHint": cfg["keyHint"],
        "model": cfg["model"],
        "modelSource": cfg["modelSource"],
        "storedModel": cfg["storedModel"],
        "defaultModel": DEFAULT_MODEL,
        "baseUrl": cfg["baseUrl"],
        "provider": cfg["provider"],
        "providerLabel": cfg["providerLabel"],
    }


def mock_rewrite(text: str) -> str:
    original = text.strip()
    return (
        "核心结论先放前面。我用最直白、最不绕弯子的话告诉你："
        + original
    )


def extract_message_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("模型没有返回 choices")
    first = choices[0]
    if not isinstance(first, dict):
        raise ValueError("模型返回格式异常")
    message = first.get("message") or {}
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        text = "".join(parts).strip()
        if text:
            return text
    raise ValueError("模型没有返回可用正文")


def call_qwen(text: str, api_key: str, model: str) -> str:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": read_system_prompt()},
            {
                "role": "user",
                "content": "请把下面这段话改写成豆包体。只输出改写后的正文，不要解释规则。\n\n原文：\n"
                + text,
            },
        ],
        "enable_thinking": False,
    }
    request = urllib.request.Request(
        CHAT_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SEC) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        message = _vendor_error_message(detail) or f"通义千问返回 HTTP {exc.code}"
        raise RuntimeError(message) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError("连不上通义千问接口，请检查网络。") from exc
    except TimeoutError as exc:
        raise RuntimeError("通义千问请求超时。这次可能已经计费，请不要连续点击。") from exc

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("通义千问返回了无法解析的内容。") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("通义千问返回格式异常。")
    if payload.get("error"):
        err = payload["error"]
        if isinstance(err, dict):
            raise RuntimeError(str(err.get("message") or err))
        raise RuntimeError(str(err))
    rewritten = extract_message_text(payload)
    if not rewritten:
        raise RuntimeError("通义千问返回了空结果。")
    return rewritten


def _vendor_error_message(detail: str) -> str:
    try:
        payload = json.loads(detail)
    except json.JSONDecodeError:
        text = detail.strip()
        return text[:300] if text else ""
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])
        if payload.get("message"):
            return str(payload["message"])
    return ""


class AppHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        if length > 1_000_000:
            raise ValueError("请求太大")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("请求必须是 JSON 对象")
        return data

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/health":
            self._send_json(200, public_status())
            return
        if path == "/api/settings":
            self._send_json(200, public_status())
            return
        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_PUT(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path != "/api/settings":
            self._send_json(404, {"ok": False, "error": "没有这个接口"})
            return
        try:
            data = self._read_json()
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"ok": False, "error": "设置内容不是有效 JSON"})
            return

        with _settings_lock:
            stored = load_settings_file()
            api_key = stored["apiKey"]
            model = stored["model"]

            if data.get("clearKey") is True:
                api_key = ""
            elif "apiKey" in data:
                incoming = data.get("apiKey")
                if incoming is None:
                    pass
                elif not isinstance(incoming, str):
                    self._send_json(400, {"ok": False, "error": "API Key 必须是字符串"})
                    return
                else:
                    incoming = incoming.strip()
                    if incoming:
                        api_key = incoming

            if "model" in data:
                incoming_model = data.get("model")
                if incoming_model is None:
                    pass
                elif not isinstance(incoming_model, str):
                    self._send_json(400, {"ok": False, "error": "模型名必须是字符串"})
                    return
                else:
                    model = incoming_model.strip()

            save_settings_file(api_key, model)

        self._send_json(200, public_status())

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/rewrite":
            self._handle_rewrite()
            return
        if path == "/api/settings/test":
            self._handle_test()
            return
        self._send_json(404, {"ok": False, "error": "没有这个接口"})

    def _handle_rewrite(self) -> None:
        try:
            data = self._read_json()
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"ok": False, "error": "请求不是有效 JSON"})
            return

        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            self._send_json(400, {"ok": False, "error": "请先输入一句中文。"})
            return
        text = text.strip()
        if len(text) > MAX_INPUT_CHARS:
            self._send_json(400, {"ok": False, "error": f"原文太长，请控制在 {MAX_INPUT_CHARS} 字以内。"})
            return

        want_mock = data.get("mock") is True
        cfg = resolve_config()

        if want_mock:
            self._send_json(
                200,
                {
                    "ok": True,
                    "mock": True,
                    "rewritten": mock_rewrite(text),
                    "original": text,
                    "provider": "mock",
                    "providerLabel": "模拟",
                    "model": None,
                    "notice": "这是模拟结果，没有调用通义千问。",
                },
            )
            return

        if not cfg["hasApiKey"]:
            self._send_json(
                409,
                {
                    "ok": False,
                    "code": "missing_key",
                    "error": "还没有配置通义千问 API Key。请到设置里填写，或设置环境变量 DASHSCOPE_API_KEY。当前不会调用真实模型。",
                    "hasApiKey": False,
                    "mock": False,
                },
            )
            return

        try:
            rewritten = call_qwen(text, cfg["apiKey"], cfg["model"])
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                502,
                {
                    "ok": False,
                    "error": str(exc) or "调用通义千问失败。",
                    "mock": False,
                    "provider": "qwen",
                    "model": cfg["model"],
                },
            )
            return

        self._send_json(
            200,
            {
                "ok": True,
                "mock": False,
                "rewritten": rewritten,
                "original": text,
                "provider": "qwen",
                "providerLabel": "通义千问",
                "model": cfg["model"],
                "notice": "",
            },
        )

    def _handle_test(self) -> None:
        cfg = resolve_config()
        if not cfg["hasApiKey"]:
            self._send_json(
                409,
                {
                    "ok": False,
                    "code": "missing_key",
                    "error": "还没有配置通义千问 API Key，无法测试连通。",
                },
            )
            return
        body = {
            "model": cfg["model"],
            "messages": [{"role": "user", "content": "只回复两个字：成功"}],
            "enable_thinking": False,
        }
        request = urllib.request.Request(
            CHAT_URL,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": "Bearer " + cfg["apiKey"],
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read().decode("utf-8")
            payload = json.loads(raw)
            reply = extract_message_text(payload)
        except Exception as exc:  # noqa: BLE001
            self._send_json(502, {"ok": False, "error": str(exc) or "连通测试失败。"})
            return
        self._send_json(
            200,
            {
                "ok": True,
                "reply": reply,
                "provider": "qwen",
                "model": cfg["model"],
            },
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="豆包体生成器本机服务")
    parser.add_argument("--host", default=os.environ.get("HOST", DEFAULT_HOST))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", DEFAULT_PORT)))
    parser.add_argument("--open", action="store_true", help="启动后打开浏览器")
    return parser.parse_args()


def main() -> None:
    load_dotenv(ENV_PATH)
    args = parse_args()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not STATIC_DIR.is_dir():
        raise SystemExit("找不到 static 目录")
    if not PROMPT_PATH.is_file():
        raise SystemExit("找不到改写提示词 prompts/system.txt")

    try:
        server = ThreadingHTTPServer((args.host, args.port), AppHandler)
    except OSError as exc:
        raise SystemExit(
            f"无法在 {args.host}:{args.port} 启动。端口可能已被占用。请先关闭已打开的豆包体生成器窗口，或换一个端口。"
        ) from exc
    url = f"http://{args.host}:{args.port}/"
    print(f"豆包体生成器已启动：{url}", flush=True)
    print("页面不会持有通义千问密钥。密钥只由本机服务读取。", flush=True)
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
