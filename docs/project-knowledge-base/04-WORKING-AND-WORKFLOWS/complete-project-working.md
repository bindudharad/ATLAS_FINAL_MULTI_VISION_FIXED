# Complete Project Working

**Document Purpose:** Explains how ATLAS AI works internally from start to finish across all four operating modes (Anchored MPF Desktop, Phase 1 Read-Only Left Panel, Universal Attach-First Web DOM, and Remote HTTP Controller).  
**Implementation Status:** `VERIFIED`

---

## 1. The Four Operating Modes of ATLAS AI

ATLAS AI is not a single monolithic script—it supports four distinct execution paths built on shared primitives:

| Mode | Trigger Command | Core Orchestrator | Mutates Target? |
| :--- | :--- | :--- | :---: |
| **1. Anchored Field-Driven Desktop Mode (Primary MPF)** | `python run_mpf_test.py --records N` or `python main.py run --title "MPF"` | `Assistant.run_anchored()` → `AgentLoop._run_record_field_driven()` | Yes (fills right form, submits) |
| **2. Viewport-Driven / Generic Desktop Mode** | `WORKFLOW_FIELD_DRIVEN=0` or fallback when no UIA form detected | `Assistant.run()` → `AgentLoop._run_record()` + `DualPanelScroll` | Yes |
| **3. Phase 1 Read-Only Left-Panel Mode** | `python main.py mpf-read [--title "MPF" \| --simulator]` | `MpfSourceReader.read_window()` → `MpfSourceValidator.validate()` | **No** (strictly read-only) |
| **4. Universal Attach-First Web DOM Mode** | `python main.py run --auto --url ...` or `python run_universal_web.py` | `AttachFirstManager` → `WebTarget.attach_existing()` → `WebFormEngine` | Yes (fills & submits DOM) |
| **5. Local HTTP Remote Control Daemon** | `python main.py serve [--port 19768]` | `CommandServer` → `Controller` → `Assistant` | On command (`POST run`) |

---

## 2. How the Core Agent Pipeline Works Internally

### Step 1: Configuration & Service Composition
When `Assistant(config)` is constructed (`atlas/assistant/assistant.py:81-127`), it instantiates:
- `MemoryStore` (opens SQLite `memory.db`, creates `aliases` & `meta` tables if absent).
- Singleton `EventBus` (`get_event_bus()`).
- `OcrReader` (`PaddleOcrReader`, `TesseractOcrReader`, or `NoopOcrReader`) and `VisionProvider` (`OpenAI`, `Gemini`, `RuleVisionProvider`, or `MockVisionProvider`) wrapped in `SceneAnalyzer(cache_ttl=2.0)`.
- `SourceReader` and `SemanticMapper` seeded with `memory.all_aliases()`.
- `PyAutoGuiDriver` → `HumanMouse` & `HumanKeyboard`, plus `ScreenGrabber`, `ExecutionSandbox`, and global `HotkeyManager` (bound to `ESC`, `Ctrl+S`, `Ctrl+Shift+R`, `Ctrl+Shift+Q`).
- `LLMAdvisor` → `RecoveryPlanner` and `ActionPlanner`.
- `PluginManager`, which discovers `plugins/mpf/plugin.py` (`MpfPlugin`), seeds `125` MPF aliases into `SemanticMapper`, and subscribes to all `EventBus` events.

### Step 2: Target Discovery, Classification & Attachment
- **Desktop direct (`attach_desktop` / `attach_desktop_by_click`):** `WindowAttacher` locates the HWND by title score or `WH_MOUSE_LL` click hook, recovers PID if `pid == 0` via `OpenThread`/`GetProcessIdOfThread`, verifies editable UIA descendants exist, brings the window to front, binds the target HWND onto `PyAutoGuiDriver` and `ScreenGrabber`, attaches `ExecutionSandbox` (starting its focus watchdog), and builds `ActionExecutor` with `ControlEngine` + `CompositeVerifier`.
- **Universal attach-first (`attach_auto`):** `UniversalTargetDetector` merges Win32 visible windows, running browser processes (`psutil`), and live CDP tabs (`127.0.0.1:9222/9229/9230`), classifies each via `ApplicationClassifier`, ranks with weighted scores, and asks `AttachFirstManager` + `RestartPolicy` to attach to the existing window/tab (`Cases A–H`) without launching duplicates.

