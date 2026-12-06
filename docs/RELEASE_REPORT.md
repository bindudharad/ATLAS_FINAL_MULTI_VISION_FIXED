# ATLAS AI — Production Readiness Release Report (`v1.4.0`)

**Release Tag / Branch:** `prod/mpf-v73-readiness` (branched from `main` @ `22a89e7`)
**Target Remote:** `atlas_final` (`https://github.com/bindudharad/ATLAS_FINAL_MULTI_VISION_FIXED.git`)
**Release Date:** 2026-12-06
**Status:** **SIMULATOR & SECURITY VERIFIED — LIVE PRODUCTION MPF BINARY `PRODUCTION PENDING`**

---

## 1. Release Highlights

1. **Video-Aligned MPF v7.3 Workflow Hardening:**
   - Analyzed the complete `393.93 s` reference video (`Screen Recording 2026-12-05 213235.mp4`, 28 extracted keyframes) and fixed every structural gap identified between the codebase and live MRJ Associates MPF v7.3 behavior (`docs/PRODUCTION_VIDEO_ANALYSIS.md`, `docs/PRODUCTION_READINESS_AUDIT.md`).
   - Stripped Win32 `&` accelerator mnemonics in `UiaBackend.find_button_rect()` and `invoke_button()` so standard `#32770` MessageBox `&Yes` / `&No` dialogs click reliably.
   - Replaced dead `_cached_node_at()` call in `open_combo_popup_rect()` and added `< 0.5 ms` Win32 `EnumChildWindows` fallback in `option_bbox()` (eliminating `1,180 ms` COM walks).
   - Hardened `_click_mpf_dialog_button()` to strictly match the attached target MPF process PID.
   - Upgraded `_select_by_verified_keyboard()` to `Home` → First-Letter Jump → Prefix Sweep + `PageDown` seek (`max_steps=400`) and prioritized it for off-viewport items inside giant catalogs (`District`, `Cast`, `Sub Cast`, `Education`, `Annual Income`), dropping active fill time to **`14.68–15.21 s/record`** (`9.15×` speedup).
   - Fixed `MpfSourceReader.read_window(mode="uia")` so it never falls through to PaddleOCR during modal transitions, and skipped source reads during `Uploading...` / `Downloading...` modals.
   - Raised `_submit_reset_timeout` from `45 s` to `90 s` and fixed post-`Load Another Form` deadline extension to support the real `~34 s` upload + `~32 s` download server cycle.
   - Added thread-safe `suppress_escape_hotkey()` so programmatic dropdown dismissal never self-triggers the global `ESC` pause hotkey.
   - Fixed `_drag_scroll()` scrollbar X-coordinate, `SmartWait.dom_change()` JS attribute name, `ExecutionSandbox` lock + blocked-action counter, `SceneAnalyzer` cache eviction, and `atlas/web/fields.py` `Any` import.

2. **Persistent Duplicate-Submission Prevention & Security Hardening:**
   - Added SQLite `record_lifecycle` table (`APPROVED` → `SUBMITTED` → `CONFIRMED`/`NEXT_RECORD_READY` or `UNCERTAIN`) blocking accidental re-uploads across crashes/restarts.
   - Secured `atlas serve` HTTP command bridge with constant-time bearer/header token auth (`CONTROLLER_API_TOKEN` or auto-generated ephemeral token), strict route allowlist, `64 KB` body cap (`413`), and malformed JSON rejection (`400`).
   - Added `AppConfig.to_dict(redact_secrets=True)` secret masking and bounded screenshot disk retention (`OBSERVE_MAX_SCREENSHOTS=200`, `prune_old_screenshots()`).
   - Hardened `package_zip.py` to exclude all secrets, `.env`, `.git`, databases, Excel files, logs, and video files (`291 files`, `854 KB`, `0` forbidden files verified).

3. **Reproducible Dependency & Setup Tooling:**
   - Split minimal core dependencies (`requirements.txt`) from optional extras (`requirements-optional.txt`: PaddleOCR, Playwright, openpyxl, Anthropic/Google AI SDKs).
   - Generated exact pinned lockfile (`requirements-lock.txt` — 19 core runtime packages pinned to verified Windows Python 3.10.11 versions).
   - Added one-command Windows bootstrap script (`scripts/setup_env.ps1`) and updated `python main.py doctor` to distinguish required vs. `[OPT]` dependencies.

---

## 2. Dependency Audit & Installation Guide

### Verified Runtime Environment
- **OS:** Windows 10 / 11 (x64, `1920×1080`)
- **Python:** `3.10.11`
- **Lockfile:** `requirements-lock.txt` (core desktop automation packages)
- **Optional Extras:** `requirements-optional.txt` (PaddleOCR for owner-drawn visual OCR fallback, Playwright for web mode, openpyxl for Excel export)

### One-Command Clean Windows Setup
```powershell
git clone --branch prod/mpf-v73-readiness https://github.com/bindudharad/ATLAS_FINAL_MULTI_VISION_FIXED.git
cd ATLAS_FINAL_MULTI_VISION_FIXED
.\scripts\setup_env.ps1
```
*(Pass `-WithOptional` to also install PaddleOCR, Playwright, and openpyxl; pass `-WithDev` to install pytest and ruff.)*

### Verify Installation
```powershell
.\.venv\Scripts\Activate.ps1
python main.py doctor
```

---

## 3. Packaging & Artifact Verification

| Check | Command | Result |
|---|---|---|
| **Release ZIP Build** | `python package_zip.py` | **PASS** — `ATLAS-AI-MPF-v1.4.0.zip` (`291 files`, `854 KB` / `874,818 bytes`), `bad_files=[]` (temporary ZIP removed after audit) |
| **10-Stage Validation Pipeline** | `.\scripts\validate_all.ps1` | **PASS** (`647 / 647` tests passed, exit code `0`) |
| **Desktop E2E Benchmark** | `python -m tools.mpf_simulator.benchmark --records 2` | **PASS** — `14.68–15.21 s/rec` active (`17.78 s/rec` avg incl. attach/map), `76/76` (`100%`), `9.15×` speedup |
| **Phase 1 Source Benchmark** | `python -m tools.mpf_simulator.source_panel.benchmark_phase1 --uia-records 10 --ocr-records 3` | **PASS** — `5.75 ms/rec` UIA (`163.6×`, `380/380`), `5.37 s/rec` warm OCR (`1.78×`, `114/114`) |

---

## 4. Known Limitations & Remaining Production Gates

1. **Live Production MPF v7.3 `.exe` Validation (`PRODUCTION PENDING`):** The protected MRJ Associates MPF v7.3 binary was not running on the development workstation. Operators must execute the 4-step live verification checklist in `docs/PRODUCTION_VALIDATION_REPORT.md` (starting with `mpf-read` and `--max-records 1` with `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true`) before unattended batch operation.
2. **Legacy Pre-Existing UIA Flow Hangs:** Two legacy mocked tests in `tests/test_uia_flow.py` (`test_field_driven_loop_multi_record_reset_detection` and `test_excel_export_appends_one_row_per_record`) remain explicitly deselected in `scripts/validate_all.ps1` Stage 4 because they mock blocking input hooks; their real behaviors are fully verified live in Stage 5 (`test_mpf_simulator_e2e.py`).
3. **Optional `ccache` Warning from PaddlePaddle:** On Windows without `ccache`, PaddleOCR emits a benign `UserWarning` on cold import; this does not affect accuracy or standard UIA-only MPF runs (which do not import PaddleOCR).
