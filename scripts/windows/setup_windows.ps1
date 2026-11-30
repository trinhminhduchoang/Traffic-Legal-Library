$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $projectRoot

Write-Host '=== Cai dat TrafficLaw Library v1.1 ===' -ForegroundColor Cyan

$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$pythonVersionCheck = 'import sys; print(sys.version_info[:3]); raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'

function Test-PythonExecutable {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [string[]]$PrefixArguments = @()
    )

    try {
        $testArguments = @()
        if ($PrefixArguments.Count -gt 0) {
            $testArguments += $PrefixArguments
        }
        $testArguments += @('-c', $script:pythonVersionCheck)
        $null = & $Executable @testArguments 2>$null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        # A command may be discoverable but its executable can still be missing or unusable.
        return $false
    }
}

function Invoke-PythonChecked {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [string[]]$Arguments = @(),
        [Parameter(Mandatory = $true)][string]$FailureMessage
    )

    try {
        & $Executable @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw $FailureMessage
        }
    }
    catch {
        throw ($FailureMessage + ' Chi tiet: ' + $_.Exception.Message)
    }
}

# Reuse a valid project environment before looking for a global Python launcher.
if (Test-Path -LiteralPath $venvPython) {
    if (-not (Test-PythonExecutable -Executable $venvPython)) {
        throw 'Da co .venv nhung Python trong moi truong nay khong chay duoc hoac thap hon 3.10. Hay doi ten/xoa rieng thu muc .venv roi chay lai scripts\windows\setup_windows.ps1.'
    }
    Write-Host 'Su dung moi truong Python .venv hien co.' -ForegroundColor DarkCyan
}
else {
    $candidates = @()

    # The Windows Python Launcher can be present as a broken App Execution Alias.
    # Probe it before selecting it; never assume Get-Command means it is runnable.
    $pyCommands = @(Get-Command -Name 'py' -CommandType Application -ErrorAction SilentlyContinue)
    foreach ($pyCommand in $pyCommands) {
        $candidates += [pscustomobject]@{
            Executable = $pyCommand.Source
            PrefixArguments = @('-3')
            Name = 'py -3'
        }
    }

    $pythonCommands = @(Get-Command -Name 'python' -CommandType Application -ErrorAction SilentlyContinue)
    foreach ($pythonCommand in $pythonCommands) {
        $candidates += [pscustomobject]@{
            Executable = $pythonCommand.Source
            PrefixArguments = @()
            Name = 'python'
        }
    }

    $python3Commands = @(Get-Command -Name 'python3' -CommandType Application -ErrorAction SilentlyContinue)
    foreach ($python3Command in $python3Commands) {
        $candidates += [pscustomobject]@{
            Executable = $python3Command.Source
            PrefixArguments = @()
            Name = 'python3'
        }
    }

    $selectedPython = $null
    foreach ($candidate in $candidates) {
        if (Test-PythonExecutable -Executable $candidate.Executable -PrefixArguments $candidate.PrefixArguments) {
            $selectedPython = $candidate
            break
        }
    }

    if (-not $selectedPython) {
        throw 'Khong tim thay Python 3.10 tro len co the chay. May cua ban co the co alias py.exe bi loi. Hay cai Python tu python.org, chon Add Python to PATH, sau do mo PowerShell moi va chay lai.'
    }

    Write-Host ('Da tim thay ' + $selectedPython.Name + '. Dang tao moi truong .venv...') -ForegroundColor DarkCyan
    $createArguments = @()
    if ($selectedPython.PrefixArguments.Count -gt 0) {
        $createArguments += $selectedPython.PrefixArguments
    }
    $createArguments += @('-m', 'venv', '.venv')
    Invoke-PythonChecked -Executable $selectedPython.Executable -Arguments $createArguments -FailureMessage 'Khong tao duoc moi truong .venv.'
}

if (-not (Test-Path -LiteralPath $venvPython)) {
    throw 'Khong tim thay .venv\Scripts\python.exe sau khi tao moi truong.'
}

Write-Host 'Dang cai dat cac thu vien...' -ForegroundColor Cyan
Invoke-PythonChecked -Executable $venvPython -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip') -FailureMessage 'Khong the cap nhat pip. Kiem tra ket noi mang.'

Invoke-PythonChecked -Executable $venvPython -Arguments @('-m', 'pip', 'install', '-r', 'requirements.txt') -FailureMessage 'Cai dat thu vien that bai.'
Invoke-PythonChecked -Executable $venvPython -Arguments @('-c', 'import pymupdf; from PIL import Image, ImageTk; import tkinter; assert pymupdf.open') -FailureMessage 'Khong import duoc PyMuPDF/Pillow/Tkinter.'

Write-Host 'Cai dat hoan tat. Chay .\scripts\windows\run_windows.ps1 de mo ung dung.' -ForegroundColor Green