### Step 3: Observation & Source Extraction
- **Desktop MPF (full loop):** `UiaFieldMapBuilder.build(hwnd)` performs a single flat UIA/Win32 walk splitting left labels (`x < mid_x`), right editable controls (`x >= mid_x`), scroll containers, and the bottom-right upload button, then produces `build_hybrid_mappings`. `RecordBuilder` strips chrome (`is_noise_label`) and builds a `SourceRecord`.
- **Phase 1 standalone (`MpfSourceReader`):** Runs `< 3.2 ms` Win32 `detect_left_panel(hwnd)` to isolate the exact left source HWND and `right_panel_x_boundary`, then executes fastest-first Channel 1 (`WM_GETTEXT` in `~1.7 ms`) → Channel 2 (`EnumChildWindows` statics / UIA) → Channel 3 (cropped cached `PaddleOcrReader` + adaptive left-panel mouse-wheel scrolling + bottom detection + scroll-to-top restoration) → Channel 4 (`visual_fallback`), validating all 38 fields with `MpfSourceValidator`.

### Step 4: Field Queue Construction & Coverage Gate
`build_field_queue(field_map, record)` sorts right-side form controls top-to-bottom / left-to-right, assigns stable cross-scroll identity keys (`hwnd` → `automation_id` → `type+name+ordinal`), collapses 3-part date dropdowns into `DateGroupTarget`, binds source values via hybrid mappings + aliases, and computes `source_coverage_from_queue()`. If coverage `< WORKFLOW_MAPPING_COVERAGE_THRESHOLD` (`0.95`), `AgentLoop` runs mapping recovery (up to `2` attempts) before refusing to submit.

### Step 5: Per-Field Execution, Scrolling & Verification
For each pending source-backed target in `PendingFieldQueue`:
1. If below the right panel viewport (`not navigator.fillable(target, viewport, clearance=8)`), `AgentLoop` scrolls ONLY the right container via `ScrollCapabilityCache` / `PanelScroller` (in `mouse_keyboard_first` mode: left-margin `wheel` at `(left+4, center_y)` so ComboBoxes never hijack scrolling), invalidates UIA/focus caches, and refreshes Win32 rects (`~6 ms`).
2. Waits up to `min(5.0, field_timeout)` for cascading dependent dropdowns (e.g., `Cast -> Sub Cast`) to enable.
3. `ActionExecutor` checks `ExecutionSandbox`, checks `ALREADY_CORRECT` via fast UIA pre-read, and dispatches `CLICK` + `TYPE`/`SELECT`/`CHOOSE_DATE`/`TOGGLE` through `ControlEngine` (using `PyAutoGuiDriver`, `ClipboardEngine`, or `VisualDropdownNavigator`).
4. Post-write, `VerificationEngine` runs `CompositeVerifier` (`UIA → Vision → Target → Clipboard`) and classifies `MATCH`, `MISMATCH`, or `UNKNOWN`:
   - `MATCH` → mark `VERIFIED`, continue.
   - `UNKNOWN` → read-only recovery ladder (refocus textboxes, sleep, padded bbox); **never retries write**.
   - `MISMATCH` → `RecoveryPlanner` (`LLMAdvisor` or `WAIT×3 → CLICK×2 → ANALYZE×2 → STOP`) retries action.

### Step 6: Completeness Pass, Approval, Single-Shot Submit & Next Record
After Pass 1, any retryable failed fields run through a Pass 2 completeness sweep. `AgentLoop` writes `validation_report_N.json`. Only when `queue.blockers()` is empty and `queue.failed == 0` (and optional `_request_upload_approval()` returns `True`) does ATLAS scroll to **Upload Details**, click it **once** (no retry), confirm **Yes** in the modal popup, poll for upload success vs. error tokens, click **Load Another Form**, wait for the new `App No`, export an optional Excel row, and loop.

---

## 3. Related Documents

- [Application Initialization](./application-initialization.md)
- [End-to-End Workflow](./end-to-end-workflow.md)
- [Data Flow](./data-flow.md)
- [Background Processes & Error Flow](./background-processes-and-error-flow.md)
