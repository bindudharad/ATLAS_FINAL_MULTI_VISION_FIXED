# MPF Desktop Performance Report (Real Mouse + Keyboard WinForms Measurements)

**Target Application:** MRJ Associates — MPF Form Filling Software (7.3) (Native `.NET System.Windows.Forms`)
**Execution Architecture:** **Mouse + Keyboard First (`ATLAS_INPUT_MODE=mouse_keyboard`, default)** — zero direct UIA write/select/invoke/scroll-pattern mutations; UIA strictly read-only observation
**Manual Baseline Source:** `Screen Recording 2026-12-05 213235.mp4` (`393.9 s` total, `300.0 s` active filling, 38 fields / 5 sections)
**Measured Desktop Benchmark Source:** `reports/final_validation/performance_results.json` (`tools/mpf_simulator/benchmark.py` running ATLAS live against the native `.NET System.Windows.Forms` MPF v7.3 simulator — **3 records × 38 fields = 114 fields per mode**)

> **Measurement Integrity Note:** Browser DOM timings (`PERFORMANCE_BEFORE_AFTER.md`) are **not** used here. All automated timings below are real Windows desktop measurements executed via Mouse + Keyboard input against native `.NET System.Windows.Forms` controls. Live production MPF v7.3 server waits (~34 s upload / ~32 s download) are external network time not present in the local simulator.

---

## 1. Real Desktop Mouse + Keyboard Before vs. After Benchmark (3 Records × 38 Fields = 114 Fields)

| Metric | Manual Human Video (1 rec) | ATLAS Mouse+KB Baseline (`legacy_delays`) | ATLAS Mouse+KB Optimized (`optimized_fast_desktop`) | Improvement |
|---|---:|---:|---:|---|
| **Total Wall Time (3 records)** | ~1,181.7 s (est. 3×) | `486.429 s` | **`60.688 s`** | **`8.02×` faster** (`425.741 s` saved) |
| **Average Time per Record (38 fields)** | `393.9 s` (`300.0 s` active) | `162.143 s` | **`20.229 s`** | **`8.02×` vs baseline** / **`~14.8×` active vs human** (`~19.5×` total) |
| **Per-Record Durations (Rec 1 / 2 / 3)** | `393.9 s` | `154.06 s` / `164.01 s` / `154.76 s` | **`18.63 s` / `21.64 s` / `14.60 s`** | Stable across multi-record batch |
| **Authoritative Field Accuracy** | 38 / 38 (100%) | `114 / 114 (100.0%)` | **`114 / 114 (100.0%)`** | Zero accuracy regression |
| **Total UIA Read-Only Scans (3 records)** | N/A | `21` | **`6`** | **`-71.4%` COM scans** |
| **Total OCR Calls Executed** | N/A | `0` | **`0`** | Pure Mouse+KB + read-only verify |

---

## 2. Stage-by-Stage Mouse + Keyboard Breakdown (3 Records Combined, `performance_results.json`)

| Stage | Baseline (`legacy_delays`) | Optimized (`optimized_fast_desktop`) | Speedup / Mechanism |
|---|---:|---:|---|
| `attach_and_map` (initial discovery) | `4.459 s` | `4.950 s` | Initial layout discovery across 38 controls |
| `source_extraction` (left panel) | `0.001 s` | `0.001 s` | Direct left-panel text parse |
| `text_entry` (30 editable textboxes) | `35.605 s` | **`0.442 s`** | **`80.5×` faster** — direct click + fast typing / `Ctrl+V` clipboard paste (~14.7 ms/textbox) |
| `dropdown_selection` (78 ComboBoxes) | `176.988 s` | **`26.019 s`** | **`6.8×` faster** — real mouse click open + mixed-DPI visible row click / mouse-wheel popup scroll / verified `Home`+`Down`+`Enter` (~0.33 s/dropdown) |
| `date_entry` (3 `SysDateTimePick32` DOBs) | `7.768 s` | **`0.055 s`** | **`141×` faster** — real day-segment click + leap-year-safe keyboard entry (~18.3 ms/DOB vs ~28 s manual!) |
| `scrolling_and_refresh` (right `AutoScroll`) | `51.788 s` | **`14.849 s`** | **`3.5×` faster** — safe right-panel margin mouse wheel (capped at 55% viewport height to prevent overshoot) + `~6 ms` live coordinate refresh |
| `verification` (all 114 fields) | `0.151 s` | `11.242 s` | Evidence-based read-back verification across all 114 fields |
| `upload_and_transition` (3 uploads + next-rec) | `4.533 s` | **`0.132 s`** | **`34.3×` faster** — real mouse clicks on `Upload Details`, `Yes`, and `Load Another Form` |

---

## 3. Key Mouse + Keyboard Optimizations Implemented

1. **Deterministic Fast Input (`ATLAS_FAST_MODE=True`):** Removes artificial Bezier sweeps and inter-character sleeps while preserving real mouse movement, clicks, wheel scrolls, and keystrokes.
2. **Clipboard Paste (`Ctrl+V`) for Long Text:** Automatically pastes values `>= 25` characters via `ClipboardEngine` (`0.02 s` fast settle) rather than typing character-by-character.
3. **Mixed-DPI Exact Popup Row Clicking & Mouse-Wheel Popup Scrolling:** Computes exact physical row coordinates across mixed-DPI windows (`125%` monitor vs `96-DPI` WinForms) so visible dropdown rows click cleanly on attempt 0, and long dropdowns scroll inside the open popup with real mouse wheel before clicking the exact visible row.
4. **Overshoot-Safe Independent Right-Panel Wheel Scrolling:** Aims wheel events at the safe left margin of the right panel (`left + 4, center_y`) so ComboBoxes never hijack wheel events and the left panel receives `0` accidental scrolls; caps wheel bursts to ~55% of viewport height so fields are never scrolled past the top edge.
5. **Fast Live Win32 Coordinate Refresh (`~6 ms`):** Refreshes live control rects after right-panel scrolls without full 3 s COM tree walks (`6` scans across 3 records).
6. **Clean Popup Dismissal on `ALREADY_CORRECT` Skips:** Presses `Escape` whenever a pre-check skips a `SELECT` action whose preceding focus click opened the dropdown, preventing stale popups from intercepting the next field's click.
