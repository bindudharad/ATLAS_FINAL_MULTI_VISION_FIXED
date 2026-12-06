# Workflow, Scrolling and Plugin Implementation

**Document Purpose:** Detailed implementation reference for `atlas/workflow/` (`loop.py`, `field_engine.py`, `scroller.py`, `scroll.py`, `viewport.py`) and the plugin architecture (`atlas/plugins/`, `plugins/mpf/`).  
**Implementation Status:** `VERIFIED`

---

## 1. Field-Driven Queue & Navigation Engine (`atlas/workflow/field_engine.py`)

- **Field Status Lifecycle (`FieldStatus`):** `PENDING` → `IN_PROGRESS` → `{VERIFIED, ALREADY_CORRECT, FILLED, FAILED, RETRY_PENDING, UNMAPPED, NO_SOURCE, NOT_APPLICABLE}`. Submission requires every source-backed target to be in `_SUBMIT_OK = {VERIFIED, ALREADY_CORRECT}`.
- **Stable Cross-Scroll Identity Keys (`PendingFieldQueue`):**
  1. `("h", handle)` — Win32 child HWND (strongest, survives scrolling & label shifts).
  2. `("aid", control_type, automation_id)` — UIA AutomationId.
  3. `("n", control_type, name, ordinal)` — fallback name + occurrence index.
- **`DateGroupTarget`:** Automatically detects 3 adjacent Day/Month/Year comboboxes sharing a visual row, parent group, or unnamed structural triplet (`_merge_date_groups`), assigns split date components (`_assign_date_values`), and verifies across the union bounding box.
- **`TargetNavigator`:** Computes bounded scroll distances (`[120, 700]` px) and enforces `fillable(target, viewport_rect, clearance=8)` so controls partially hidden under fixed footers are scrolled into full view before interaction.
- **`ScrollCapabilityCache`:** Remembers the first working scroll method per container ID (`r:<runtime_id>`, `h:<hwnd>`, `n:<type:aid:name>`). Starts with `wheel` in `mouse_keyboard_first` mode, else `pattern → dom → wheel`.
- **`ProgressGuard`:** Hard per-field wall-clock deadline (`WORKFLOW_FIELD_TIMEOUT = 20.0 s`) preventing infinite hangs.

---

## 2. Independent Scrolling Subsystems (`scroller.py`, `scroll.py`, `viewport.py`)

### `PanelScroller` (`atlas/workflow/scroller.py`)
- **Container Isolation (`pick_left_right_containers`):** Rejects containers with `-1.0%` invalid scroll percent, outside client rect, or `>= 90%` client area (full-window wrappers); assigns LEFT and RIGHT containers by maximum rectangle overlap.
- **6-Method Escalation Order:** `dom` → `pattern` → `wheel` → `scrollbar-drag` → `keyboard` → `plugin-override`, escalating distance `1× → 2× → 3×` (capped at `900 px`).
- **Mouse+Keyboard-First Behaviour:** Skips `dom` and `pattern`; `_focus_wheel` moves cursor to left margin `(left+4, center_y)` without clicking (avoiding ComboBox wheel hijack) and caps step to `55%` of panel height (`2..7` notches).
- **`ChromeDomScroller`:** Injects JS to mutate `el.scrollTop` for Chromium/Electron apps lacking UIA `ScrollPattern`.

### `DualPanelScroll` & `ViewportModel` (`scroll.py`, `viewport.py`)
- **`ViewportModel` (NO SCROLL RULE):** Evaluates `visible_controls` strictly top-to-bottom / left-to-right. `can_scroll` is `False` until every visible textbox, dropdown, date, checkbox, radio, and upload section is completed and verified.
- **`DualPanelScroll`:** Pure state tracker for split left/right reveal scrolling; computes density-adaptive wheel notches (`3..8`), tracks per-panel signatures and stalls, resyncs `lagging_panel()`, and declares `form_complete()` only when both panels reach bottom and any expected upload section is visible.

---

## 3. Main Workflow Orchestrator (`atlas/workflow/loop.py` — 3,654 lines)

- Drives two execution modes:
  1. `_run_record_field_driven()`: Refreshes `UiaFieldMap`, builds `PendingFieldQueue`, checks `0.95` source coverage (with up to 2 recovery rounds), runs Pass 1 `_fill_from_queue`, Pass 2 completeness sweep, builds `validation_report_N.json`, requests optional approval, executes single-shot `_submit_field_driven` + `_verify_submit`, clicks `Load Another Form`, and detects stuck duplicate `App No` records.
  2. `_run_record()`: Viewport-driven perception → `ActionPlanner` → `_execute_plan` → optional `_scan_fill_revealed_rounds` → `_click_submit_at_end`.
- Persists rich session artifacts (`vision_output.json`, `ocr_output.json`, `field_driven_perf.json`, `validation_report_N.json`, `viewport.json`, `scroll_position.json`, `planner.json`, `execution.json`, `verification.json`, `failure.json`, `focus_history.json`, `watchdog.json`, `performance/run_metrics.json`, `session/record.json`, `session/timeline.json`) and optional Excel rows (`_append_excel_row`).

---

## 4. Plugin Architecture & MPF v7.3 Plugin (`atlas/plugins/`, `plugins/mpf/`)

### `PluginManager` (`atlas/plugins/manager.py`)
- Discovers `<dir>/*.py` and `<dir>/*/plugin.py` via `importlib.util.spec_from_file_location`, invoking `register_plugin()` and instantiating `Plugin` subclasses, deduplicated by `plugin.name`.
- **6 Lifecycle Hooks:** `on_register(assistant)`, `on_event(event)`, `on_record(record)`, `refine_scene(scene)`, `scroll_override(container, pixels)`, `close()`.

### `MpfPlugin` (`plugins/mpf/`)
- **`plugin.py`:** Loads `plugins/mpf/field_mapping.json`, seeds all `125` aliases into `assistant.mapper.aliases` during `on_register()`, delegates `refine_scene()` to `MpfDetector`, and forwards `on_event`/`on_record` to `MpfWorkflow`.
- **`mpf_detector.py`:** Matches window titles against 6 `window_keywords`; splits scene at `mid_x` into `"source"` (left), `"form"` (right), and `"actions"` (bottom `>= 80%` height or upload button labels); upgrades generic element types to declared `combobox`/`date_picker`/`textbox` types.
- **`mpf_workflow.py`:** Counts `UPLOAD_COMPLETED` and `RECORD_FAILED` events for summary reporting.
- **`field_mapping.json`:** Declarative JSON config containing `6` window keywords, `5` upload button labels, `56` field definitions, `125` label aliases (incl. OCR typos `Genlder`, `SubCast`), and `44` UIA AutomationIds.

---

## 5. Related Documents

- [End-to-End Workflow](../04-WORKING-AND-WORKFLOWS/end-to-end-workflow.md)
- [Desktop Automation Implementation](./desktop-automation-implementation.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
