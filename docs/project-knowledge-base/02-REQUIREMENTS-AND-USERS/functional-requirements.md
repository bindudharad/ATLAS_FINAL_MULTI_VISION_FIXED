# Functional Requirements

**Document Purpose:** Enumerates the verifiable functional requirements of ATLAS AI mapped directly to source code modules and automated tests.  
**Implementation Status:** `VERIFIED` (traced across `atlas/`, `plugins/mpf/`, `main.py`, `run_mpf_test.py`, `run_universal_web.py`, and `tests/`)

---

## 1. Target Discovery & Attachment Requirements

| ID | Requirement | Verification Evidence | Status |
| :---: | :--- | :--- | :---: |
| **FR-01** | Attach to an open Windows desktop window by title substring, explicit HWND, foreground focus, or interactive user click (`WH_MOUSE_LL`). | `atlas/observe/window.py` (`WindowAttacher`), `atlas/observe/click_hook.py`, `tests/test_attach.py` | `VERIFIED` |
| **FR-02** | Discover running desktop windows, browser processes (`chrome`, `msedge`, `brave`, `opera`, `firefox`, `electron`), and CDP tabs (`9222/9229/9230`), score candidates, and attach without launching duplicates unless `AUTO_LAUNCH_TARGET=true`. | `atlas/universal/detector.py`, `attach.py`, `restart_policy.py`, `tests/test_no_unnecessary_launch.py` | `VERIFIED` |
| **FR-03** | Support anchored desktop startup where the operator clicks the first right-side editable control (`Edit`, `ComboBox`, `Calendar`, `Spinner`, `<= 70%` client size) to anchor mapping. | `atlas/assistant/assistant.py` (`run_anchored`, `_capture_start_control`, `_is_valid_anchor`) | `VERIFIED` |
| **FR-04** | Print a clean user-friendly error and exit with code `1` (no raw traceback) when no matching target window is open. | `atlas/diagnostics.py`, `run_mpf_test.py`, `tests/test_mpf_diagnostic.py` | `VERIFIED` |

---

## 2. Source Extraction & Field Discovery Requirements

| ID | Requirement | Verification Evidence | Status |
| :---: | :--- | :--- | :---: |
| **FR-05** | Extract all **38 canonical MPF v7.3 fields** across all **5 sections** from the LEFT source panel (including off-viewport content) using fastest-first channel hierarchy (`uia_text` → `uia_elements` → `ocr_batch` → `visual_fallback`). | `atlas/understanding/mpf_source_reader.py`, `tests/test_mpf_source_reader_phase1.py` | `VERIFIED` |
| **FR-06** | Exclude all application chrome (`Project Details`, `Shift Details`, timers, buttons, section banners) and strictly isolate `x < right_panel_x_boundary` so right-side form data never contaminates source records. | `atlas/mapping/uia_map.py` (`is_noise_label`), `atlas/understanding/mpf_source_reader.py`, `tests/test_source_contamination.py` | `VERIFIED` |
| **FR-07** | Validate extracted left-panel records with explicit per-field statuses (`EXTRACTED`, `MISSING`, `UNREADABLE`, `AMBIGUOUS`, `DUPLICATE`, `NOT_APPLICABLE`), preserving both `original_value` and `normalized_value`. | `atlas/understanding/mpf_source_reader.py` (`MpfSourceValidator`), `docs/PHASE1_STRUCTURED_RECORD_EXAMPLE.json` | `VERIFIED` |
| **FR-08** | Discover editable destination controls on desktop (UIA + Win32 + VLM) and web (DOM `_DISCOVER_JS` / `_INSPECT_JS`), deduplicate overlapping boxes (`IoU > 0.85`), and order strictly top-to-bottom, left-to-right. | `atlas/understanding/fields.py`, `atlas/mapping/uia_map.py`, `atlas/web/form_engine.py` | `VERIFIED` |

---

## 3. Semantic Mapping, Value Repair & Planning Requirements

