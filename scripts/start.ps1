$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Fail([string]$Message) {
    Write-Host ""
    Write-Host $Message
    Write-Host ""
    exit 1
}

try {
    $Root = Split-Path -Parent $PSScriptRoot
    if (-not $Root) {
        Fail "启动失败：找不到程序目录。请先解压整个文件夹，再双击其中的 启动.bat。不要单独打开这一个文件。"
    }
    Set-Location $Root

    $required = @(
        "server.py",
        "scripts\start.ps1",
        "static\index.html",
        "prompts\system.txt",
        "README.md"
    )
    $missing = @()
    foreach ($rel in $required) {
        if (-not (Test-Path (Join-Path $Root $rel))) {
            $missing += $rel
        }
    }
    if ($missing.Count -gt 0) {
        Fail ("启动失败：当前文件夹不完整，缺少：" + ($missing -join "、") + "。请先解压整个文件夹，再双击其中的 启动.bat。不要单独打开这一个 bat。当前目录：" + $Root)
    }

    function Find-Python {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            return @{ Exe = "py"; Prefix = @("-3") }
        }
        if (Get-Command python -ErrorAction SilentlyContinue) {
            return @{ Exe = "python"; Prefix = @() }
        }
        if (Get-Command python3 -ErrorAction SilentlyContinue) {
            return @{ Exe = "python3"; Prefix = @() }
        }
        return $null
    }

    $python = Find-Python
    if (-not $python) {
        Fail "启动失败：找不到 Python。请先安装 Python 3.10 或更新版本，安装时勾选 Add python.exe to PATH，然后重新双击 启动.bat。"
    }

    $Url = "http://127.0.0.1:8766/"
    $Health = "http://127.0.0.1:8766/api/health"

    $alreadyRunning = $false
    try {
        $resp = Invoke-WebRequest -Uri $Health -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) {
            $alreadyRunning = $true
        }
    } catch {
        $alreadyRunning = $false
    }

    if ($alreadyRunning) {
        Write-Host "豆包体生成器已在运行，正在打开页面：$Url"
        Start-Process $Url
        Write-Host "本窗口可以关闭。原先那个启动窗口需要保持打开，服务才不会停。"
        exit 0
    }

    $portBusy = $false
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 8766)
        $listener.Start()
        $listener.Stop()
    } catch {
        $portBusy = $true
    }
    if ($portBusy) {
        Fail "启动失败：端口 8766 已被占用，而且不是正在运行的豆包体生成器。请先关闭占用该端口的程序，再重新双击 启动.bat。"
    }

    Write-Host "正在启动豆包体生成器：$Url"
    Write-Host "请保持本窗口打开。关闭本窗口即停止服务。"
    $argList = @()
    $argList += $python.Prefix
    $argList += @("server.py", "--open", "--host", "127.0.0.1", "--port", "8766")
    & $python.Exe @argList
    $code = $LASTEXITCODE
    if ($null -eq $code) { $code = 0 }
    if ($code -ne 0) {
        Fail "启动失败：本地服务没有成功运行。若提示端口被占用，请先关闭已打开的豆包体生成器窗口。若提示找不到文件，请确认已解压整个文件夹。"
    }
    exit 0
} catch {
    $detail = $_.Exception.Message
    if (-not $detail) { $detail = "未知错误" }
    Fail ("启动失败：" + $detail)
}
