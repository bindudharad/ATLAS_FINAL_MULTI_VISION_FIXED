# ATLAS AI — Phase 1 Implementation Report: Ultra-Fast Complete Left Panel Source Reading Engine

**Date:** 2026-12-06  
**Repository:** `Data-Entry-working-Agent` (branch `main`, local changes unpushed)  
**Target Application:** MRJ Associates – MPF Form Filling Software (7.3)  
**Reference Video:** `Screen Recording 2026-12-05 213235.mp4` (`393.9 s`, `1918×1078`, `30 fps`)  
**Phase Boundary Compliance:** Strictly read-only LEFT SOURCE PANEL extraction. **Zero** modifications to right-side form filling, right-side dropdowns, right-side scrolling, upload submission, or next-record workflows.

---

## 1. Executive Summary

Phase 1 delivers a complete, standalone, read-only left-panel source extraction engine (`MpfSourceReader`) capable of extracting all **38 canonical MPF v7.3 fields** across all **5 sections**—including content below the initial viewport—with structured provenance, 10-point completeness validation, strict right-panel exclusion, and automatic scroll-to-top restoration.

### Key Verified Results
- **100-Record Offline Synthetic Accuracy:** `3,800 / 3,800` fields (`100.0%`) across standard, short, long-text, empty-optional, similar-label, and embedded-chrome-noise layouts.
- **100-Record Live WinForms UIA / RichTextBox Accuracy:** `3,800 / 3,800` fields (`100.0%`), **`6.50 ms/record`** average extraction time (**`159.94×` faster** than previous `UiaMapper.build()` at `1,039.43 ms/record`), `0` UIA tree scans, `0` OCR calls, `0` right-panel interactions.
- **Live WinForms Owner-Drawn Visual-OCR-Only Accuracy (0 UIA text / 0 `WM_GETTEXT`):** `114 / 114` fields (`100.0%`) in benchmark (`38 / 38` in test suite) via real mouse-wheel left-panel scrolling, real screenshots, and real PaddleOCR inference; **`7.48 s/record` cold / `5.82 s/record` warm** (**`1.94×` / `2.50×` faster** than previous OCR pipeline), `0` right-panel mouse wheels, `left_scroll_y == 0` restored after every record.
- **Live WinForms Channel 2 (`uia_labels` Static Controls):** `38 / 38` fields (`100.0%`) including off-viewport below-fold `Label` rows.
- **Negative & Edge-Case Verification:** `DUPLICATE` conflicting values, `MISSING` required fields, `UNREADABLE` gibberish values, and `AMBIGUOUS` cross-field section code swaps (`RAI...` under `MBI Code`) all detected and reported live without guessing.
- **Regression Verification:** **616 / 616** tests executed in final sweep passed (`7` Phase 1 tests + `26` UIA flow tests + `583` unit tests; `0` failures, `0` errors), preserving full backward compatibility with all existing ATLAS modules.

---

## 2. Phase-by-Phase Deliverables Inventory

