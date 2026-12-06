# MPF Automated Testing & Validation Pipeline (Mouse + Keyboard First)

**One-Command Pipeline:** `.\scripts\validate_all.ps1`
**Report Directory:** `reports/final_validation/`
**Latest Full Run:** `2026-12-06T13:20:46` — **`overall_status: PASS`**, **624 passed, 0 failed, 0 errors**, exit code **`0`**

---

## 1. Strict Separation of Test Tiers

Every test tier is tracked and reported independently so mocked or browser tests are never conflated with real Windows desktop Mouse+Keyboard execution or live production testing:

| Tier | Description | Suites Executed | Total | Passed | Failed | Duration |
|---|---|---|---:|---:|---:|---:|
| **Tier 1 — Unit & Mocked UIA/Win32** | Pure unit tests (mapping, parsing, dates, metrics, logging, dashboard) + mocked UIA/Win32 tests | 59 files in `tests/` (excluding Playwright, `test_uia_flow.py`, desktop suites) | 573 | 573 | 0 | ~138 s |
| **Tier 2 — Real Web (Playwright)** | Real Chromium DOM tests (`test_web.py` [3], `test_universal_form_engine.py` [7]) | 2 files inside `existing_main` | 10 | 10 | 0 | ~7 s |
| **Tier 3 — Mocked UIA Flow** | `tests/test_uia_flow.py` (excluding 2 pre-existing headless hangs) | `existing_uia_flow` | 26 | 26 | 0 | 2.77 s |
| **Tier 4 — Real Native WinForms Simulator (Mouse + Keyboard + Vision)** | Live `.NET System.Windows.Forms` MPF v7.3 E2E (4) + Stress/Fault Injection (7) + Mouse+Keyboard & Pure Visual OCR Dropdowns (4) | `test_mpf_simulator_e2e.py`, `test_mpf_stress_and_failures.py`, `test_mouse_keyboard_first.py` | **15** | **15** | **0** | **477.97 s** |
| **Tier 5 — Live Production MPF v7.3** | Real protected production app (not running in this local environment) | Not executed locally | 0 | 0 | 0 | — |
| **TOTAL AUTOMATED** | | **65 test files** | **624** | **624** | **0** | **624.96 s** |

---

## 2. Live Native WinForms Simulator E2E Suite (`tests/test_mpf_simulator_e2e.py` — 4/4 PASSED)

All 4 tests execute in **Mouse + Keyboard First** mode (`ATLAS_INPUT_MODE=mouse_keyboard`, zero direct UIA writes/selects/invokes/scroll-patterns) against the live `.NET System.Windows.Forms` MPF v7.3 simulator:

1. **`test_full_three_record_lifecycle_and_all_38_fields`** — **PASSED**
   - Completes 3 consecutive 38-field records (**114/114 = 100.0%** accuracy, 3 validation JSON reports, 0 duplicate uploads).
   - **Asserts native WinForms `input_telemetry` directly from the simulator** proving real mouse & keyboard events drove every interaction:
     - `controls_touched_count == 37` (every editable control on the form!)
     - `textbox_mouse_downs >= 25`, `textbox_key_downs >= 100`
     - `combobox_dropdown_opens >= 75`, `combobox_mouse_downs >= 75`
     - `dtp_mouse_downs >= 3`, `dtp_key_downs >= 20`
     - `right_panel_mouse_wheels > 0` AND `left_panel_mouse_wheels == 0`
     - `upload_button_mouse_downs == 3`, `yes_button_mouse_downs == 3`, `load_button_mouse_downs >= 2`
2. **`test_upload_approval_gate_declined_blocks_submission`** — **PASSED** (38/38 verified on live controls, 0 uploads).
3. **`test_difficult_edge_cases_long_name_leap_date_confusable_and_empty_optional`** — **PASSED** (`long_name`, `empty_optional`, `similar_options` `Ezhava`/`Thiya`/`D.Arch`/`112 Kgs`, leap-year `29 February 1992`, `normalization_needed` `Kataka / Cancer`).
4. **`test_unavailable_sensitive_option_never_guesses_and_blocks_upload`** — **PASSED** (`Cast` remains `""`, never guesses, 0 uploads).

---

## 3. Live Native WinForms Stress & Failure-Injection Suite (`tests/test_mpf_stress_and_failures.py` — 7/7 PASSED)

1. **`test_focus_interruption_mid_run_completes_cleanly`** — **PASSED** (38/38 = 100.0% across mid-run focus theft)
2. **`test_delayed_dependent_subcast_waits_and_selects_exact`** — **PASSED** (`dependent_delay_ms=450`)
3. **`test_upload_server_error_detected_and_never_reports_success`** — **PASSED** (`upload_error=True`)
4. **`test_delayed_confirm_upload_and_download_transitions`** — **PASSED** (`confirm=400ms`, `upload=600ms`, `download=500ms`)
5. **`test_stuck_previous_record_prevents_duplicate_upload`** — **PASSED** (`stick_previous_record=True`, 0 duplicates)
6. **`test_missing_required_full_name_is_flagged_and_never_corrupted`** — **PASSED**
7. **`test_independent_right_scroll_reaches_bottom_without_moving_left`** — **PASSED**

---

## 4. Mouse+Keyboard-First & Pure Visual OCR Dropdown Suite (`tests/test_mouse_keyboard_first.py` — 4/4 PASSED)

1. **`test_control_engine_mouse_keyboard_first_blocks_direct_uia_mutations`** — **PASSED** (guarantees `value_setter`, `option_setter`, `button_invoker` are NEVER called even if injected).
2. **`test_keyboard_navigation_shortcuts_unit`** — **PASSED** (`Tab`, `Shift+Tab`, `Home`, `End`, `PageUp`, `PageDown`, `Up`/`Down`/`Left`/`Right`, `Enter`, `Escape`).
3. **`test_live_clipboard_paste_and_window_move_coordinate_recovery`** — **PASSED** (live `Ctrl+V` clipboard paste of 40-char name on WinForms `TextBox`, followed by moving the window `(+120, +90)` px and clicking/typing accurately via `WindowCoordinateMapper`).
4. **`test_live_pure_visual_ocr_dropdown_downward_upward_and_missing_sensitive`** — **PASSED** (**ZERO UIA item reads** — drives real WinForms ComboBoxes purely via `ScreenGrabber` (`PrintWindow`) + `PaddleOCR` + `VisualDropdownNavigator.open_and_select()` + real mouse wheel + real row click on both a **downward-opening** long list, an **upward-opening** `Weight` list near the bottom of the screen, and a missing sensitive option closed cleanly with `Escape`).

---

## 5. Running the Pipeline

```powershell
# Full run (624 tests + 3-record Mouse+Keyboard benchmark + reports)
.\scripts\validate_all.ps1 -BenchmarkRecords 3

# Fast re-validation (624 tests + reports, preserves latest benchmark JSON)
.\scripts\validate_all.ps1 -SkipBenchmark
```
