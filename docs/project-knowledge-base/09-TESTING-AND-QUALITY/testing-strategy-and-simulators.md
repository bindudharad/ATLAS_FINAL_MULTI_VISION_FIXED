# Testing Strategy and Simulators

**Document Purpose:** Explains ATLAS AI's 3-tier automated validation pyramid and the architecture of its two native `.NET System.Windows.Forms` MPF simulators plus bundled web test apps.  
**Implementation Status:** `VERIFIED`

---

## 1. Three-Tier Validation Pyramid (`scripts/validate_all.ps1`, `scripts/generate_validation_reports.py`)

ATLAS strictly separates test evidence into three reporting tiers so mocked unit tests are never confused with live desktop OS execution or the protected production MPF binary:

```mermaid
flowchart TB
    T4["Tier 4: Protected Production MPF v7.3 Binary<br/>(Supervised live operator check via python main.py mpf-read)"]
    T3["Tier 3: Real Native WinForms Desktop Simulators & Playwright/CDP Web Apps<br/>(mpf_sim_app.ps1, source_sim_app.ps1, universal_form/server.py)"]
    T2["Tier 2: Mocked UIA Flow & Integration Suites<br/>(tests/test_uia_flow.py, test_mpf_integration.py)"]
    T1["Tier 1: Fast Unit & Component Suites<br/>(583+ unit tests across mapping, verify, scroll, universal, memory, config)"]

    T1 --> T2 --> T3 --> T4
```

> **Host Execution Note:** Always pass `-p no:asyncio` to `pytest` on this Windows host (`python -m pytest -p no:asyncio tests/`) to avoid a pre-existing `pytest-asyncio` plugin collection crash.

---

## 2. Simulator 1: Full 38-Field MPF v7.3 WinForms Simulator (`tools/mpf_simulator/`)

- **App (`mpf_sim_app.ps1`):** Native `.NET System.Windows.Forms` STA `1280×760` desktop window titled `"MPF Form Filling Software (7.3) - [SIMULATOR]"`.
- **Realistic Layout & Chrome:** Top header, far-left `Project Details` noise sidebar (`Start MPF`, `View Pro`), centered green-bordered `MPF (Form Filling Page)` panel, left read-only `RichTextBox` (`txtSourcePanel`), lower-left `Shift Details` panel with live red timer, and scrollable right `Panel` (`pnlRightForm`, `AutoScroll=$true`) containing all 5 sections and 38 real WinForms controls (`TextBox` with `CharacterCasing=Upper`, custom `"dd MMMM yyyy"` `DateTimePicker`, `DropDownList` `ComboBox`es with cascading `Cast → Sub Cast` repopulation), plus bottom `Upload Details` button.
- **Modal Upload Lifecycle:** `form` → `confirm` (`Yes`/`No`) → `uploading` → `uploaded` (`Take Screenshot`, `Load Another Form`, `Go To Main Page`) / `error` → `downloading` → next record.
- **Input Telemetry & Fault Injection:** Tracks real mouse/key/wheel counts per widget class (`controls_touched_count`, `textbox_mouse_downs`, `combobox_dropdown_opens`, `right_panel_mouse_wheels`, etc.) and supports runtime faults (`confirm_delay_ms`, `upload_delay_ms`, `download_delay_ms`, `upload_error`, `stick_previous_record`, `dependent_delay_ms`, `steal_focus`).
- **IPC (`launcher.py::MpfSimulator`):** 50 ms WinForms timer polls atomic JSON command files (`cmd.tmp → cmd.json`) and writes atomic state snapshots (`state.tmp → state.json`).
- **Synthetic Data (`synthetic_records.py`):** Deterministic `generate_batch()` across 27 realistic catalogs (e.g., 37 states, 143 districts, 86 castes incl. confusable `Ezhava`/`Ezhuthachan`, `Fakir`/`Faqir`, 45 educations, 36 heights) plus 7 difficult cases (`long_name`, `empty_optional`, `missing_required`, `similar_options`, `unusual_date`, `unavailable_option`, `normalization_needed`).

---

## 3. Simulator 2: Phase 1 Dedicated Left-Panel Simulator (`tools/mpf_simulator/source_panel/`)

- **App (`source_sim_app.ps1`):** `1160×720` WinForms app supporting **3 left-panel rendering modes**:
  1. `uia_richtext`: Scrollable read-only `RichTextBox` (exercises Channel 1 `WM_GETTEXT`).
  2. `visual_ocr_only`: Owner-drawn GDI+ `PictureBox` inside AutoScroll `Panel` (`Graphics.DrawString`, **zero** UIA text nodes / **zero** `WM_GETTEXT`) forcing real mouse-wheel scrolling + screenshots + PaddleOCR (Channel 3).
  3. `uia_labels`: Individual WinForms `Label` rows inside AutoScroll `Panel` (exercises Channel 2).
- **Decoy Right-Panel Isolation Probe:** Populates a right-side decoy form with poison strings (`DECOY_RIGHT_SIDE_NAME`, etc.) and tracks `right_controls_touched` and `right_mouse_wheels` (asserted `== 0` in all Phase 1 tests).
- **Dataset (`dataset.py`):** `generate_phase1_dataset(count=100, seed=2026)` (standard, empty optional, short, long text, similar labels, embedded chrome noise) + `generate_phase1_special_cases()` (5 negative cases: `duplicate_conflict`, `missing_required`, `unreadable_value`, `swapped_code_ambiguous`, `ocr_scroll_complete`).

---

## 4. Bundled Web Test Apps (`tests/web_apps/universal_form/`)

Local `ThreadingHTTPServer` (`server.py`, `127.0.0.1:8765`) serving `index.html` (standard HTML5 controls, 3-level cascading selects, conditional reveal, scrollable textareas, file upload) and `react_page.html` (custom ARIA `role="combobox"`/`role="listbox"` + dependent selects) for `tests/test_universal_form_engine.py`, `tests/test_web.py`, and `run_universal_web.py`.

---

## 5. Related Documents

- [Unit & Integration Testing](./unit-and-integration-testing.md)
- [End-to-End & Simulator Test Cases](./end-to-end-and-simulator-test-cases.md)
- [Test Results & Quality Gates](./test-results-and-quality-gates.md)
