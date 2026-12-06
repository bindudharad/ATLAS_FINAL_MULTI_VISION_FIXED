# File and Folder Reference

**Document Purpose:** Master developer lookup table mapping every tracked Python/PowerShell/JSON/HTML source file in the repository to its purpose, key classes/functions, primary dependencies, and callers.  
**Implementation Status:** `VERIFIED`

---

## 1. Root Entry Points & Utility Scripts

| File | Purpose | Key Symbols | Main Callers / Usage |
| :--- | :--- | :--- | :--- |
| `main.py` | Main CLI (`run`, `serve`, `doctor`, `version`, `diagnose`, `mpf-read`) | `_build_parser`, `cmd_run`, `cmd_serve`, `cmd_doctor`, `cmd_diagnose`, `cmd_mpf_read` | End users, scripts |
| `run_mpf_test.py` | Dedicated MPF desktop test runner (Dashboard on by default) | `_build_parser`, `signal_handler`, `main` | Operators, QA |
| `run_universal_web.py` | Standalone CDP attach-existing WebFormEngine benchmark | `_load_server`, `_generic_record`, `_react_record`, `main` | QA, web benchmarks |
| `diagnose_mpf_attach.py` | Attach-chain & PID=0 recovery diagnostic CLI | `_all_windows`, `_self_test`, `main` | Troubleshooting |
| `package_zip.py` | Release archive packager (`ATLAS-AI-MPF-v1.4.0.zip`) | `iter_files`, `main` | Packaging |
| `conftest.py` | Pytest `sys.path` bootstrap | — | `pytest` |
| `probe_scroll.py` / `probe_scroll2.py` | Live UIA scroll pattern probe utilities | `main`, `field_rect` | Dev diagnostics |
| `run_test_with_click.py` | Subprocess wrapper injecting timed anchor click `(1100, 338)` | — | Dev helper |
| `scratch_walk.py` | Offline `debug/mpf/uia/tree.json` ancestor inspector | `r2d`, `index`, `find` | Dev debugging |
| `_analyze_video.py` / `_analyze_video2.py` | OpenCV + OCR screen-recording analyzers | — | Video ground-truth analysis |

---

## 2. Core `atlas/` Package Files

