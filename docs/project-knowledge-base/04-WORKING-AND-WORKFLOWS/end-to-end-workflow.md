# End-to-End Workflow

**Document Purpose:** Traces the complete step-by-step execution workflows for all four primary pipelines: Field-Driven Desktop (`_run_record_field_driven`), Viewport-Driven Desktop (`_run_record`), Phase 1 Read-Only Left Panel (`MpfSourceReader`), and Web DOM (`WebFormEngine`).  
**Implementation Status:** `VERIFIED`

---

## 1. Workflow A: Field-Driven Desktop MPF Record Lifecycle (`atlas/workflow/loop.py`)

```mermaid
flowchart TD
    START([AgentLoop.run]) --> WAIT_REC["_await_record(last_key)<br/>UIA-only source poll"]
    WAIT_REC --> MAP_REF["_refresh_field_map_once()<br/>Win32 ~6ms / UIA walk"]
    MAP_REF -->|No form| FALLBACK["_run_record() Viewport Path"]
    MAP_REF -->|Has form| QUEUE["build_field_queue(field_map, record)<br/>Sort (top,left) + DateGroupTarget"]
    QUEUE --> COV{"source_coverage >= 0.95?"}
    COV -->|No| MREC["_recover_field_driven_mapping()<br/>(up to 2 attempts)"]
    MREC --> COV2{"Recovered >= 0.95?"}
    COV2 -->|No| FAIL_REC["Block Submit -> RecordResult(ok=False)"]
    COV -->|Yes| PASS1
    COV2 -->|Yes| PASS1

    PASS1["Pass 1: _fill_from_queue()"] --> NEXT{"next_pending()?"}
    NEXT -->|Not source_backed| SKIP["Mark NO_SOURCE"] --> NEXT
    NEXT -->|Below viewport| SCR["_scroll_to_target() (RIGHT only)<br/>ScrollCapabilityCache / PanelScroller<br/>Refresh Win32 rects"] --> NEXT
    NEXT -->|Fillable| EN["Wait enabled (cascading dropdowns)<br/><= min(5s, field_timeout)"]
    EN --> EXEC["ActionExecutor.execute()<br/>ALREADY_CORRECT precheck -> ControlEngine<br/>-> VerificationEngine (MATCH/UNKNOWN/MISMATCH)"]
    EXEC -->|ok| MARK["Mark VERIFIED / ALREADY_CORRECT / FILLED"] --> NEXT
    EXEC -->|fail| RETRY{"retries < field_retries?"}
    RETRY -->|Yes| REF["_refresh_and_merge()"] --> EXEC
    RETRY -->|No| MARKF["Mark FAILED"] --> NEXT

    NEXT -->|Queue drained| BLK{"queue.blockers() empty?"}
    BLK -->|No| PASS2["Pass 2 Completeness Sweep<br/>Reset retryable failed targets -> _fill_from_queue()"]
    PASS2 --> VAL
    BLK -->|Yes| VAL["Build validation_report_N.json"]
    VAL --> GATE{"0 blockers & 0 failed<br/>& upload approval OK?"}
    GATE -->|No| FAIL_REC
    GATE -->|Yes| SUB["_submit_field_driven()<br/>Scroll to Upload Details -> single CLICK<br/>-> poll Yes modal (<=6s) -> _verify_submit()"]
    SUB --> LOAD["Click Load Another Form -> wait new App No<br/>Optional Excel export -> _invalidate_stale_state()"]
    LOAD --> WAIT_REC
```

### Key Guardrails Verified in `atlas/workflow/loop.py`
- **Coverage Threshold (`WORKFLOW_MAPPING_COVERAGE_THRESHOLD`, default `0.95`):** Blocks submission if fewer than 95% of source fields map into the queue after recovery.
- **Submission Blocker Check:** `_SUBMIT_OK = {FieldStatus.VERIFIED, FieldStatus.ALREADY_CORRECT}`; any source-backed target in `PENDING`, `FAILED`, `RETRY_PENDING`, or `FILLED` (`UNKNOWN` verification) blocks submission.
- **Single-Shot Submit:** `ActionExecutor._execute_with_recovery` never retries `ActionType.SUBMIT` to prevent double uploads.
- **Stuck Duplicate App No Guard:** In `_verify_submit()`, if download finishes and the exact same `App No` remains on screen, `AgentLoop` sets `self._stop = True` and returns `False` instead of re-uploading a duplicate record.

