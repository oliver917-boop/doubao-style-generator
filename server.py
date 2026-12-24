#!/usr/bin/env python3
"""豆包体生成器：本机界面 + 本机服务。页面不持有厂商密钥。"""

from __future__ import annotations

import argparse
import json
import os
import random
import stat
import sys
import threading
import uuid
from datetime import datetime
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def bundle_dir() -> Path:
    """Folder that holds the page and the prompts."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent


def install_dir() -> Path:
    """Folder the user launched. Settings and history are written here."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


_BUNDLE = bundle_dir()
_INSTALL = install_dir()
STATIC_DIR = _BUNDLE / "static"
DATA_DIR = _INSTALL / "data"
SETTINGS_PATH = DATA_DIR / "settings.json"
HISTORY_PATH = DATA_DIR / "history.json"
MAX_HISTORY = 200
PROMPT_PATHS = {
    "rewrite": _BUNDLE / "prompts" / "system.txt",
    "reply": _BUNDLE / "prompts" / "reply.txt",
}
ENV_PATH = _INSTALL / ".env"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
DEFAULT_MODEL = "qwen-plus"
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
CHAT_URL = QWEN_BASE_URL.rstrip("/") + "/chat/completions"
REQUEST_TIMEOUT_SEC = 90
MAX_INPUT_CHARS = 4000

_settings_lock = threading.Lock()
_history_lock = threading.Lock()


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


def normalize_mode(value: Any) -> str:
    return "reply" if value == "reply" else "rewrite"


def read_system_prompt(mode: str) -> str:
    return PROMPT_PATHS[mode].read_text(encoding="utf-8").strip()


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


def load_history() -> list[dict[str, str]]:
    if not HISTORY_PATH.is_file():
        return []
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    items: list[dict[str, str]] = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        item_id = raw.get("id")
        created_at = raw.get("createdAt")
        mode = raw.get("mode")
        source = raw.get("input")
        output = raw.get("output")
        model = raw.get("model")
        if not all(isinstance(value, str) for value in (item_id, created_at, source, output, model)):
            continue
        if mode not in ("rewrite", "reply"):
            continue
        items.append(
            {
                "id": item_id,
                "createdAt": created_at,
                "mode": mode,
                "input": source,
                "output": output,
                "model": model,
            }
        )
    return items


