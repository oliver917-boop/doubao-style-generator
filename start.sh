#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

URL="http://127.0.0.1:8766/"
HEALTH="http://127.0.0.1:8766/api/health"

if python3 - "$HEALTH" <<'PY'
import sys, urllib.request
try:
    with urllib.request.urlopen(sys.argv[1], timeout=2) as resp:
        raise SystemExit(0 if resp.status == 200 else 1)
except Exception:
    raise SystemExit(1)
PY
then
  echo "豆包体生成器已在运行，正在打开页面：$URL"
  python3 - "$URL" <<'PY'
import sys, webbrowser
webbrowser.open(sys.argv[1])
PY
  exit 0
fi

echo "正在启动豆包体生成器：$URL"
exec python3 server.py --open --host 127.0.0.1 --port 8766
