# MPF Desktop Performance Report (Real Mouse + Keyboard WinForms Measurements)

**Target Application:** MRJ Associates — MPF Form Filling Software (7.3) (Native `.NET System.Windows.Forms`)
**Execution Architecture:** **Mouse + Keyboard First (`ATLAS_INPUT_MODE=mouse_keyboard`, default)** — zero direct UIA write/select/invoke/scroll-pattern mutations; UIA strictly read-only observation
**Branch / Release:** `prod/mpf-v73-readiness` (`ATLAS AI v1.4.0`)
**Manual Baseline Source:** `C:\Projects\ATLAS AI\Original Video\Screen Recording 2026-12-05 213235.mp4` (`393.93 s` total, `~300.0 s` active filling, `~34 s` upload server wait, `~32 s` download server wait, 38 fields / 5 sections)
**Measured Desktop Benchmark Sources:**
- `reports/final_validation/performance_results.json` (`tools/mpf_simulator/benchmark.py` — live native `.NET System.Windows.Forms` MPF v7.3 simulator, 2 records × 38 fields = 76 fields per mode, measured `2026-12-06T21:43:40`)
- `reports/final_validation/phase1_source_benchmark.json` (`tools/mpf_simulator/source_panel/benchmark_phase1.py` — live WinForms left source panel, 10 UIA records + 3 OCR-only scrolled records, measured `2026-12-06T21:55:44`)
- `reports/production_benchmark.json` (consolidated benchmark artifact)

> **Measurement Integrity Note:** Browser DOM timings are **not** used here. All automated timings below are real Windows desktop measurements executed via Mouse + Keyboard input against native `.NET System.Windows.Forms` controls. **Live production MPF v7.3 `.exe` timing is `PRODUCTION PENDING`** because the protected production binary is not running on this workstation; real production server latency (`~34 s` upload + `~32 s` download = `~66 s` observed in the reference video) is external network wait time added on top of ATLAS's active filling time.

---

## 1. End-to-End 38-Field Mouse + Keyboard Desktop Benchmark (`performance_results.json`)

| Metric | Manual Human Video (1 rec) | ATLAS Mouse+KB Baseline (`legacy_delays`) | ATLAS Mouse+KB Optimized (`optimized_fast_desktop`) | Improvement |
|---|---:|---:|---:|---|
| **Total Wall Time (2 records)** | ~787.9 s (est. 2×) | `325.450 s` | **`35.553 s`** | **`9.15×` faster** (`289.897 s` saved) |
| **Average Time per Record (incl. attach/map)** | `393.9 s` (`~300.0 s` active) | `162.725 s` | **`17.776 s`** | **`9.15×` vs baseline** / **`~16.9×` active vs human** |
| **Per-Record Active Fill Durations (Rec 1 / Rec 2)** | `~300.0 s` active | `159.43 s` / `157.49 s` | **`15.21 s` / `14.68 s`** | Consistent `< 15.5 s` active fill/record |
| **Authoritative Field Accuracy** | 38 / 38 (100%) | `76 / 76 (100.0%)` | **`76 / 76 (100.0%)`** | Zero accuracy regression |
| **Total UIA Read-Only Scans (2 records)** | N/A | `24` | **`7`** | **`-70.8%` COM scans** |
| **Total OCR Calls Executed** | N/A | `0` | **`0`** | Pure Mouse+KB + read-only verify |

### Live 3-Record E2E Regression Run (`tests/test_mpf_simulator_e2e.py::test_full_three_record_lifecycle_and_all_38_fields`)
- **3 full 38-field records (114 fields + 3 uploads + 2 downloads + simulator startup):** **`55.30 s` total** (`~18.4 s/record` end-to-end, `100%` field match).

### Projected Production MPF v7.3 Cycle Time (Including External Server Waits)
Adding the real server upload (`~34 s`) and download (`~32 s`) latencies observed in `Screen Recording 2026-12-05 213235.mp4` to ATLAS's measured active fill time (`~15.0 s`):
- **Human Manual Cycle:** `~300 s` active fill + `~66 s` server waits + `~28 s` transitions = **`~394 s/record` (~9 records/hour)**
- **ATLAS Projected Production Cycle:** `~15 s` active fill + `~66 s` server waits = **`~81 s/record` (~44 records/hour, ~4.9× total wall-clock throughput, ~20× faster active form entry)** *(exact live server timing remains `PRODUCTION PENDING`)*.

---

## 2. Stage-by-Stage End-to-End Breakdown (2 Records Combined, `performance_results.json`)

