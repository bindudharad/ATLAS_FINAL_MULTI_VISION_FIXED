<#
.SYNOPSIS
    One-command reproducible Windows environment setup for ATLAS AI (MPF v7.3).
.DESCRIPTION
    Creates `.venv`, installs core dependencies (and optional OCR/Playwright extras),
    initializes `.env` from `.env.example` if absent, and runs `python main.py doctor`.
.EXAMPLE
    .\scripts\setup_env.ps1
    .\scripts\setup_env.ps1 -WithOptional -WithPlaywright
#>

param(
    [switch]$WithOptional,
    [switch]$WithPlaywright,
    [switch]$UseLockFile
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

Write-Host "[1/5] Checking Python 3.10+ ..." -ForegroundColor Cyan
python -c "import sys; assert sys.version_info >= (3, 10), f'Python 3.10+ required, found {sys.version}'; print(sys.version)"

$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "[2/5] Creating virtual environment at .venv ..." -ForegroundColor Cyan
    python -m venv $VenvDir
} else {
    Write-Host "[2/5] Reusing existing virtual environment at .venv" -ForegroundColor Green
}

Write-Host "[3/5] Installing Python dependencies ..." -ForegroundColor Cyan
& $VenvPy -m pip install --upgrade pip
if ($UseLockFile -and (Test-Path "requirements-lock.txt")) {
    & $VenvPy -m pip install -r requirements-lock.txt
} else {
    & $VenvPy -m pip install -r requirements.txt
    if ($WithOptional) {
        & $VenvPy -m pip install -r requirements-optional.txt
    }
}

if ($WithPlaywright) {
    Write-Host "[3b] Installing Playwright Chromium ..." -ForegroundColor Cyan
    & $VenvPy -m playwright install chromium
}

Write-Host "[4/5] Initializing .env configuration ..." -ForegroundColor Cyan
if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (edit as needed; never commit .env)." -ForegroundColor Green
} else {
    Write-Host ".env already exists (preserved untouched)." -ForegroundColor Green
}

Write-Host "[5/5] Running ATLAS AI health check (main.py doctor) ..." -ForegroundColor Cyan
& $VenvPy main.py doctor
if ($LASTEXITCODE -ne 0) {
    Write-Host "Doctor reported missing required dependencies. Review output above." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "`nATLAS AI setup complete!" -ForegroundColor Green
Write-Host "Activate venv:  .\.venv\Scripts\Activate.ps1"
Write-Host "Read-only MPF:  python main.py mpf-read --title `"MPF`" --records 1"
Write-Host "Supervised run: python run_mpf_test.py --records 1 --approve-upload"