| File | Purpose | Key Classes / Functions | Used By |
| :--- | :--- | :--- | :--- |
| `atlas/__init__.py` | Package version & branding | `__version__` (`1.4.0`), `APP_NAME`, `APP_TITLE` | `main.py`, `package_zip.py` |
| `atlas/config.py` | Typed `.env` config (`78` vars / `14` classes) | `AppConfig`, `load_config`, `ConfigError` | All subsystems |
| `atlas/dashboard.py` | Full Tkinter telemetry HUD + buttons | `Dashboard`, `_exclude_from_capture` | `main.py`, `run_mpf_test.py` |
| `atlas/overlay.py` | Minimal floating status pill | `Overlay`, `_exclude_from_capture` | Optional HUD |
| `atlas/hud_placement.py` | Non-overlapping corner picker | `compute_overlay_position` | `Dashboard` |
| `atlas/diagnostics.py` | Read-only diagnostic bundle capture | `Diagnostics` | `main.py diagnose`, `run_mpf_test.py --diagnose` |
| `atlas/core/states.py` | 39-state agent FSM | `AgentState`, `StateMachine`, `InvalidTransitionError` | `AgentLoop`, `Assistant` |
| `atlas/core/events.py` | Thread-safe pub/sub event bus (`31` types) | `EventType`, `Event`, `EventBus`, `get_event_bus` | Entire runtime |
| `atlas/core/logging.py` | 9-sink rotating Loguru setup + PII redactor | `setup_logging`, `sanitize_secrets`, 7 category loggers | All modules |
| `atlas/core/metrics.py` | Timing & MPF KPI aggregation | `Timer`, `timed`, `StageMetrics`, `summarize_mpf_record_performance` | `AgentLoop`, benchmarks |
| `atlas/core/record_builder.py` | Noise-filtered `SourceRecord` builder | `RecordBuilder`, `RecordBuildResult` | `Assistant`, `AgentLoop` |
| `atlas/assistant/assistant.py` | Main composition facade (`1,275` lines) | `Assistant` | `main.py`, `run_mpf_test.py`, `Controller` |
| `atlas/assistant/controller.py` | Local HTTP JSON command server (`:19768`) | `Controller`, `CommandServer`, `_Handler` | `main.py serve` |
| `atlas/memory/store.py` | SQLite persistent alias & meta store | `MemoryStore` | `Assistant`, `Controller` |
| `atlas/plugins/manager.py` | Dynamic plugin discovery & 6-hook runner | `Plugin`, `PluginManager` | `Assistant`, `AgentLoop`, `PanelScroller` |
| `atlas/act/models.py` | Action & result dataclasses (`24` action types) | `ActionType`, `Action`, `ActionResult`, `VERIFYABLE_ACTIONS` | `ActionPlanner`, `ActionExecutor` |
| `atlas/act/mouse.py` | DPI-aware mouse/keyboard/Win32 `WM_*` driver | `ensure_dpi_aware`, `WindowCoordinateMapper`, `PyAutoGuiDriver`, `HumanMouse` | `Assistant`, `ControlEngine`, `MpfSourceReader` |
| `atlas/act/keyboard.py` | Human typing & keystroke helpers | `HumanKeyboard` | `ControlEngine` |
| `atlas/act/clipboard.py` | Sentinel-guarded clipboard read/paste | `ClipboardEngine` | `ControlEngine`, `ClipboardVerifier` |
| `atlas/act/controls.py` | Desktop `ControlEngine` + visual OCR dropdowns | `ControlInterface`, `ControlEngine`, `VisualDropdownNavigator`, `SENSITIVE_DROPDOWN_TOKENS` | `ActionExecutor`, `Assistant` |
| `atlas/act/executor.py` | Action dispatch, verification & recovery loop | `ActionExecutor` | `AgentLoop` |
| `atlas/act/verify.py` | 4 concrete verifiers + normalization helpers | `UiaValueVerifier`, `TargetFieldVerifier`, `ClipboardVerifier`, `VisionVerifier`, `CompositeVerifier`, `dates_match` | `VerificationEngine`, `Assistant` |
| `atlas/act/verification.py` | `MATCH`/`MISMATCH`/`UNKNOWN` classifier & read recovery | `VerificationStatus`, `VerificationResult`, `VerificationEngine` | `ActionExecutor` |
| `atlas/act/sandbox.py` | Click/keyboard target confinement & focus watchdog | `ExecutionSandbox`, `SandboxState`, `SandboxConfig`, `TargetInfo` | `Assistant`, `ActionExecutor`, `AgentLoop` |
| `atlas/act/hotkeys.py` | System-wide Win32 `RegisterHotKey` daemon | `HotkeyManager` | `Assistant` |
| `atlas/observe/uia.py` | COM UIA + Win32 singleton backend (`3,206` lines) | `UiaBackend`, `UiaNode`, `ScrollContainer`, `discover_overflow_containers` | `Assistant`, `UiaFieldMapBuilder`, `AgentLoop`, `MpfSourceReader` |
| `atlas/observe/window.py` | Desktop window discovery, attach & PID=0 recovery | `WindowAttacher`, `WindowTarget`, `AttachError` | `DesktopTarget`, `diagnose_mpf_attach.py` |
| `atlas/observe/click_hook.py` | Low-level `WH_MOUSE_LL` click hook thread | `MouseClickListener` | `WindowAttacher`, `Assistant.run_anchored` |
| `atlas/observe/watcher.py` | Background scene polling thread | `Observer`, `Observation` | Optional watcher callers |
| `atlas/observe/screen_state.py` | Dashboard state snapshot builder | `build_screen_state` | `AgentLoop` |
| `atlas/vision/models.py` | Vision data models (`26` `ElementType`s) | `ElementType`, `BBox`, `OcrText`, `ScreenElement`, `Section`, `SceneDescription` | Vision, Understanding, Mapping, Planning |
| `atlas/vision/capture.py` | `mss`/`ImageGrab`/`PrintWindow` grabber & window geom | `ScreenGrabber`, `WindowGeometry`, `WindowCapture`, `ClientArea` | `DesktopTarget`, `MpfSourceReader`, `Assistant` |
| `atlas/vision/preprocess.py` | OpenCV gray/denoise/CLAHE/HoughLinesP deskew | `to_gray`, `denoise`, `enhance_contrast`, `deskew`, `preprocess` | `OcrReader` |
| `atlas/vision/ocr.py` | Process-cached PaddleOCR & Tesseract wrappers | `OcrReader`, `PaddleOcrReader`, `TesseractOcrReader`, `NoopOcrReader`, `create_ocr_reader` | `RuleVisionProvider`, `MpfSourceReader`, `Assistant` |
| `atlas/vision/providers.py` | OpenAI, Gemini, Rule OpenCV & Mock vision providers | `VisionProvider`, `OpenAIVisionProvider`, `GeminiVisionProvider`, `RuleVisionProvider`, `MockVisionProvider` | `SceneAnalyzer`, `Assistant` |
| `atlas/vision/scene.py` | MD5-cached scene orchestrator (`TTL=2.0 s`) | `SceneAnalyzer`, `SceneAnalysis`, `WindowSceneSource` | `DesktopTarget`, `WebTarget` |
| `atlas/vision/debug.py` | Color-coded bounding-box screenshot renderer | `SceneRenderer` | `AgentLoop`, debug dumps |
| `atlas/understanding/fields.py` | Editable field discovery, `IoU > 0.85` dedupe, ordering | `EditableField`, `discover_fields`, `dedupe`, `order_fields` | `AgentLoop`, `WebFormEngine` |
| `atlas/understanding/value_shape.py` | Value-kind checks & text value repair | `label_kind`, `value_kind`, `value_ok`, `repair_value` | `SemanticMapper`, `ActionPlanner`, `field_engine` |
| `atlas/understanding/source.py` | 38-field MPF schema, `SourceRecord`, multi-viewport reader | `MPF_SECTION_SCHEMA`, `SourceRecord`, `LeftPanelSourceExtractor`, `SourceReader` | `AgentLoop`, `MpfSourceReader` |
| `atlas/understanding/mpf_source_reader.py` | Phase 1 4-tier left-panel engine & 10-point validator | `MpfSourceReader`, `MpfSourceValidator`, `SourceFieldStatus`, `ExtractedField` | `main.py mpf-read`, Phase 1 tests/benchmark |
| `atlas/mapping/mapper.py` | Two-pass semantic mapper & alias resolver (`123` defaults) | `SemanticMapper`, `AliasResolver`, `DEFAULT_ALIASES`, `MappingResult` | `Assistant`, `AgentLoop`, `WebFormEngine` |
| `atlas/mapping/uia_map.py` | UIA field map builder, hybrid mapping & chrome noise filter | `UiaFieldMapBuilder`, `UiaFieldMap`, `is_noise_label`, `pair_source_pairs`, `build_hybrid_mappings` | `Assistant`, `AgentLoop`, `MpfSourceReader` |
| `atlas/reason/provider.py` | OpenAI & Gemini LLM providers + `LLMAdvisor` | `LLMProvider`, `OpenAILLMProvider`, `GeminiLLMProvider`, `LLMAdvisor` | `RecoveryPlanner`, `Assistant` |
| `atlas/reason/planner.py` | Visual-order action planner (`min_confidence=0.85`) | `ActionPlanner`, `FillPlan` | `AgentLoop` |
| `atlas/reason/recovery.py` | LLM + deterministic recovery escalation ladder | `RecoveryPlanner`, `RecoveryDecision` | `ActionExecutor` |
| `atlas/reason/sections.py` | Collapsed upload/attachment section detector | `find_upload_sections`, `is_expandable_section` | `DualPanelScroll`, `AgentLoop` |
| `atlas/workflow/loop.py` | Main field-driven & viewport-driven orchestrator (`3,654` lines) | `AgentLoop`, `RecordResult`, `WorkflowSummary` | `Assistant` |
| `atlas/workflow/field_engine.py` | Queue, `DateGroupTarget`, navigator & scroll cache | `PendingFieldQueue`, `DateGroupTarget`, `TargetNavigator`, `ScrollCapabilityCache` | `AgentLoop` |
| `atlas/workflow/scroller.py` | 6-method `PanelScroller` & `ChromeDomScroller` | `PanelScroller`, `ChromeDomScroller`, `ScrollSession`, `pick_left_right_containers` | `AgentLoop`, `Assistant` |
| `atlas/workflow/scroll.py` | Split-panel reveal scrolling state tracker | `DualPanelScroll`, `PanelScrollState` | `AgentLoop` |
| `atlas/workflow/viewport.py` | Authoritative NO SCROLL RULE evaluator | `ViewportModel`, `visible_fields` | `AgentLoop` |
| `atlas/target/base.py` | Abstract target adapter interface | `TargetAdapter`, `TargetInfo` | `DesktopTarget`, `WebTarget`, `Assistant` |
| `atlas/target/desktop.py` | Windows desktop target adapter | `DesktopTarget` | `Assistant` |
| `atlas/target/web.py` | Playwright/CDP web target & `DomControlEngine` | `WebTarget`, `DomControlEngine`, `ExistingTabNotFound` | `Assistant`, `run_universal_web.py` |
| `atlas/web/browser_discovery.py` | Running browser process & CDP flag scanner | `BrowserDiscovery`, `BrowserProcess`, `parse_cdp_port` | `tabs.py`, `detector.py` |
| `atlas/web/cdp.py` | CDP `/json/version` HTTP probe | `cdp_endpoint`, `cdp_version`, `cdp_available` | `tabs.py`, `detector.py` |
| `atlas/web/tabs.py` | CDP `/json/list` open tab enumerator | `BrowserTab`, `parse_tab_list`, `discover_tabs` | `UniversalTargetDetector` |
| `atlas/web/fields.py` | DOM locator builder, fingerprint JS & method ranking | `build_locator`, `field_fingerprint_js`, `rank_methods_for` | `WebFormEngine` |
| `atlas/web/form_engine.py` | High-speed semantic DOM form discovery/fill/verify engine | `WebFormEngine`, `WebForm`, `WebFieldDescriptor`, `FillResult` | `run_universal_web.py`, web tests |
| `atlas/universal/models.py` | Universal target/session/lock enums & dataclasses | `TargetEnvironment`, `AttachmentMode`, `Capability`, `CandidateTarget`, `TargetSession` | All `atlas/universal/` modules |
| `atlas/universal/classifier.py` | App & browser environment classifier | `ApplicationClassifier` | `UniversalTargetDetector` |
| `atlas/universal/detector.py` | Weighted multi-source candidate discovery & ranking | `UniversalTargetDetector`, `RankingPreferences`, `Win32Accessor`, `ProcessAccessor` | `AttachFirstManager` |
| `atlas/universal/restart_policy.py` | Strict no-relaunch policy & health classifier | `RestartPolicy`, `RestartMode` | `AttachFirstManager`, `Assistant` |
| `atlas/universal/attach.py` | Attach-first decision engine (Cases A–H) | `AttachFirstManager`, `AttachDecision`, `AttachFirstError` | `Assistant.attach_auto` |
| `atlas/universal/learning.py` | In-memory per-field method timing & ranking learner | `MethodLearner`, `MethodProfile`, `MethodStats` | `WebFormEngine` |
| `atlas/universal/smart_wait.py` | Exponential-backoff condition waiter & predicates | `SmartWait`, `WaitTimeout` | `WebFormEngine` |
| `atlas/universal/performance.py` | JSON performance report enforcing `launch_count == 0` | `UniversalPerformanceReport` | `run_universal_web.py` |