def save_history(items: list[dict[str, str]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = HISTORY_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    tmp.replace(HISTORY_PATH)
    os.chmod(HISTORY_PATH, stat.S_IRUSR | stat.S_IWUSR)


def append_history(mode: str, source: str, output: str, model: str) -> dict[str, str]:
    record = {
        "id": uuid.uuid4().hex,
        "createdAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": mode,
        "input": source,
        "output": output,
        "model": model,
    }
    with _history_lock:
        items = load_history()
        items.insert(0, record)
        save_history(items[:MAX_HISTORY])
    return record


def delete_history(item_id: str) -> bool:
    with _history_lock:
        items = load_history()
        kept = [item for item in items if item["id"] != item_id]
        if len(kept) == len(items):
            return False
        save_history(kept)
    return True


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


# 每次改写指定一种开头和一种编号，避免总是同一句套话。
_REWRITE_OPENINGS: tuple[tuple[str, str, str], ...] = (
    (
        "平实入口",
        "用口语把话先放平，例如「先把这句话说清楚。」不要出现「核心结论」，也不要堆「最」。",
        "先把这句话说清楚。",
    ),
    (
        "换个讲法",
        "用「我想换个讲法」或「这话可以换个角度说」起头。不要用「核心结论先放前面」。",
        "我想换个讲法。",
    ),
    (
        "轻轻设问",
        "用一句设问把观点引出来，马上自己接上，不要真的向用户提问。例如「这话难在哪？其实就一句。」",
        "这话难在哪？其实就一句。",
    ),
    (
        "先交给听众",
        "用「你听完只要记住」或「咱们先把结论搁这儿」起头。",
        "你听完只要记住这一句。",
    ),
    (
        "直白宣布",
        "可以连用三个到五个「最」，但不要照抄「我用最直白、最不绕弯子的话讲给你听」。第一句不要用「核心结论先放前面」。",
        "我用最明白、最不兜圈子的话说一遍。",
    ),
    (
        "结论换词",
        "把结论放在第一句，用「说到底就这句」或「重点只有一个」。不要写「核心结论先放前面」。",
        "说到底就这句。",
    ),
)
_REWRITE_LISTS: tuple[tuple[str, str], ...] = (
    ("数字", "分点用「1.」「2.」「3.」这种阿拉伯数字。有几层就编到几层，不要停在 3。"),
    ("第一", "分点用「第一」「第二」「第三」往下说。有几层就说到第几，不要停在第三。"),
    ("一是", "分点用「一是」「二是」「三是」往下说。有几层就说到几是，不要停在三是。"),
)


def pick_rewrite_shape() -> tuple[str, str, str, str, str]:
    """Return opening name, instruction, sample line, list name, list instruction."""
    name, instruction, sample = random.choice(_REWRITE_OPENINGS)
    list_name, list_instruction = random.choice(_REWRITE_LISTS)
    return name, instruction, sample, list_name, list_instruction


def output_token_budget(text: str) -> int:
    """Leave enough room for a reply about as long as the source."""
    chars = len(text.strip())
    return max(1024, min(16384, chars * 2 + 800))


def request_timeout_sec(text: str) -> int:
    chars = len(text.strip())
    return min(180, REQUEST_TIMEOUT_SEC + chars // 25)


def _length_clause(text: str, mode: str) -> str:
    n = len(text.strip())
    low = max(int(n * 0.8), 1)
    high = max(int(n * 1.2), low)
    if mode == "reply":
        if n < 80:
            return (
                f"这条提问约 {n} 个字，属于短问题。短答，两点左右即可，不要写成文章。"
                "不知道的数字、价格、法条、人名、日期不要编。"
            )
        return (
            f"这条提问约 {n} 个字。提问有几层就答几层。"
            f"去掉开头宣布和最后那句服务问话之后，正文写到大约 {low} 到 {high} 个字，跟提问一样长。"
            "不要压成固定的三点短回复，也不要明显写超。"
            "不知道的数字、价格、法条、人名、日期不要编。"
        )
    if n < 80:
        return (
            f"原文约 {n} 个字，很短。保留本次开头、少量分点和最后的「一句话总结」，"
            "把这一句摊开即可，不要再往下垫成长文，也不要加进原文没有的事实。"
        )
    return (
        f"原文约 {n} 个字。改写要覆盖每一层。"
        f"去掉第一句开头和最后的「一句话总结」之后，正文写到大约 {low} 到 {high} 个字，跟原文一样长。"
        "不要压成固定的三四点，也不要加进原文没有的事实。"
    )


def mock_rewrite(text: str) -> str:
    original = text.strip()
    _name, _instruction, sample, _list_name, _list_instruction = pick_rewrite_shape()
    return (
        f"{sample}\n\n"
        f"先说结论：{original}\n\n"
        f"{original}\n\n"
        f"一句话总结：{original}\n\n"
        "这是模拟改写，没有调用通义千问。正式改写会按原文的篇幅换说法，不另加事实。"
    )


def mock_reply(text: str) -> str:
    question = text.strip()
    n = len(question)
    return (
        "我用最明白、最不兜圈子的话先说结论：这是一条模拟回复，没有调用通义千问，所以我不把这个问题答完。\n\n"
        f"你这条提问大约 {n} 字。正式回复会按这个篇幅来答，有几问就答几问，不会压成固定的三点。\n\n"
        "一句话总结：要看豆包体怎么答，请配置密钥后点「生成豆包体回复」。需要我展开细说吗？"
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


def call_qwen(text: str, api_key: str, model: str, mode: str) -> str:
    temperature = None
    if mode == "reply":
        user_content = (
            "请用豆包体直接回答下面这个问题。只输出回复正文，不要解释规则。\n"
            + _length_clause(text, "reply")
            + "\n\n提问：\n"
            + text
        )
    else:
        name, instruction, _sample, _list_name, list_instruction = pick_rewrite_shape()
        temperature = 0.9
        user_content = (
            "请把下面这段话改写成豆包体。只输出改写后的正文，不要解释规则。\n\n"
            f"这一次的开头类型是「{name}」。{instruction}\n"
            f"{list_instruction}不要换成别的开头类型，也不要换成别的编号。\n"
            + _length_clause(text, "rewrite")
            + "\n\n原文：\n"
            + text
        )
    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": read_system_prompt(mode)},
            {"role": "user", "content": user_content},
        ],
        "enable_thinking": False,
        "max_tokens": output_token_budget(text),
    }
    if temperature is not None:
        body["temperature"] = temperature
    timeout = request_timeout_sec(text)
    try:
        payload = _post_qwen(body, api_key, timeout)
    except RuntimeError as exc:
        if "max_tokens" not in str(exc).lower():
            raise
        body.pop("max_tokens", None)
        payload = _post_qwen(body, api_key, timeout)
    rewritten = extract_message_text(payload)
    if not rewritten:
        raise RuntimeError("通义千问返回了空结果。")
    choices = payload.get("choices")
    finish = ""
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        finish = str(choices[0].get("finish_reason") or "")
    if finish == "length":
        raise RuntimeError("结果被模型的长度上限截断了。可以把原文分成两段再试。")
    return rewritten


def _post_qwen(body: dict[str, Any], api_key: str, timeout: int) -> dict[str, Any]:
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
        with urllib.request.urlopen(request, timeout=timeout) as response:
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
    return payload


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
        if path == "/api/history":
            self._send_json(200, {"ok": True, "items": load_history()})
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

    def do_DELETE(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        prefix = "/api/history/"
        if not path.startswith(prefix) or "/" in path[len(prefix) :]:
            self._send_json(404, {"ok": False, "error": "没有这个接口"})
            return
        item_id = path[len(prefix) :]
        if not item_id:
            self._send_json(404, {"ok": False, "error": "没有这条记录"})
            return
        if not delete_history(item_id):
            self._send_json(404, {"ok": False, "error": "没有这条记录"})
            return
        self._send_json(200, {"ok": True})

    def _handle_rewrite(self) -> None:
        try:
            data = self._read_json()
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"ok": False, "error": "请求不是有效 JSON"})
            return

        text = data.get("text")
        mode = normalize_mode(data.get("mode"))
        empty_error = "请先输入对方的提问。" if mode == "reply" else "请先输入一句中文。"
        if not isinstance(text, str) or not text.strip():
            self._send_json(400, {"ok": False, "error": empty_error})
            return
        text = text.strip()
        if len(text) > MAX_INPUT_CHARS:
            self._send_json(400, {"ok": False, "error": f"原文太长，请控制在 {MAX_INPUT_CHARS} 字以内。"})
            return

        want_mock = data.get("mock") is True
        cfg = resolve_config()
        produced = mock_reply(text) if mode == "reply" else mock_rewrite(text)

        if want_mock:
            self._send_json(
                200,
                {
                    "ok": True,
                    "mock": True,
                    "mode": mode,
                    "rewritten": produced,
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
                    "mode": mode,
                    "error": "还没有配置通义千问 API Key。请到设置里填写，或设置环境变量 DASHSCOPE_API_KEY。当前不会调用真实模型。",
                    "hasApiKey": False,
                    "mock": False,
                },
            )
            return

        try:
            rewritten = call_qwen(text, cfg["apiKey"], cfg["model"], mode)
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

        history_id = ""
        try:
            history_id = append_history(mode, text, rewritten, cfg["model"])["id"]
        except OSError:
            history_id = ""

        self._send_json(
            200,
            {
                "ok": True,
                "mock": False,
                "mode": mode,
                "rewritten": rewritten,
                "original": text,
                "provider": "qwen",
                "providerLabel": "通义千问",
                "model": cfg["model"],
                "notice": "",
                "historyId": history_id,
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


def create_server(host: str, port: int) -> ThreadingHTTPServer:
    load_dotenv(ENV_PATH)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not STATIC_DIR.is_dir():
        raise SystemExit("找不到 static 目录")
    missing_prompts = [path.name for path in PROMPT_PATHS.values() if not path.is_file()]
    if missing_prompts:
        raise SystemExit("找不到提示词：" + "、".join(missing_prompts))
    try:
        return ThreadingHTTPServer((host, port), AppHandler)
    except OSError as exc:
        raise SystemExit(
            f"无法在 {host}:{port} 启动。端口可能已被占用。请先关闭已打开的豆包体生成器窗口，或换一个端口。"
        ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="豆包体生成器本机服务")
    parser.add_argument("--host", default=os.environ.get("HOST", DEFAULT_HOST))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", DEFAULT_PORT)))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    server = create_server(args.host, args.port)
    url = f"http://{args.host}:{args.port}/"
    print(f"豆包体生成器服务已启动：{url}", flush=True)
    print("桌面窗口请运行 app.py，或双击 启动.bat。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
