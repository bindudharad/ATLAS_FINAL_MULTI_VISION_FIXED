# End-to-End and Simulator Test Cases

**Document Purpose:** Documents the live desktop WinForms, fault-injection, Mouse+Keyboard-first, Phase 1 left-panel, and Playwright/CDP web end-to-end test suites.  
**Implementation Status:** `VERIFIED`

---

## 1. Full MPF Desktop E2E Suite (`tests/test_mpf_simulator_e2e.py` — 4 Live Tests)

Spawns `mpf_sim_app.ps1` and drives all 38 controls across 5 sections via real `Assistant` + `AgentLoop`:
1. Single complete 38-field record end-to-end (`100.0%` field match, upload confirmed via `Yes` dialog).
2. Multi-record batch (`3` consecutive records, `114` fields total, `Load Another Form` advancement verified).
3. Difficult synthetic record variants (long names, empty optional fields, confusable castes/educations, unusual dates).
4. Approval gate & verification report generation (`validation_report_N.json` and safe decline handling).

---

## 2. Stress & Fault-Injection Suite (`tests/test_mpf_stress_and_failures.py` — 7 Live Tests)

Injects realistic desktop faults via `MpfSimulator.set_faults()` & `steal_focus()`:
1. **Focus Steal Recovery:** Spawns a `TopMost` popup mid-run (`steal_focus(duration_ms=300)`) and verifies `ExecutionSandbox` refocus/resume without losing fields.
2. **Dependent Dropdown Latency:** Delays `Cast → Sub Cast` repopulation (`dependent_delay_ms`) and verifies `_wait_target_enabled()` waits cleanly.
3. **Upload Server Error:** Triggers `upload_error=True` and verifies `_verify_submit()` aborts cleanly instead of marking success.
4. **Stuck Previous Record:** Triggers `stick_previous_record=True` (same `App No` after download) and verifies `AgentLoop` sets `_stop=True` to avoid duplicate upload.
5. **Slow Confirmation / Download Delays:** Tests `confirm_delay_ms`, `upload_delay_ms`, and `download_delay_ms`.
6. **Unavailable Sensitive Option:** Verifies `SENSITIVE_DROPDOWN_TOKENS` prevents guessing when an option is missing from the dropdown catalog.
7. **Repeated Multi-Record Stability:** Verifies cache invalidation (`_invalidate_stale_state()`) across consecutive records.

---

## 3. Mouse + Keyboard First Suite (`tests/test_mouse_keyboard_first.py` — 4 Live Tests)

Verifies `ATLAS_INPUT_MODE=mouse_keyboard` end-to-end against `mpf_sim_app.ps1`:
1. Full 38-field form completion asserting real mouse/keyboard/wheel telemetry (`controls_touched_count > 0`, `textbox_mouse_downs > 0`, `combobox_dropdown_opens > 0`, `right_panel_mouse_wheels > 0`) with direct UIA write callbacks disabled.
2. Pure visual PaddleOCR downward-opening dropdown selection via `VisualDropdownNavigator`.
3. Pure visual PaddleOCR upward-opening dropdown selection near the bottom of the viewport.
4. `WindowCoordinateMapper` geometry refresh after moving/resizing the live window.

---

## 4. Phase 1 Left-Panel Source Reader Suite (`tests/test_mpf_source_reader_phase1.py` — 7 Tests)

1. `test_100_synthetic_records_100pct_accuracy_and_structured_json`: **`3,800 / 3,800` fields (`100.0%`)** across 100 diverse synthetic records.
2. `test_live_winforms_uia_richtext_100_records_complete_and_zero_right_touches`: **`100 / 100` live WinForms records (`3,800 / 3,800 = 100.0%`)**, `ocr_calls == 0`, `uia_tree_scans == 0`, `right_controls_touched == 0`, `right_mouse_wheels == 0`.
3. `test_live_winforms_visual_ocr_only_owner_drawn_scrolled_panel_complete`: **`38 / 38` fields (`100.0%`)** on owner-drawn GDI+ panel (0 UIA text / 0 `WM_GETTEXT`), asserting `left_mouse_wheels > 0`, `right_mouse_wheels == 0`, `right_controls_touched == 0`, `left_scroll_y == 0` restored.
4. `test_live_winforms_uia_labels_structured_elements_channel`: **`38 / 38` (`100.0%`)** via Channel 2 Win32 static labels including below-fold rows.
5. `test_live_winforms_special_cases_duplicate_missing_unreadable_ambiguous`: Live verification of `DUPLICATE`, `MISSING`, `UNREADABLE`, and `AMBIGUOUS` (swapped section code).
6. `test_live_winforms_dynamic_content_change_and_cache_stability`: Cache hit, live text mutation refresh, and 5× repeat determinism.
7. `test_cli_mpf_read_offline_simulator_generates_json_and_validation_reports`: End-to-end CLI invocation (`python main.py mpf-read --simulator`) verifying `record_*.json`, `validation_*.json`, and `summary.json`.

---

## 5. Web E2E Tests (`tests/test_universal_form_engine.py`, `tests/test_web.py`)

Drives live headless Chromium via Playwright / CDP against `tests/web_apps/universal_form/index.html` and `react_page.html`, verifying DOM field discovery, semantic mapping, cascading `Country → State → City` selects, custom ARIA comboboxes, conditional checkbox reveal, file upload, DOM read-back verification, and `launch_count == 0` in attach-existing mode.

---

## 6. Related Documents

- [Testing Strategy & Simulators](./testing-strategy-and-simulators.md)
- [Test Results & Quality Gates](./test-results-and-quality-gates.md)
- [Performance & Scalability](./performance-and-scalability.md)