---

## 2. Workflow B: Viewport-Driven Dual-Panel Loop (`_run_record`)

Used when `WORKFLOW_FIELD_DRIVEN=0` or when UIA finds no form controls (`atlas/workflow/loop.py`, `viewport.py`, `scroll.py`):
1. `SceneAnalyzer` captures and perceives the visible viewport (`SceneDescription`); `PluginManager.refine_scene()` tags `"source"`, `"form"`, and `"actions"`.
2. `SourceReader.read(scene)` extracts visible pairs; `discover_fields(scene)` deduplicates (`IoU > 0.85`) and sorts visible controls by `(top, left)`.
3. `SemanticMapper.map(record, fields)` maps visible fields; `ActionPlanner.plan_fill(...)` builds `FillPlan` (strictly excluding `confidence < 0.85`).
4. `_execute_plan()` executes actions in visual reading order; `ViewportModel` enforces the **NO SCROLL RULE** (`viewport_complete` must be `True` before scrolling).
5. When `WORKFLOW_SCAN_REVEAL_FIELDS=true`, `_scan_fill_revealed_rounds()` locks scroll direction downward (`set_scroll_direction("down")`), scrolls both LEFT and RIGHT panels via `DualPanelScroll` + `PanelScroller` (resyncing `lagging_panel()`, with raw-wheel failsafe after 2 consecutive stalls), fills each newly revealed band, and stops only when `scroll_ctrl.form_complete()`.
6. `_click_submit_at_end()` clicks the upload/submit button once at the bottom of the form.

---

## 3. Workflow C: Phase 1 Read-Only Left-Panel Extraction (`MpfSourceReader.read_window`)

```mermaid
flowchart LR
    H["Target HWND"] --> DET["detect_left_panel(hwnd)<br/>Win32 EnumChildWindows (<3.2 ms)<br/>Sets right_panel_x_boundary"]
    DET --> C1{"Channel 1:<br/>RichEdit WM_GETTEXT?"}
    C1 -->|Complete| PARSE
    C1 -->|No| C2{"Channel 2:<br/>Win32 child statics / UIA?"}
    C2 -->|Complete| PARSE
    C2 -->|No| C3["Channel 3: Cached PaddleOCR<br/>Adaptive left-only wheel scroll (2-4 notches)<br/>Pixel-diff stabilize + bottom detect<br/>Restore scroll to top"]
    C3 --> PARSE["parse_source_text_lines()<br/>Section tracking + noise filter + wrap merge"]
    PARSE --> CON["consolidate_observations()<br/>normalize_source_value + overlap dedupe<br/>6-state SourceFieldStatus"]
    CON --> VAL["MpfSourceValidator.validate()<br/>10-point check (38 fields, code swaps, DOB, bottom)"]
    VAL --> OUT["MpfSourceExtractionResult<br/>record_N.json + validation_N.json"]
```

---

## 4. Workflow D: Universal Attach-First Web DOM Flow (`WebFormEngine`)

1. `UniversalTargetDetector.discover()` merges Win32 windows, browser processes (`BrowserDiscovery`), and CDP tabs (`GET 127.0.0.1:{9222,9229,9230}/json/list`).
2. `AttachFirstManager.plan()` chooses `ATTACH_EXISTING` (Case `A`/`B`) or `BROWSER_UIA` (Case `E`), never launching unless `AUTO_LAUNCH_TARGET=true`.
3. `WebTarget.attach_existing()` connects via `chromium.connect_over_cdp(endpoint_url)` and binds the matching open tab.
4. `WebFormEngine.discover()` injects `_DISCOVER_JS` (up to `120` fields) + `field_fingerprint_js()` + `_find_submit_selector()`.
5. `map_record()` wraps `WebFieldDescriptor` → `EditableField` and runs `SemanticMapper`.
6. `fill_record()` checks `MethodLearner.preferred()` for each field, scrolls hidden elements (`scroll_into_view_if_needed`), dispatches (`fill` / `select_option` / `check` / `set_input_files` / `press_sequentially`), reads back authoritative DOM values, records timing into `MethodLearner`, and clicks submit.

---

## 5. Related Documents

- [Data Flow](./data-flow.md)
- [Feature-Wise Working](./feature-wise-working.md)
- [Background Processes & Error Flow](./background-processes-and-error-flow.md)