| ID | Requirement | Verification Evidence | Status |
| :---: | :--- | :--- | :---: |
| **FR-09** | Semantically map source labels to target fields via two-pass matching (exact/alias pass + `rapidfuzz` fuzzy pass) enforcing element-type compatibility, value-shape validation, known-concept collision guards, and ambiguity gap checks (`Δ = 0.05`). | `atlas/mapping/mapper.py`, `atlas/understanding/value_shape.py`, `tests/test_mapping.py` | `VERIFIED` |
| **FR-10** | Persist verified label aliases in local SQLite (`memory.db`) and load domain aliases from `plugins/mpf/field_mapping.json` (`125` MPF aliases). | `atlas/memory/store.py`, `plugins/mpf/plugin.py`, `tests/test_memory.py` | `VERIFIED` |
| **FR-11** | Repair formatted text values before entry (strip spaces/hyphens from pincodes, strip non-digits from phones, convert ISO `YYYY-MM-DD` to `DD/MM/YYYY`, collapse numeric spaces). | `atlas/understanding/value_shape.py` (`repair_value`), `tests/test_value_shape.py` | `VERIFIED` |
| **FR-12** | Enforce minimum mapping coverage (`WORKFLOW_MAPPING_COVERAGE_THRESHOLD`, default `0.95`), attempting mapping recovery up to `2` times before blocking submission. | `atlas/workflow/loop.py` (`_recover_field_driven_mapping`, `_recover_viewport_mapping`) | `VERIFIED` |

---

## 4. Execution, Scrolling, Verification & Lifecycle Requirements

| ID | Requirement | Verification Evidence | Status |
| :---: | :--- | :--- | :---: |
| **FR-13** | Operate desktop controls in Mouse+Keyboard-first mode (`ATLAS_INPUT_MODE=mouse_keyboard`) using real mouse clicks, keyboard typing, clipboard paste (`>= 25` chars), and Win32 `WM_*` fallback on locked desktops. | `atlas/act/mouse.py`, `keyboard.py`, `clipboard.py`, `controls.py`, `tests/test_mouse_keyboard_first.py` | `VERIFIED` |
| **FR-14** | Select options in standard, cascading (`Cast -> Sub Cast`), sensitive (`SENSITIVE_DROPDOWN_TOKENS`), downward, and upward-opening dropdowns without guessing missing options. | `atlas/act/controls.py` (`select_option`, `VisualDropdownNavigator`), `tests/test_advanced_dropdown.py` | `VERIFIED` |
| **FR-15** | Enter dates cleanly into WinForms `DateTimePicker` controls (including leap-day safety for `day >= 29`) and collapse 3-combobox date triplets into `DateGroupTarget`. | `atlas/act/controls.py` (`choose_date`), `atlas/workflow/field_engine.py`, `tests/test_date_and_special_fields.py` | `VERIFIED` |
| **FR-16** | Scroll independent form containers to reveal below-the-fold controls using escalating strategies while honoring the **NO SCROLL RULE** in viewport mode and never hijacking ComboBox focus. | `atlas/workflow/scroller.py`, `scroll.py`, `viewport.py`, `tests/test_scroller.py`, `tests/test_viewport.py` | `VERIFIED` |
| **FR-17** | Skip already-correct fields (`ALREADY_CORRECT`) via fast UIA/DOM pre-check, verify every value action post-write (`MATCH`/`MISMATCH`/`UNKNOWN`), run read-only recovery on `UNKNOWN`, and escalate mismatches through `RecoveryPlanner`. | `atlas/act/verify.py`, `verification.py`, `executor.py`, `atlas/reason/recovery.py` | `VERIFIED` |
| **FR-18** | Gate submission behind zero blockers, optional operator approval (`WORKFLOW_REQUIRE_UPLOAD_APPROVAL`), single-shot non-retried submit, modal `Yes` confirmation, upload verification, `Load Another Form` advancement, and stuck duplicate App No detection. | `atlas/workflow/loop.py` (`_submit_field_driven`, `_verify_submit`), `tests/test_record_approval_workflow.py` | `VERIFIED` |
| **FR-19** | Fill and verify generic HTML and React-style ARIA web forms via `WebFormEngine` with per-field method timing and in-memory `MethodLearner` ranking. | `atlas/web/form_engine.py`, `atlas/universal/learning.py`, `tests/test_universal_form_engine.py` | `VERIFIED` |
| **FR-20** | Expose CLI commands (`run`, `serve`, `doctor`, `version`, `diagnose`, `mpf-read`), live Tkinter `Dashboard`/`Overlay`, global Win32 hotkeys, and localhost JSON `CommandServer`. | `main.py`, `atlas/dashboard.py`, `atlas/overlay.py`, `atlas/act/hotkeys.py`, `atlas/assistant/controller.py` | `VERIFIED` |

---

## 5. Related Documents

- [Non-Functional Requirements](./non-functional-requirements.md)
- [Project Features Inventory](../01-PROJECT-FOUNDATION/project-features-inventory.md)
- [Validation Rules](../05-DATABASE-AND-APIS/validation-rules.md)
