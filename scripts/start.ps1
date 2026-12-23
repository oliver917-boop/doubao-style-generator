$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Fail([string]$Message) {
    Write-Host ""
    Write-Host $Message
    Write-Host ""
    exit 1
}

$Root = Split-Path -Parent $PSScriptRoot
if (-not $Root) {
    Fail "启动失败：找不到程序目录。请双击文件夹里的 启动.bat。"
}
Set-Location $Root

$required = @(
    "app.py",
    "server.py",
    "requirements.txt",
    "static\index.html",
    "prompts\system.txt",
    "prompts\reply.txt"
)
$missing = @()
foreach ($rel in $required) {
    if (-not (Test-Path (Join-Path $Root $rel))) {
        $missing += $rel
    }
}
if ($missing.Count -gt 0) {
    Fail ("启动失败：当前文件夹不完整，缺少：" + ($missing -join "、") + "。请先解压整个文件夹，再双击其中的 启动.bat。")
}

$pythonw = Join-Path $Root ".venv\Scripts\pythonw.exe"
$python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonw)) {
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
        Fail "启动失败：找不到 Python。请先安装 Python 3.10 或更新版本，并勾选 Add python.exe to PATH。"
    }
    & py -3 -m venv (Join-Path $Root ".venv")
    if ($LASTEXITCODE -ne 0) {
        Fail "启动失败：没能创建运行环境。"
    }
    & $python -m pip install -r (Join-Path $Root "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        Fail "启动失败：没能安装桌面窗口组件。"
    }
}

Start-Process -FilePath $pythonw -ArgumentList "`"$Root\app.py`"" -WorkingDirectory $Root
exit 0