---

## 3. Plugins, Simulators & Validation Scripts

| File | Purpose | Key Symbols |
| :--- | :--- | :--- |
| `plugins/mpf/plugin.py` | MPF v7.3 plugin entry point | `MpfPlugin`, `register_plugin` |
| `plugins/mpf/mpf_detector.py` | MPF scene splitter & widget type upgrader | `MpfDetector`, `load_field_mapping` |
| `plugins/mpf/mpf_workflow.py` | MPF upload/failure counter | `MpfWorkflow` |
| `plugins/mpf/field_mapping.json` | 6 keywords, 56 fields, 125 aliases, 44 AutomationIds | Declarative JSON |
| `tools/mpf_simulator/mpf_sim_app.ps1` | Full 38-field WinForms simulator with faults & telemetry | STA WinForms app |
| `tools/mpf_simulator/synthetic_records.py` | 38-field specs, 27 catalogs, batch & 7 difficult cases | `MPF_CATALOGS`, `generate_batch`, `generate_difficult_records` |
| `tools/mpf_simulator/launcher.py` / `runner.py` / `benchmark.py` | Simulator IPC launcher, E2E runner, desktop benchmark | `MpfSimulator`, `run_atlas_on_simulator`, `run_benchmark_suite` |
| `tools/mpf_simulator/source_panel/*` | Phase 1 3-mode left-panel simulator (`100+` dataset + benchmark) | `SourcePanelSimulator`, `generate_phase1_dataset`, `benchmark_phase1.py` |
| `scripts/validate_all.ps1` | 9-stage autonomous validation & benchmark suite | `Run-Stage` |
| `scripts/generate_validation_reports.py` | JUnit XML & benchmark report consolidator | `parse_junit`, `main` |

---

## 4. Related Documents

- [Project Directory Structure](../03-SYSTEM-ARCHITECTURE/project-directory-structure.md)
- [Unit & Integration Testing](../09-TESTING-AND-QUALITY/unit-and-integration-testing.md)
