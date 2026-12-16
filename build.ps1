#Requires -Version 5.1
<#
.SYNOPSIS
    预处帮 · 一键打包脚本
.DESCRIPTION
    用 PyInstaller 把 src\app.py 打成单文件 exe（无控制台窗口），
    自动读取 src\app.py 里的 VERSION 作为版本号输出到控制台。
.PARAMETER Python
    Python 解释器路径。默认自动探测，也可手工指定。
.EXAMPLE
    .\build.ps1
.EXAMPLE
    .\build.ps1 -Python "C:\Python312\python.exe"
#>
param(
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$src  = Join-Path $root "src"

if (-not $Python) {
    $cand = @(
        "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python312\python.exe",
        "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python311\python.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $cand) {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if ($cmd) { $cand = $cmd.Source }
    }
    if (-not $cand) { throw "没找到 Python，请用 -Python 参数指定解释器路径。" }
    $Python = $cand
}

Write-Host "解释器: $Python"
& $Python -c "import PyInstaller, tkinter" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "缺少依赖。请先执行：& '$Python' -m pip install -r requirements-build.txt"
}

$ver = (Select-String -Path (Join-Path $src "app.py") -Pattern '^VERSION\s*=\s*"(.+)"' |
        Select-Object -First 1).Matches.Groups[1].Value
Write-Host "版本号: $ver"

$work = Join-Path $env:TEMP "yuchubang_build"
& $Python -m PyInstaller --noconfirm --onefile --windowed `
    --name 预处帮 `
    --icon "$src\icon.ico" `
    --add-data "$src\icon.ico;." `
    --paths $src `
    --distpath $root `
    --workpath (Join-Path $work "build") `
    --specpath $work `
    (Join-Path $src "app.py")

if ($LASTEXITCODE -ne 0) { throw "打包失败。" }

$exe = Join-Path $root "预处帮.exe"
$size = [math]::Round((Get-Item $exe).Length / 1MB, 2)
Write-Host "完成: $exe ($size MB)  版本 $ver"
