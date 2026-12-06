# Module-Wise Working

**Document Purpose:** Concise internal mechanics of each of the 13 `atlas/` subpackages, top-level UI/diagnostic modules, `plugins/mpf/`, and `tools/mpf_simulator/`.  
**Implementation Status:** `VERIFIED`

---

## 1. `atlas/config.py`
Loads `.env` at import time (`load_dotenv()`). Every setting in the 14 dataclasses (`AppConfig`, `VisionConfig`, `ReasoningConfig`, `OcrConfig`, `MouseConfig`, `TypingConfig`, `ObserveConfig`, `WorkflowConfig`, `OverlayConfig`, `ControllerConfig`, `MemoryConfig`, `LogConfig`, `PluginsConfig`, `UniversalConfig`) uses lazy `default_factory` wrappers (`_f`, `_fi`, `_ff`, `_fb`, `_fclamp`, `_fi_list`) evaluated on `load_config()`. Raises `ConfigError` on invalid types or out-of-range bounds. `AppConfig.__post_init__` eagerly creates `screenshots/` and `logs/`.

## 2. `atlas/core/`
- **`states.py`:** Enforces a 39-state `StateMachine` with 4 aliases (`BUILDING_TREE`, `READING_RECORD`, `MAPPING_FIELDS`, `WAITING_NEXT_RECORD`), universal interrupt transitions to `{PAUSED, STOPPED}`, resume memory (`_resume_state`), and `InvalidTransitionError`.
- **`events.py`:** Singleton `EventBus` (`get_event_bus()`) protected by `RLock`, holding a 500-event ring history across 31 `EventType`s. Listener exceptions are logged and isolated so one faulty subscriber cannot crash the loop.
- **`logging.py`:** Configures Loguru UTF-8 console output plus 9 rotating sinks (`atlas_YYYY-MM-DD.log`, `errors.log`, and 7 category logs: `actions`, `ocr`, `uia`, `timings`, `focus`, `verification`, `watchdog`). Exposes `sanitize_secrets()` for regex PII/token redaction.
- **`metrics.py`:** `Timer` (`perf_counter`), `timed()` context manager, `StageMetrics`, and `summarize_mpf_record_performance()` computing per-kind averages (`text`, `dropdown`, `dob`), section totals, verification success rate, and OCR/UIA counters.
- **`record_builder.py`:** Deduplicates raw `(label, value)` pairs, filters `is_noise_label`, computes `missing_required` against declared schema, and writes `debug/no_record.json` when no usable source data exists.

## 3. `atlas/assistant/`
- **`assistant.py`:** Central composition root (`1,275` lines). Instantiates all components, manages desktop/web/auto attachment, injects callbacks into `ControlEngine` and `CompositeVerifier`, runs anchored (`run_anchored`) or direct (`run`) loops, handles MPF modal buttons (`_click_mpf_dialog_button`), and ensures orderly teardown in `close()`.
- **`controller.py`:** Exposes 11 JSON commands (`status`, `attach`, `detach`, `run`, `stop`, `pause`, `resume`, `aliases`, `learn_alias`, `config`, `close`) via `CommandServer` (`ThreadingHTTPServer` on `127.0.0.1:19768`).

## 4. `atlas/observe/`
- **`uia.py` (`3,206` lines):** Process singleton `UiaBackend.instance()` combining COM UIA (`pywinauto` + `comtypes`) and native 64-bit safe Win32 messages (`SendMessageW`, `CB_GETCOUNT/GETLBTEXT/SETCURSEL`, `GetComboBoxInfo`, `LB_GETTOPINDEX`, `WM_GETTEXT`, `BM_CLICK`). Maintains TTL caches for scroll containers (`3 s`), dropdown options (`600 s`), value nodes, and Win32 snapshots (`refresh_win32_nodes` runs in `~6 ms`). Includes `discover_overflow_containers()` for Chromium/Electron apps lacking `ScrollPattern`.
- **`window.py`:** `WindowAttacher` locates targets via foreground, title scoring, handle, or `WH_MOUSE_LL` click hook; verifies editable UIA trees; recovers `pid=0` wrappers via `OpenThread(0x0800)` + `GetProcessIdOfThread`; restores/focuses windows via `SW_RESTORE` + synthetic `Alt` tap + `AttachThreadInput`.
- **`click_hook.py`:** Daemon thread `atlas-click-hook` running a `WH_MOUSE_LL` Win32 message pump that pushes `(x, y)` click events to `queue.Queue` without touching COM.
- **`watcher.py` & `screen_state.py`:** Background `Observer` thread polling `WindowSceneSource` and `build_screen_state()` producing real-time dashboard dictionaries.

## 5. `atlas/vision/`
- **`capture.py`:** `ScreenGrabber` tries `mss` → `PIL.ImageGrab` (after 2 failures in 30 s) → DPI-scaled Win32 `PrintWindow` (with `ComboLBox` popup compositing) on black frames. `WindowGeometry` filters system/shell windows (`Progman`, `WorkerW`, `dwm.exe`, etc.) and scores title matches.
- **`preprocess.py`:** Deterministic OpenCV pipeline (`to_gray`, `fastNlMeansDenoising`, `CLAHE`, `Canny` + `HoughLinesP` deskew).
- **`ocr.py`:** Process-cached `create_ocr_reader()` returning `PaddleOcrReader` (v2/v3 + ONNX Runtime fallback), `TesseractOcrReader`, or `NoopOcrReader`.
- **`providers.py` & `scene.py`:** `OpenAIVisionProvider`, `GeminiVisionProvider`, offline `RuleVisionProvider` (OpenCV contours + OCR), `MockVisionProvider`, wrapped in `SceneAnalyzer` with 8×-strided MD5 caching (`TTL=2.0 s`).
- **`debug.py`:** `SceneRenderer` annotates screenshots with color-coded bounding boxes (`BLUE` current, `YELLOW` next, `GREEN` editable, `PURPLE` button, `RED` low-confidence).

