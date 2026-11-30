$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $projectRoot

$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    throw 'Chua co .venv. Hay chay scripts\windows\setup_windows.ps1 truoc.'
}

$pythonVersionCheck = 'import sys; print(sys.version_info[:3]); raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'
try {
    $null = & $venvPython -c $pythonVersionCheck 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw 'Moi truong .venv can Python 3.10 tro len.'
    }
} catch {
    throw ('Khong the chay Python trong .venv. Hay chay lai scripts\windows\setup_windows.ps1. Chi tiet: ' + $_.Exception.Message)
}

try {
    $null = & $venvPython -c 'import pymupdf; from PIL import Image, ImageTk; import tkinter; assert pymupdf.open' 2>&1
    if ($LASTEXITCODE -ne 0) { throw 'Dependencies are incomplete.' }
} catch {
    Write-Host 'Thu vien chua san sang. Dang cai dat lai...' -ForegroundColor Yellow
    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Khong the cai dat thu vien. Kiem tra ket noi mang.' }
    & $venvPython -c 'import pymupdf; from PIL import Image, ImageTk; import tkinter; assert pymupdf.open'
    if ($LASTEXITCODE -ne 0) { throw 'Thu vien van chua san sang sau khi cai dat.' }
}

& $venvPython main.py
if ($LASTEXITCODE -ne 0) { throw 'Ung dung ket thuc do co loi. Kiem tra logs\trafficlaw.log.' }
