# Module Architecture

**Document Purpose:** Explains the responsibility, internal structure, and boundaries of every Python package in `atlas/`, domain plugins in `plugins/`, simulators in `tools/`, and scripts in `scripts/`.  
**Implementation Status:** `VERIFIED`

---

## 1. `atlas/` Package Breakdown (13 Subpackages + 5 Top-Level Modules)

| Package / Module | Files | Core Responsibility | Key Classes / Symbols |
| :--- | :---: | :--- | :--- |
| **`atlas/config.py`** | 1 | Typed `.env`/environment configuration loader (`78` settings across `14` dataclasses) | `AppConfig`, `load_config`, `ConfigError` |
| **`atlas/dashboard.py`, `overlay.py`, `hud_placement.py`** | 3 | Capture-excluded Tkinter live telemetry HUDs and non-overlapping corner placement | `Dashboard`, `Overlay`, `compute_overlay_position` |
| **`atlas/diagnostics.py`** | 1 | Read-only window, screenshot, Win32, UIA, scene, and mapping snapshotter | `Diagnostics` |
| **`atlas/core/`** | 5 | FSM (`39` states), thread-safe `EventBus` (`31` events), 7-category logging + PII sanitizer, KPI metrics, `RecordBuilder` | `StateMachine`, `AgentState`, `EventBus`, `EventType`, `setup_logging`, `sanitize_secrets`, `summarize_mpf_record_performance`, `RecordBuilder` |
| **`atlas/assistant/`** | 2 | Main composition facade and localhost JSON HTTP command server (`127.0.0.1:19768`) | `Assistant`, `Controller`, `CommandServer` |
| **`atlas/observe/`** | 5 | COM UIA + Win32 backend (`3,206` lines), window attachment & PID=0 recovery, `WH_MOUSE_LL` click hook, scene watcher, screen state builder | `UiaBackend`, `UiaNode`, `ScrollContainer`, `WindowAttacher`, `MouseClickListener`, `Observer`, `build_screen_state` |
| **`atlas/vision/`** | 7 | Multi-backend screen grabber (`mss`/`ImageGrab`/`PrintWindow`), VLM providers (`OpenAI`/`Gemini`/`Rule`/`Mock`), OCR (`Paddle`/`Tesseract`), OpenCV preprocessing, MD5 scene cache, visual box debugger | `ScreenGrabber`, `WindowCapture`, `SceneAnalyzer`, `OpenAIVisionProvider`, `GeminiVisionProvider`, `RuleVisionProvider`, `PaddleOcrReader`, `SceneRenderer` |
| **`atlas/understanding/`** | 4 | Editable field discovery & deduplication, value-shape validation/repair, generic source reading, and Phase 1 ultra-fast 38-field MPF left-panel reader + 10-point validator | `EditableField`, `discover_fields`, `value_ok`, `repair_value`, `SourceRecord`, `SourceReader`, `LeftPanelSourceExtractor`, `MpfSourceReader`, `MpfSourceValidator` |
| **`atlas/mapping/`** | 2 | Two-pass semantic field mapper (`rapidfuzz` + alias resolver + collision guards) and UIA hybrid field map builder + noise filter | `SemanticMapper`, `AliasResolver`, `DEFAULT_ALIASES`, `UiaFieldMapBuilder`, `is_noise_label`, `pair_source_pairs`, `build_hybrid_mappings` |
| **`atlas/memory/`** | 1 | Thread-safe SQLite persistent alias and metadata store (`memory.db`) | `MemoryStore` |
| **`atlas/reason/`** | 4 | Action planning in visual order, LLM advisor (`OpenAI`/`Gemini`), deterministic + LLM recovery escalation, upload section detection | `ActionPlanner`, `FillPlan`, `LLMAdvisor`, `RecoveryPlanner`, `find_upload_sections` |
| **`atlas/act/`** | 10 | DPI-aware mouse/keyboard/clipboard drivers (incl. locked-desktop `WM_*`), desktop `ControlEngine` + `VisualDropdownNavigator`, `ActionExecutor`, `ExecutionSandbox`, `HotkeyManager`, composite verification | `PyAutoGuiDriver`, `HumanMouse`, `HumanKeyboard`, `ClipboardEngine`, `ControlEngine`, `VisualDropdownNavigator`, `ActionExecutor`, `ExecutionSandbox`, `HotkeyManager`, `CompositeVerifier`, `VerificationEngine` |
| **`atlas/workflow/`** | 5 | Main `AgentLoop` (`3,654` lines), field-driven queue & `DateGroupTarget`, 6-method `PanelScroller`, `DualPanelScroll`, `ViewportModel` (NO SCROLL RULE) | `AgentLoop`, `PendingFieldQueue`, `DateGroupTarget`, `PanelScroller`, `DualPanelScroll`, `ViewportModel` |
| **`atlas/target/`** | 3 | Target abstraction decoupling workflow from desktop (`DesktopTarget`) and web (`WebTarget` + `DomControlEngine`) | `TargetAdapter`, `TargetInfo`, `DesktopTarget`, `WebTarget`, `DomControlEngine` |
| **`atlas/web/`** | 5 | Running browser process discovery, CDP `/json/version` & `/json/list` clients, DOM locator/fingerprint helpers, and `WebFormEngine` | `BrowserDiscovery`, `cdp_available`, `discover_tabs`, `build_locator`, `WebFormEngine` |
| **`atlas/universal/`** | 8 | Universal target models, app classifier, weighted multi-source detector, attach-first decision matrix (Cases A–H), restart policy, in-memory method learner, smart wait, perf report | `UniversalTargetDetector`, `ApplicationClassifier`, `AttachFirstManager`, `RestartPolicy`, `MethodLearner`, `SmartWait`, `UniversalPerformanceReport` |
| **`atlas/plugins/`** | 1 | Dynamic plugin discovery and 6-hook lifecycle manager | `Plugin`, `PluginManager` |