## 6. `atlas/understanding/` & `atlas/mapping/`
- **`fields.py` & `value_shape.py`:** Deduplicates (`IoU > 0.85`) and sorts editable controls; validates (`value_ok`) and repairs (`repair_value`) pincodes, phones, ISO dates, and numeric strings.
- **`source.py` & `mpf_source_reader.py`:** Generic VLM/multi-viewport source readers plus the Phase 1 4-tier `MpfSourceReader` (`WM_GETTEXT` → Win32 statics/UIA → cached scrolled PaddleOCR → visual fallback) and 10-point `MpfSourceValidator`.
- **`mapper.py` & `uia_map.py`:** `SemanticMapper` (2-pass exact/alias + `rapidfuzz` with known-concept collision and `0.05` gap guards), `UiaFieldMapBuilder` (single-walk split + `build_hybrid_mappings`), and `is_noise_label()` chrome filter.

## 7. `atlas/reason/`
- **`planner.py`:** Orders mappings by `(top, left)`, drops `< 0.85` confidence, repairs text values, emits `CLICK`/`CLEAR`/`TYPE`/`SELECT`/`TOGGLE`/`CHOOSE_DATE`/`UPLOAD_FILE` + `VERIFY` + trailing submit.
- **`provider.py` & `recovery.py`:** Optional `OpenAILLMProvider`/`GeminiLLMProvider` via `LLMAdvisor`, feeding `RecoveryPlanner` with deterministic escalation (`WAIT×3 → CLICK×2 → ANALYZE×2 → STOP`).
- **`sections.py`:** Detects collapsed upload/attachment headers (`18` upload tokens + `8` expand hints).

## 8. `atlas/act/`
- **`mouse.py`, `keyboard.py`, `clipboard.py`:** `ensure_dpi_aware()`, `WindowCoordinateMapper`, `PyAutoGuiDriver` (interactive `pyautogui` + locked-desktop Win32 `WM_*` dispatch), `HumanMouse` (fast or cubic bezier), `HumanKeyboard`, sentinel-guarded `ClipboardEngine`.
- **`controls.py`:** Desktop `ControlEngine` (supports `mouse_keyboard_first=True` disabling direct UIA write callbacks), `VisualDropdownNavigator` (downward/upward OCR wheel scrolling), `SENSITIVE_DROPDOWN_TOKENS` guard, leap-day-safe `choose_date`.
- **`executor.py`, `verify.py`, `verification.py`:** Coordinates sandbox checks, live bbox refresh, off-viewport scrolling, `ALREADY_CORRECT` pre-check, 4-strategy `CompositeVerifier`, and `VerificationEngine` (`MATCH`/`MISMATCH`/`UNKNOWN`).
- **`sandbox.py` & `hotkeys.py`:** `ExecutionSandbox` (click/keyboard confinement + daemon focus watchdog) and `HotkeyManager` (system-wide `ESC`, `Ctrl+S`, `Ctrl+Shift+R`, `Ctrl+Shift+Q`).

## 9. `atlas/workflow/`
- **`loop.py` (`3,654` lines):** Drives both field-driven (`_run_record_field_driven`) and viewport-driven (`_run_record`) loops, mapping recovery, upload approval, modal confirmation, stuck-record detection, Excel export, state-budget watchdog, and session artifact dumps.
- **`field_engine.py`:** `PendingFieldQueue`, `DateGroupTarget`, `ScrollCapabilityCache`, `TargetNavigator`, `ProgressGuard`, `PerfTracker`.
- **`scroller.py`, `scroll.py`, `viewport.py`:** 6-method `PanelScroller`, `ChromeDomScroller`, `DualPanelScroll`, and `ViewportModel` (NO SCROLL RULE).

## 10. `atlas/target/`, `atlas/web/`, `atlas/universal/`, `atlas/memory/`, `atlas/plugins/`
- **`target/`:** `DesktopTarget` and `WebTarget` + `DomControlEngine` (`_INSPECT_JS` + Playwright locators).
- **`web/`:** `BrowserDiscovery` (`psutil`), `cdp.py` (`/json/version`), `tabs.py` (`/json/list`), `fields.py` (CSS locator & fingerprint JS), `form_engine.py` (`WebFormEngine`).
- **`universal/`:** `ApplicationClassifier`, weighted `UniversalTargetDetector`, `AttachFirstManager` (Cases A–H), `RestartPolicy`, in-memory `MethodLearner`, `SmartWait`, `UniversalPerformanceReport`.
- **`memory/`:** SQLite `MemoryStore` (`aliases`, `meta`).
- **`plugins/` & `plugins/mpf/`:** Dynamic `PluginManager` loading `MpfPlugin` (`MpfDetector`, `MpfWorkflow`, `field_mapping.json`).

---

## 11. Related Documents

- [Feature-Wise Working](./feature-wise-working.md)
- [File & Folder Reference](../06-IMPLEMENTATION/file-and-folder-reference.md)
