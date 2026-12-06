# Running and Packaging Guide

**Document Purpose:** Practical command reference for running every ATLAS AI workflow, diagnostic tool, simulator, test suite, benchmark, and release packager.  
**Implementation Status:** `VERIFIED`

---

## 1. Read-Only Left-Panel Extraction (Phase 1 — Safe on Production MPF)

```powershell
# Read 1 record from live running MPF v7.3 window (strictly read-only)
python main.py mpf-read --title "MPF" --records 1 --out debug/mpf_live_check

# Offline test against WinForms RichTextBox simulator
python main.py mpf-read --simulator --records 3 --out debug/mpf_read_sim

# Offline test against owner-drawn Visual-OCR-Only simulator (real wheel scroll + PaddleOCR)
python main.py mpf-read --simulator --sim-render visual_ocr_only --records 1 --out debug/mpf_read_ocr
```

---

## 2. Full Desktop MPF Data Entry

```powershell
# Recommended MPF runner (Tkinter Dashboard ON by default, prompt before upload)
python run_mpf_test.py --records 3 --approve-upload

# Headless MPF runner with Excel export and JSON summary
python run_mpf_test.py --records 5 --no-dashboard --excel debug/mpf_export.xlsx --json

# Universal attach-first MPF run (never relaunches MPF)
python run_mpf_test.py --records 3 --field-driven --auto

# Main CLI desktop run (with optional Dashboard overlay)
python main.py run --title "MPF" --max-records 3 --overlay
```

---

## 3. Universal Web DOM Automation & Benchmarking

```powershell
# Attach to an already-open browser tab over CDP (start Chrome/Edge with --remote-debugging-port=9222)
python main.py run --auto --url "http://localhost:5173" --max-records 3

# Launch Playwright Chromium explicitly
python main.py run --web --url "http://localhost:5173" --browser chromium --max-records 3

# Run bundled Generic & React-style web DOM benchmarks
python run_universal_web.py --records 3
python run_universal_web.py --records 3 --react
```

---

## 4. Local JSON HTTP Command Server

```powershell
# Start controller on 127.0.0.1:19768
python main.py serve --port 19768
```

```powershell
# Example PowerShell client calls
Invoke-RestMethod http://127.0.0.1:19768/
Invoke-RestMethod -Method Post http://127.0.0.1:19768/command -ContentType "application/json" -Body '{"command":"status"}'
Invoke-RestMethod -Method Post http://127.0.0.1:19768/command -ContentType "application/json" -Body '{"command":"learn_alias","variant":"Genlder","canonical":"Gender"}'
```

---

## 5. Diagnostics, Simulators, Benchmarks & Packaging

```powershell
# Environment check & version
python main.py doctor
python main.py version

# Read-only window & UIA diagnostic snapshot -> debug/mpf/diag-<timestamp>/
python main.py diagnose --title "MPF" --out debug/mpf
python diagnose_mpf_attach.py --title "MPF" --self-test

# Full 9-stage autonomous validation suite (unit + UIA + WinForms simulators + benchmark + reports)
.\scripts\validate_all.ps1 -BenchmarkRecords 2

# Standalone benchmarks
python -m tools.mpf_simulator.benchmark --records 3 --output reports/final_validation/performance_results.json
python -m tools.mpf_simulator.source_panel.benchmark_phase1 --uia-records 10 --ocr-records 3 --output reports/final_validation/phase1_source_benchmark.json

# Package clean release ZIP -> ATLAS-AI-MPF-v1.4.0.zip (ensure no secret .env is present first)
python package_zip.py
```

---

## 6. Related Documents

- [System Requirements & Installation](./system-requirements-and-installation.md)
- [Deployment & Containerization Status](./deployment-and-containerization-status.md)
- [Troubleshooting](../11-MAINTENANCE-AND-OPERATIONS/troubleshooting.md)
