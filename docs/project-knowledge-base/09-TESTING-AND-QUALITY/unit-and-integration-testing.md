# Unit and Integration Testing

**Document Purpose:** Complete inventory of all **66 test modules** (`633` test functions/methods) in `tests/`, grouped by subsystem with exact counts and commands.  
**Implementation Status:** `VERIFIED` (every test file and count directly inspected)

---

## 1. Test Inventory by Subsystem (66 Files, 633 Tests)

| Category | Files | Tests | Test Files (Count) | What Is Verified |
| :--- | :---: | :---: | :--- | :--- |
| **Desktop UIA, Controls & Execution** | 10 | 171 | `test_field_engine.py` (43), `test_uia_flow.py` (28), `test_uia_read.py` (22), `test_controls.py` (18), `test_executor.py` (18), `test_uia_select.py` (16), `test_attach.py` (13), `test_advanced_dropdown.py` (6), `test_date_and_special_fields.py` (4), `test_clipboard.py` (3) | Field queue, `DateGroupTarget`, UIA tree read/select, `ControlEngine`, `ActionExecutor` recovery, 4-tier dropdowns, WinForms DTP, sentinel clipboard, window attach strategies |
| **Core Workflow, Safety & Infrastructure** | 14 | 109 | `test_workflow.py` (19), `test_sandbox.py` (15), `test_planner.py` (9), `test_states.py` (9), `test_watchdog.py` (9), `test_config.py` (7), `test_memory.py` (7), `test_models.py` (7), `test_controller.py` (6), `test_logging.py` (6), `test_hud_placement.py` (5), `test_events.py` (4), `test_hotkeys.py` (3), `test_metrics_logging_dashboard.py` (3) | `AgentLoop`, `ExecutionSandbox`, `ActionPlanner`, 39-state FSM, 2-level watchdogs, `AppConfig`, SQLite `MemoryStore`, `CommandServer` HTTP API, logging/sanitization, HUD placement, `EventBus`, hotkeys, KPI dashboard |
| **Universal Attach-First Subsystem** | 10 | 86 | `test_universal_attach.py` (12), `test_no_unnecessary_launch.py` (11), `test_universal_detector.py` (10), `test_universal_restart_policy.py` (10), `test_universal_classifier.py` (8), `test_universal_learning.py` (8), `test_universal_smart_wait.py` (8), `test_universal_form_engine.py` (7), `test_universal_models.py` (6), `test_universal_performance.py` (6) | Cases A–H attach planning, zero-relaunch regressions, weighted target ranking, `RestartPolicy`, `ApplicationClassifier`, `MethodLearner`, `SmartWait`, `WebFormEngine` E2E, `UniversalPerformanceReport` |
| **Scrolling & Viewport** | 8 | 70 | `test_scroller.py` (18), `test_scroll.py` (17), `test_viewport.py` (10), `test_scroll_into_view_lock.py` (8), `test_overflow_scroll.py` (6), `test_uia_scroll_pattern.py` (4), `test_plugin_scroll_override.py` (4), `test_scroll_failsafe.py` (3) | 6-method `PanelScroller`, `DualPanelScroll`, `ViewportModel` NO SCROLL RULE, scroll lock, overflow DOM scrolling, UIA ScrollPattern, plugin scroll hook, raw-wheel failsafe |
| **Verification & Value Repair** | 5 | 69 | `test_verify.py` (27), `test_verification.py` (19), `test_value_shape.py` (14), `test_verify_and_dropdown_recovery.py` (6), `test_verification_read_recovery.py` (3) | All 4 verifiers, file-upload read-back, `MATCH`/`MISMATCH`/`UNKNOWN`, `value_ok` & `repair_value`, dropdown & `UNKNOWN` read-only recovery |
| **Mapping, Extraction & Vision/OCR** | 5 | 47 | `test_mapping.py` (17), `test_record_builder.py` (10), `test_preprocess.py` (9), `test_source_contamination.py` (7), `test_sections.py` (4) | Two-pass `SemanticMapper`, `RecordBuilder`, OpenCV OCR preprocessing, UI chrome noise contamination, upload section detection |
| **MPF Simulators, Phase 1 & Domain** | 9 | 47 | `test_mpf_diagnostic.py` (11), `test_mpf_stress_and_failures.py` (7), `test_mpf_source_reader_phase1.py` (7), `test_mpf_integration.py` (5), `test_mpf_simulator_e2e.py` (4), `test_mouse_keyboard_first.py` (4), `test_mpf_source_extraction.py` (4), `test_mpf_field_mapping_v73.py` (3), `test_record_approval_workflow.py` (2) | Live WinForms 38-field E2E, stress/fault injection, Mouse+Keyboard-first & visual OCR dropdowns, Phase 1 left-panel reader (100 synthetic + 100 live UIA + visual OCR + labels), MPF plugin, diagnostics, approval workflow |
| **Web / CDP / Playwright** | 5 | 34 | `test_web_fields.py` (12), `test_web_browser_discovery.py` (8), `test_web_cdp.py` (6), `test_web_tabs.py` (5), `test_web.py` (3) | DOM locators & fingerprints, `BrowserDiscovery`, CDP `/json/version` & `/json/list`, Playwright + mock VLM web E2E |
| **TOTAL** | **66** | **633** | — | — |

---

## 2. API & Frontend Testing Coverage

- **HTTP Controller API Testing:** Covered in `tests/test_controller.py` (`6` tests verifying `CommandServer` lifecycle, `GET` health check, `POST` dispatch for `status`, `attach`, `run`, `learn_alias`, `aliases`, `config`, error handling).
- **Tkinter Dashboard & HUD Placement Testing:** Covered in `tests/test_hud_placement.py` (`5` tests for corner-avoidance math) and `tests/test_metrics_logging_dashboard.py` (`3` tests for headless `Dashboard.snapshot()`, KPI summary, and `sanitize_secrets()`).
- **Web Frontend Testing:** Covered in `tests/test_web.py` (`3` Playwright tests) and `tests/test_universal_form_engine.py` (`7` E2E tests against `index.html` and `react_page.html`).

---

## 3. Running Specific Test Subsets

```powershell
# Core unit suite (583 tests)
python -m pytest -p no:asyncio tests --ignore=tests/test_uia_flow.py --ignore=tests/test_mpf_simulator_e2e.py --ignore=tests/test_mpf_stress_and_failures.py --ignore=tests/test_mouse_keyboard_first.py --ignore=tests/test_mpf_source_reader_phase1.py -q

# Phase 1 left-panel source reader suite (7 tests, live WinForms + PaddleOCR)
python -m pytest -p no:asyncio tests/test_mpf_source_reader_phase1.py -v --tb=short

# Mouse+Keyboard-first & visual OCR dropdown suite (4 tests, live WinForms)
python -m pytest -p no:asyncio tests/test_mouse_keyboard_first.py -v --tb=short
```

---

## 4. Related Documents

- [Testing Strategy & Simulators](./testing-strategy-and-simulators.md)
- [End-to-End & Simulator Test Cases](./end-to-end-and-simulator-test-cases.md)
- [Test Results & Quality Gates](./test-results-and-quality-gates.md)