---

## 2. Domain Plugins, Simulators & Automation Tooling

| Directory | Files | Role |
| :--- | :---: | :--- |
| **`plugins/mpf/`** | 5 | MPF v7.3 plugin (`MpfPlugin`), scene splitter & type corrector (`MpfDetector`), record counter (`MpfWorkflow`), and 56-field / 125-alias / 44-AutomationId JSON schema (`field_mapping.json`) |
| **`tools/mpf_simulator/`** | 6 | Full 38-field native `.NET WinForms` MPF v7.3 simulator (`mpf_sim_app.ps1`), synthetic record generator (`27` catalogs), IPC launcher, runner, and profiled desktop benchmark |
| **`tools/mpf_simulator/source_panel/`** | 5 | Phase 1 dedicated 3-mode left-panel simulator (`uia_richtext`, `visual_ocr_only`, `uia_labels`), 100+ synthetic record dataset, launcher, and Phase 1 benchmark |
| **`scripts/`** | 2 | 9-stage PowerShell validation orchestrator (`validate_all.ps1`) and JUnit/benchmark report synthesizer (`generate_validation_reports.py`) |
| **`tests/`** | 66 + 3 web app files | Comprehensive unit, mocked UIA, Playwright/CDP web, live WinForms simulator, stress/fault, and Phase 1 suites (`633` tests) |

---

## 3. Dependency Direction Diagram

```mermaid
flowchart LR
    MAIN["main.py / run_*.py"] --> AST["atlas/assistant"]
    AST --> CORE["atlas/core + config + memory"]
    AST --> PLUG["atlas/plugins + plugins/mpf"]
    AST --> UNI["atlas/universal + atlas/web"]
    AST --> TGT["atlas/target"]
    AST --> WF["atlas/workflow"]
    WF --> ACT["atlas/act"]
    WF --> RSN["atlas/reason"]
    WF --> MAP["atlas/mapping"]
    MAP --> UND["atlas/understanding"]
    UND --> VIS["atlas/vision"]
    UND --> OBS["atlas/observe"]
    ACT --> OBS
    ACT --> VIS
    TGT --> OBS
    TGT --> VIS
```

---

## 4. Related Documents

- [Project Directory Structure](./project-directory-structure.md)
- [File & Folder Reference](../06-IMPLEMENTATION/file-and-folder-reference.md)
- [Module-Wise Working](../04-WORKING-AND-WORKFLOWS/module-wise-working.md)
