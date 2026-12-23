$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$venvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "找不到 .venv。请先在这台电脑上双击启动.bat，准备好环境后再打包。"
}

$release = Join-Path $Root "release"
$dist = Join-Path $release "pyi-dist"
$work = Join-Path $release "pyi-work"
$spec = Join-Path $Root "doubao_style.spec"
$folderName = "豆包体生成器"
$zipName = "豆包体生成器-win.zip"
$builtDir = Join-Path $dist $folderName
$builtExe = Join-Path $builtDir "$folderName.exe"

function Test-BundleStale {
    if (-not (Test-Path $builtExe)) { return $true }
    $exeTime = (Get-Item $builtExe).LastWriteTimeUtc
    $watch = @(
        (Join-Path $Root "app.py"),
        (Join-Path $Root "server.py"),
        (Join-Path $Root "webview_host.py"),
        (Join-Path $Root "static"),
        (Join-Path $Root "prompts"),
        (Join-Path $Root "requirements.txt"),
        (Join-Path $Root "scripts\patch_webview.py"),
        $spec
    )
    foreach ($p in $watch) {
        if (-not (Test-Path $p)) { continue }
        $files = @()
        if ((Get-Item $p).PSIsContainer) {
            $files = Get-ChildItem $p -Recurse -File -ErrorAction SilentlyContinue |
                Where-Object { $_.FullName -notmatch '\\__pycache__\\' -and $_.Extension -ne ".pyc" }
        } else {
            $files = @(Get-Item $p)
        }
        foreach ($f in $files) {
            if ($f.LastWriteTimeUtc -gt $exeTime) { return $true }
        }
    }
    return $false
}

function Copy-Tree([string]$From, [string]$To) {
    New-Item -ItemType Directory -Force -Path $To | Out-Null
    & robocopy $From $To /E /NFL /NDL /NJH /NJS /NC /NS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "复制失败 ($LASTEXITCODE): $From -> $To" }
    $global:LASTEXITCODE = 0
}

function Find-Bundled([string]$RelativePath) {
    $candidates = @(
        (Join-Path $builtDir "_internal\$RelativePath"),
        (Join-Path $builtDir $RelativePath)
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

if (Test-BundleStale) {
    Write-Host "==> 安装 PyInstaller"
    & $venvPython -m pip install --disable-pip-version-check pyinstaller
    if ($LASTEXITCODE -ne 0) {
        & $venvPython -m pip install --disable-pip-version-check -i https://pypi.tuna.tsinghua.edu.cn/simple pyinstaller
        if ($LASTEXITCODE -ne 0) { throw "PyInstaller 没有安装成功。" }
    }
    Write-Host "==> 正在打包，第一次大约需要几分钟"
    New-Item -ItemType Directory -Force -Path $release | Out-Null
    & $venvPython (Join-Path $Root "scripts\patch_webview.py")
    if ($LASTEXITCODE -ne 0) { throw "界面组件补丁没有加上。" }
    & $venvPython -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work $spec
    if ($LASTEXITCODE -ne 0) { throw "打包失败。" }
} else {
    Write-Host "==> 程序没有新改动，沿用上次的打包结果"
}

if (-not (Test-Path $builtExe)) {
    throw "没有生成 $folderName.exe。"
}

if (-not (Find-Bundled "static\index.html")) { throw "打包结果里没有界面。" }
if (-not (Find-Bundled "static\app.js")) { throw "打包结果里没有页面脚本。" }
if (-not (Find-Bundled "prompts\system.txt")) { throw "打包结果里没有改写提示词。" }
if (-not (Find-Bundled "prompts\reply.txt")) { throw "打包结果里没有回复提示词。" }
foreach ($needed in @("WebView2Loader.dll", "Microsoft.Web.WebView2.Core.dll", "Python.Runtime.dll")) {
    $hit = Get-ChildItem $builtDir -Recurse -Filter $needed -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $hit) { throw "打包结果里没有 $needed。" }
}

$unpacked = Join-Path $release $folderName
if (Test-Path $unpacked) {
    Remove-Item $unpacked -Recurse -Force
}
Write-Host "==> 整理发布文件夹"
Copy-Tree $builtDir $unpacked
& $venvPython -c "import sys; from pathlib import Path; from webview_host import write_exe_config; write_exe_config(Path(sys.argv[1]))" (Join-Path $unpacked "$folderName.exe")
if ($LASTEXITCODE -ne 0) { throw "没有写上 .NET 配置。" }

$readmeSrc = Join-Path $Root "scripts\pack-readme.txt"
if (-not (Test-Path $readmeSrc)) { throw "缺少 scripts\pack-readme.txt。" }
$readmeText = [System.IO.File]::ReadAllText($readmeSrc, [System.Text.UTF8Encoding]::new($false))
[System.IO.File]::WriteAllText(
    (Join-Path $unpacked "使用说明.txt"),
    $readmeText,
    [System.Text.UTF8Encoding]::new($true)
)

$zip = Join-Path $release $zipName
if (Test-Path $zip) { Remove-Item $zip -Force }
Write-Host "==> 正在压缩"
& $venvPython (Join-Path $Root "scripts\make_zip.py") $unpacked $zip
if ($LASTEXITCODE -ne 0) { throw "压缩失败。" }

& $venvPython (Join-Path $Root "scripts\check_zip.py") $zip
if ($LASTEXITCODE -ne 0) { throw "压缩包内容不对。" }

Write-Host "完成。"
Write-Host "文件夹: $unpacked"
Write-Host "压缩包: $zip"
Write-Host "把压缩包发给对方。对方解压整个文件夹后，双击 $folderName.exe。"

try {
    Start-Process explorer.exe -ArgumentList "/select,`"$zip`""
} catch {
}
