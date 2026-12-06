<#
.SYNOPSIS
    Part 10: Single-command autonomous validation pipeline for ATLAS AI MPF Agent.
.DESCRIPTION
    Executes environment verification, static syntax checks, existing regression
    tests, real native WinForms simulator E2E tests, stress & failure-injection
    tests, real desktop WinForms performance benchmarks, and generates
    reports/final_validation/*.
    Exits with a non-zero code on any critical failure.
#>

param(
    [int]$BenchmarkRecords = 2,
    [switch]$SkipBenchmark
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

$ReportDir = Join-Path $RepoRoot "reports\final_validation"
$JunitDir = Join-Path $ReportDir "junit"
New-Item -ItemType Directory -Force -Path $JunitDir | Out-Null

$CriticalFailures = 0

function Run-Stage {
    param([string]$Title, [scriptblock]$Action)
    Write-Host "`n============================================================" -ForegroundColor Cyan
    Write-Host "[STAGE] $Title" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[FAIL] $Title exited with code $LASTEXITCODE" -ForegroundColor Red
        $script:CriticalFailures += 1
    } else {
        Write-Host "[PASS] $Title" -ForegroundColor Green
    }
}

# 1. Environment & Dependency Check
Run-Stage "1. Environment & Dependency Check (main.py doctor)" {
    python main.py doctor
}

# 2. Static Syntax Verification
Run-Stage "2. Static Syntax Verification (py_compile)" {
    python -m py_compile `
        atlas/observe/uia.py `
        atlas/mapping/uia_map.py `
        atlas/act/controls.py `
        atlas/act/executor.py `
        atlas/act/mouse.py `
        atlas/act/keyboard.py `
        atlas/act/clipboard.py `
        atlas/act/verify.py `
        atlas/vision/capture.py `
        atlas/assistant/assistant.py `
        atlas/workflow/field_engine.py `
        atlas/workflow/scroller.py `
        atlas/workflow/loop.py `
        tools/mpf_simulator/synthetic_records.py `
        tools/mpf_simulator/launcher.py `
        tools/mpf_simulator/runner.py `
        tools/mpf_simulator/benchmark.py `
        tests/test_mpf_simulator_e2e.py `
        tests/test_mpf_stress_and_failures.py `
        tests/test_mouse_keyboard_first.py `
        scripts/generate_validation_reports.py
}

# 3. Existing Main Regression Suite (Unit + Mocked UIA + Real Web)
Run-Stage "3. Existing Main Test Suite (excluding live simulator & legacy hanging flow tests)" {
    python -m pytest -p no:asyncio tests `
        --ignore=tests/test_uia_flow.py `
        --ignore=tests/test_mpf_simulator_e2e.py `
        --ignore=tests/test_mpf_stress_and_failures.py `
        --ignore=tests/test_mouse_keyboard_first.py `
        --ignore=tests/test_mpf_source_reader_phase1.py `
        --junitxml="$JunitDir\existing_main.xml" `
        -q
}

# 4. Existing UIA Flow Regression Suite (excluding 2 documented pre-existing hangs)
Run-Stage "4. Existing UIA Flow Suite (non-hanging tests)" {
    python -m pytest -p no:asyncio tests/test_uia_flow.py `
        -k "not test_field_driven_loop_multi_record_reset_detection and not test_excel_export_appends_one_row_per_record" `
        --junitxml="$JunitDir\existing_uia_flow.xml" `
        -q
}

# 5. Live Native WinForms Simulator End-to-End Integration Suite
Run-Stage "5. Live Native WinForms Simulator E2E Tests" {
    python -m pytest -p no:asyncio tests/test_mpf_simulator_e2e.py `
        --junitxml="$JunitDir\mpf_simulator_e2e.xml" `
        -v --tb=short
}

# 6. Live Native WinForms Stress & Failure-Injection Suite
Run-Stage "6. Live Native WinForms Stress & Failure-Injection Tests" {
    python -m pytest -p no:asyncio tests/test_mpf_stress_and_failures.py `
        --junitxml="$JunitDir\mpf_stress_and_failures.xml" `
        -v --tb=short
}

# 7. Mouse+Keyboard-First & Pure Visual OCR Dropdown Suite
Run-Stage "7. Live Mouse+Keyboard-First & Pure Visual OCR Dropdown Tests" {
    python -m pytest -p no:asyncio tests/test_mouse_keyboard_first.py `
        --junitxml="$JunitDir\mpf_mouse_keyboard_first.xml" `
        -v --tb=short
}

# 8. Phase 1 Ultra-Fast Left-Panel Source Reader Suite (UIA + Visual OCR + Labels + CLI)
Run-Stage "8. Phase 1 Left-Panel Source Reader Suite (100+ synthetic & live WinForms)" {
    python -m pytest -p no:asyncio tests/test_mpf_source_reader_phase1.py `
        --junitxml="$JunitDir\mpf_source_reader_phase1.xml" `
        -v --tb=short
}

# 9. Real Desktop WinForms Performance Benchmark
if (-not $SkipBenchmark) {
    Run-Stage "9. Live Desktop WinForms Mouse+Keyboard Performance Benchmark ($BenchmarkRecords records x 2 modes)" {
        python -m tools.mpf_simulator.benchmark `
            --records $BenchmarkRecords `
            --output "$ReportDir\performance_results.json"
    }
}

# Check whether actual production MPF v7.3 app is running (non-invasive)
$LiveMpfDetected = "false"
$mpfProcs = Get-Process | Where-Object { $_.MainWindowTitle -match "MPF Form Filling Software" -and $_.MainWindowTitle -notmatch "SIMULATOR" }
if ($mpfProcs) {
    $LiveMpfDetected = "true"
}

# 10. Generate Consolidated Validation Reports
Run-Stage "10. Generate Consolidated Validation Reports (reports/final_validation/)" {
    python scripts/generate_validation_reports.py `
        --out-dir "$ReportDir" `
        --junit-dir "$JunitDir" `
        --live-mpf-detected $LiveMpfDetected
}

if ($CriticalFailures -gt 0) {
    Write-Host "`nVALIDATION FAILED: $CriticalFailures stage(s) failed." -ForegroundColor Red
    exit 1
}

Write-Host "`nALL VALIDATION STAGES PASSED. Reports written to $ReportDir" -ForegroundColor Green
exit 0