| Phase | Deliverable | Path | Status |
| :---: | :--- | :--- | :---: |
| **0 & 1** | Video ground-truth & existing source-reader audit | [`docs/PHASE1_SOURCE_READER_AUDIT.md`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/docs/PHASE1_SOURCE_READER_AUDIT.md) | Complete |
| **2, 3, 4** | Ultra-fast 4-tier left-panel reader, 38-field structured schema, 10-point validator | [`atlas/understanding/mpf_source_reader.py`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/atlas/understanding/mpf_source_reader.py) | Complete |
| **5** | Dedicated native WinForms Left-Panel Simulator (3 modes: `uia_richtext`, `visual_ocr_only`, `uia_labels`) | [`tools/mpf_simulator/source_panel/`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/tools/mpf_simulator/source_panel/source_sim_app.ps1) | Complete |
| **5** | Deterministic 100+ synthetic record + 5 special-case dataset generator | [`tools/mpf_simulator/source_panel/dataset.py`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/tools/mpf_simulator/source_panel/dataset.py) | Complete |
| **6** | Automated Phase 1 test suite (7 tests covering 100 synthetic + 100 live UIA + live Visual OCR + live Labels + special cases + cache/mutation + CLI) | [`tests/test_mpf_source_reader_phase1.py`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/tests/test_mpf_source_reader_phase1.py) | 7/7 Passed |
| **7** | Live desktop benchmark runner & raw JSON results | [`tools/mpf_simulator/source_panel/benchmark_phase1.py`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/tools/mpf_simulator/source_panel/benchmark_phase1.py), [`reports/final_validation/phase1_source_benchmark.json`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/reports/final_validation/phase1_source_benchmark.json) | Complete |
| **7** | Performance comparison & bottleneck report | [`docs/PHASE1_SOURCE_READER_PERFORMANCE.md`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/docs/PHASE1_SOURCE_READER_PERFORMANCE.md) | Complete |
| **8** | Clean structured 38-field JSON output example | [`docs/PHASE1_STRUCTURED_RECORD_EXAMPLE.json`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/docs/PHASE1_STRUCTURED_RECORD_EXAMPLE.json) | Complete |
| **9** | Read-only CLI command (`python main.py mpf-read`) | [`main.py`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/main.py) | Verified Live |
| **10** | Phase 1 implementation & real-MPF validation guide | [`docs/PHASE1_IMPLEMENTATION_REPORT.md`](file:///c:/Projects/ATLAS%20AI/Data-Entry-working-Agent/docs/PHASE1_IMPLEMENTATION_REPORT.md) | Complete |

---

## 3. Architecture Overview

### 3.1 Left-Panel Detection & Hard Right-Panel Isolation
`MpfSourceReader.detect_left_panel(hwnd)` executes a `< 3.2 ms` native Win32 `EnumChildWindows` pass that:
1. Discovers the exact left source control HWND (`RichEdit20W`, scrollable owner-drawn `Panel`, or left-panel static container).
2. Computes a strict `right_panel_x_boundary` from right-side editable controls (`Edit` / `ComboBox` / `DateTimePicker`) so the reader never reads, screenshots, or scrolls the right destination form.
3. Clips horizontally past the far-left `Project Details` sidebar and vertically above the lower-left `Shift Details` / countdown timer chrome.

### 3.2 4-Tier Fastest-First Extraction Hierarchy
1. **Channel 1 (`uia_text` — Fastest, `~6.5 ms/record`):** Unbounded Win32 `WM_GETTEXTLENGTH` + `WM_GETTEXT` directly on the left source HWND. Captures all 38 fields including content below the viewport with `0` scrolls, `0` screenshots, `0` OCR calls, and `0` COM UIA tree walks.
2. **Channel 2 (`uia_elements` — Fast Structured Controls):** Enumerates child static text controls directly under `panel.source_hwnd` (reading off-viewport `Label` rows without scrolling), falling back to a single scoped UIA element pass when needed.
3. **Channel 3 (`ocr_batch` — Adaptive Left-Panel Scroll + Cached PaddleOCR):** Used automatically when the panel has no accessible text (owner-drawn/image panels):
   - Reuses a process-cached `PaddleOcrReader(preprocess=False)` instance.
   - Scrolls strictly inside the left panel bounding box using `notches = max(2, min(4, panel_height // 160))` (`~45–55%` vertical overlap so no line is ever skipped).
   - Waits for pixel-diff frame stabilization after every wheel step.
   - Reconstructs OCR lines, tolerates real OCR artifacts (trailing periods like `68 Kgs.`, merged header spacing like `Education andCareer Information`, and 1-char `I`/`1`/`L` confusion in 3rd-character section-code prefixes like `FAL` → `FAI` or `EC1` → `ECI`) inside `normalized_value` while preserving `original_value` verbatim.
   - Distinguishes viewport-overlap repetitions (same value at adjacent viewport) from genuine conflicting `DUPLICATE` entries.
   - Detects bottom-of-panel reliably via consecutive identical stabilized frames and restores scroll position back to the top (`left_scroll_y == 0`).
4. **Channel 4 (`visual_fallback`):** Pluggable callback hook for any custom visual extractor.

### 3.3 Structured 38-Field Record & 10-Point Validator
Every extracted field is represented as an `ExtractedField` carrying:
`canonical_name`, `display_name`, `displayed_label`, `original_value`, `normalized_value`, `section`, `status` (`EXTRACTED`, `MISSING`, `UNREADABLE`, `AMBIGUOUS`, `DUPLICATE`, `NOT_APPLICABLE`), `extraction_method`, `confidence`, `evidence`, `viewport_index`, `screenshot_ref`, `duplicate`, `duplicate_values`, `ambiguous`, and `required`.

`MpfSourceValidator` verifies:
1. Coverage of all 38 canonical MPF v7.3 concepts across all 5 sections.
2. Required vs. optional missing field separation.
3. Unreadable / gibberish / low-confidence detection.
4. Conflicting duplicate value detection.
5. Cross-field section code swap detection (`MBI` / `RAI` / `PHI` / `FAI` / `ECI` prefix mismatch → `AMBIGUOUS`).
6. Date-of-birth parseability.
7. UI chrome & section-header exclusion (`excluded_chrome` audit trail).
8. Strict right-panel exclusion (`right_panel_excluded`).
9. Bottom-of-panel completion verification (`bottom_reached`).
10. Per-section completeness breakdown (`section_coverage`).

---

## 4. Test & Validation Results (Separated by Scope)

| Test Scope | Command | Result | Accuracy / Coverage |
| :--- | :--- | :---: | :--- |
| **Static Syntax Check** | `python -m py_compile ...` (6 Phase 1 modules) | **PASS** (`exit 0`) | 6/6 files compiled cleanly |
| **Offline Synthetic (100 records)** | `tests/test_mpf_source_reader_phase1.py::test_100_synthetic_records...` | **PASS** | `3,800 / 3,800` fields (`100.0%`) |
| **Live WinForms UIA RichText (100 records)** | `tests/test_mpf_source_reader_phase1.py::test_live_winforms_uia_richtext...` | **PASS** | `3,800 / 3,800` (`100.0%`), `0` right touches |
| **Live WinForms Owner-Drawn Visual OCR Only** | `tests/test_mpf_source_reader_phase1.py::test_live_winforms_visual_ocr_only...` | **PASS** | `38 / 38` (`100.0%`), `left_mouse_wheels > 0`, `right_mouse_wheels == 0`, top restored |
| **Live WinForms Static Labels (Channel 2)** | `tests/test_mpf_source_reader_phase1.py::test_live_winforms_uia_labels...` | **PASS** | `38 / 38` (`100.0%`) |
| **Live WinForms Special Negative Cases** | `tests/test_mpf_source_reader_phase1.py::test_live_winforms_special_cases...` | **PASS** | `DUPLICATE`, `MISSING`, `UNREADABLE`, `AMBIGUOUS` all verified |
| **Live WinForms Cache & Mutation Stability** | `tests/test_mpf_source_reader_phase1.py::test_live_winforms_dynamic_content...` | **PASS** | Cache hit, live text change refresh, 5× repeat determinism |
| **Read-Only CLI (`mpf-read`) Integration** | `tests/test_mpf_source_reader_phase1.py::test_cli_mpf_read_offline_simulator...` | **PASS** | `record_*.json` + `validation_*.json` + `summary.json` verified |
| **Existing UIA Flow Regression Suite** | `pytest -p no:asyncio tests/test_uia_flow.py -k "..."` | **PASS** | `26 / 26` passed (`3.15 s`) |
| **Existing Unit Regression Suite** | `pytest -p no:asyncio tests --ignore=...` | **PASS** | `583 / 583` passed (`153.47 s`) |
| **Live Production MPF v7.3 App** | Not executed on this workstation | **PENDING USER RUN** | Production app not running locally; ready for 1-command read-only check below |

---

## 5. CLI Usage (`python main.py mpf-read`)

The Phase 1 read-only CLI attaches to a running MPF window (or launches the local simulator in offline mode), reads ONLY the left source panel, validates all 38 fields, prints a structured summary + timings, and exports JSON artifacts without ever touching right-side controls.

### Run Offline Against Local Simulator
```powershell
# UIA RichTextBox mode (default)
python main.py mpf-read --simulator --records 3 --out debug/mpf_read_sim

# Owner-drawn Visual-OCR-Only mode (forces real mouse scrolling + PaddleOCR)
python main.py mpf-read --simulator --sim-mode visual_ocr_only --records 1 --save-screenshots --out debug/mpf_read_ocr
```

### Run Read-Only Against the Live Production MPF v7.3 Application
Open `MPF Form Filling Software (7.3)` with one record loaded on screen, then run this single read-only command:
```powershell
python main.py mpf-read --title "MPF" --records 1 --save-screenshots --out debug/mpf_live_check
```

This will write:
- `debug/mpf_live_check/record_1.json` — complete 38-field structured record with verbatim + normalized values, provenance, and timings.
- `debug/mpf_live_check/validation_1.json` — 10-point validation report (`valid`, `completeness_pct`, `missing_required`, `issues`).
- `debug/mpf_live_check/summary.json` — run summary.
- `debug/mpf_live_check/record_1_screens/` — cropped left-panel viewport screenshots (if OCR fallback is triggered).

---

## 6. Known Limitations & Unverified Production Details

1. **Real MPF v7.3 Control Class:** From the reference video (`Screen Recording 2026-12-05 213235.mp4`), the left panel behaves like a scrollable text/document view, but whether the live production `.exe` exposes a Win32 `RichEdit` (`Channel 1`), child static `Label`s (`Channel 2`), or a custom-drawn image/PDF canvas (`Channel 3`) can only be confirmed when running `python main.py mpf-read --title "MPF"` against the actual binary. `MpfSourceReader` supports all three seamlessly.
2. **Real MPF Label Typos / Custom Font Rendering:** Known typos observed in the video (`Genlder`, `SubCast`, `Cast`) are already aliased in `MPF_SECTION_SCHEMA`. If the live MPF binary renders additional spelling variants or custom fonts under OCR, `debug/mpf_live_check/record_1.json` (`extra_pairs` + `record_1_screens/`) will surface them immediately for one-line alias updates.
3. **Production Right-Panel Non-Interaction Guarantee:** By design, `mpf-read` contains no form-filling, typing, dropdown-clicking, or upload logic; any mouse scrolling is strictly clamped inside `panel.panel_bbox` (`x < right_panel_x_boundary`).