| Stage | Baseline (`legacy_delays`) | Optimized (`optimized_fast_desktop`) | Speedup / Mechanism |
|---|---:|---:|---|
| `attach_and_map` (initial discovery) | `4.421 s` | `5.089 s` | One-time layout discovery across 38 WinForms controls |
| `source_extraction` (left panel) | `0.001 s` | **`0.001 s`** | Phase 1 `MpfSourceReader` Win32 fast path (`mode="uia"`) |
| `text_entry` (20 editable textboxes) | `23.915 s` | **`0.253 s`** | **`94.5×` faster** — direct click + fast typing / `Ctrl+V` clipboard paste (`~12.7 ms`/textbox) |
| `dropdown_selection` (52 ComboBoxes) | `115.656 s` | **`20.756 s`** | **`5.6×` faster** — visible row click + `Home` → First-Letter Jump + `PageDown` verified keyboard (`~0.40 s`/dropdown) |
| `date_entry` (2 `SysDateTimePick32` DOBs) | `5.061 s` | **`0.039 s`** | **`129.8×` faster** — day-segment click + leap-year-safe keyboard entry (`~19.5 ms`/DOB vs `~28 s` manual) |
| `scrolling_and_refresh` (right `AutoScroll`) | `52.414 s` | **`3.305 s`** | **`15.9×` faster** — margin-safe mouse wheel + `< 6 ms` Win32 live rect refresh |
| `verification` (all 76 fields) | `0.107 s` | `7.691 s` | Strict read-back verification across all 76 filled fields |
| `upload_and_transition` (2 uploads + next-rec) | `3.061 s` | **`0.106 s`** | **`28.9×` faster** — real mouse clicks on `Upload Details`, `Yes`, and `Load Another Form` + modal-poll OCR skip |

---

## 3. Left Source Panel Extraction Benchmark (`phase1_source_benchmark.json`)

| Channel | Records × Fields | Previous Implementation | New `MpfSourceReader` | Speedup | Accuracy |
|---|---:|---:|---:|---:|---:|
| **Channel 1: Win32 RichText (`mode="uia"`)** | 10 × 38 = 380 | `941.15 ms/rec` (`10` UIA scans) | **`5.75 ms/rec`** (`0` UIA scans, `0` OCR) | **`163.6×`** | **`380 / 380 (100.0%)`** |
| **Channel 3: Owner-Drawn Visual OCR-Only (Scrolled)** | 3 × 38 = 114 | `12.218 s/rec` | **`5.371 s/rec` warm** (`6.873 s/rec` cold) | **`1.78×`** | **`114 / 114 (100.0%)`** |

### Channel 1 Stage Breakdown (`5.75 ms` average per 38-field record)
- `panel_detect_s`: **`2.97 ms`**
- `uia_extract_s`: **`1.38 ms`**
- `reconstruct_s`: **`0.76 ms`**
- `validate_s`: **`0.61 ms`**

---

## 4. Key Performance Engineering Wins in v1.4.0

1. **`Home` → First-Letter Jump + `PageDown` Seek for Giant Catalogs (`atlas/act/controls.py`):** Prioritizes verified keyboard navigation (`Home` → first letter → prefix sweep) ahead of 80-step popup wheel scrolling when `value_reader` is available and sensitive-option existence is pre-verified, dropping long dropdown selections (e.g., `Education='MS'`, 700-item `District`, `Sub Cast`) from `~8.0 s` to **`< 0.15 s`** (`>50×` faster).
2. **Fast Win32 `EnumChildWindows` Fallback in `option_bbox()` (`atlas/observe/uia.py`):** Eliminates `1,180 ms` COM tree walks after right-panel scrolls (`3–4 ms` lookup).
3. **Zero-OCR Submit Modal Polling (`atlas/understanding/mpf_source_reader.py`, `atlas/workflow/loop.py`):** Fixed `mode="uia"` never falling through to PaddleOCR (`9 s` cold init eliminated during upload/download overlays) and skipped source-panel reads while `Uploading...` / `Downloading...` modals cover the form.
4. **Deterministic Fast Input + Clipboard Paste (`Ctrl+V`):** Eliminates artificial sleeps while preserving real mouse movement, clicks, wheel scrolls, and keystrokes (`~12.7 ms`/textbox).
5. **Overshoot-Safe Independent Right-Panel Scrolling + `< 6 ms` Coordinate Refresh:** Reduces `scrolling_and_refresh` from `52.41 s` to **`3.31 s`** (`15.9×` speedup).
