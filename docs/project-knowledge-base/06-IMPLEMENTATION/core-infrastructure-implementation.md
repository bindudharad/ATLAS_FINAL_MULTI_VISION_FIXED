# Core Infrastructure Implementation

**Document Purpose:** Technical reference for ATLAS AI's foundational modules: `atlas/core/` (`states.py`, `events.py`, `logging.py`, `metrics.py`, `record_builder.py`), `atlas/config.py`, `atlas/diagnostics.py`, and `atlas/assistant/`.  
**Implementation Status:** `VERIFIED`

---

## 1. Configuration Subsystem (`atlas/config.py`)

- Calls `load_dotenv()` on module import (`L19`).
- Groups **78 environment variables** across **14 dataclasses** inside `AppConfig`: `VisionConfig`, `ReasoningConfig`, `OcrConfig`, `MouseConfig`, `TypingConfig`, `ObserveConfig`, `WorkflowConfig`, `OverlayConfig`, `ControllerConfig`, `MemoryConfig`, `LogConfig`, `PluginsConfig`, `UniversalConfig`, plus top-level `debug` (`DEBUG_MODE`).
- Uses `default_factory` wrappers (`_f`, `_fi`, `_ff`, `_fb`, `_fclamp`, `_fi_list`) so overrides to `os.environ` take effect on every `load_config()` call rather than freezing at import time.
- Raises `ConfigError` on parse/range failures; creates `screenshots/` and `logs/` directories in `AppConfig.__post_init__`.

---

## 2. State Machine (`atlas/core/states.py`)

- **39 `AgentState` enum values** covering attachment, anchored start capture, UI tree build, record extraction, field mapping/recovery, viewport observation, planning, typing/clicking/scrolling/uploading, verification, submit/reset/reobserve/next-record lifecycle, and terminal/interrupt states.
- **4 normalized aliases:** `BUILDING_TREE → BUILD_UI_TREE`, `READING_RECORD → RECORD_EXTRACTION`, `MAPPING_FIELDS → FIELD_MAPPING`, `WAITING_NEXT_RECORD → WAITING`.
- **Interrupt & Resume Semantics:** `PAUSED` and `STOPPED` are allowed from any state (`_INTERRUPT_STATES`); transitioning to `PAUSED` saves `_resume_state`, which `resume()` restores (defaulting to `WATCHING`). `STOPPED` has no valid outgoing transitions until `reset()` or `force()`.

---

## 3. Event Bus (`atlas/core/events.py`)

- **31 `EventType` values** spanning lifecycle, observation, understanding, reasoning, execution, workflow, upload, and diagnostics.
- Immutable `Event(type, data, timestamp)` published through thread-safe singleton `EventBus` (`get_event_bus()`, `RLock`, bounded history of `500` events).
- Supports per-type (`subscribe`) and global (`subscribe_all`) listeners; catches and logs subscriber exceptions so UI or plugin errors never halt the workflow.

---

## 4. Logging & Secret Sanitization (`atlas/core/logging.py`)

- `setup_logging(level, folder, capture_stdout=True)`:
  - Reconfigures Windows stdout to UTF-8 (`_prepare_console_utf8`).
  - Creates rotating `10 MB` / `30 days` Loguru sinks:
    - `logs/atlas_{YYYY-MM-DD}.log` (`DEBUG`)
    - `logs/errors.log` (`ERROR`/`CRITICAL`)
    - 7 category logs (`DEBUG`): `actions.log`, `ocr.log`, `uia.log`, `timings.log`, `focus.log`, `verification.log`, `watchdog.log`.
- `sanitize_secrets(text)` (`L129-L145`): Regex redaction for `Bearer` tokens, `sk-*` API keys, `api_key/token/password/secret=...` pairs, email addresses, Indian PAN (`[A-Z]{5}\d{4}[A-Z]`), and 12-digit Aadhaar-like numbers.

---

## 5. Metrics & Record Builder (`atlas/core/metrics.py`, `record_builder.py`)

- **`metrics.py`:** `Timer` (`perf_counter`), `timed()` context manager (logs to `timing_logger`), `StageMetrics`, and `summarize_mpf_record_performance()` producing exact KPIs (`avg_text_field_s`, `avg_dropdown_s`, `avg_dob_s`, `section_totals_s`, `total_record_s`, `verification_success_rate`, `failed_fields`, `ocr_operations`, `uia_scans`).
- **`record_builder.py`:** Cleans trailing colons, deduplicates labels, filters `is_noise_label`, detects missing required fields against `plugins/mpf/field_mapping.json`, and writes `debug/no_record.json` on failure.

---

## 6. Assistant Facade, Controller & Diagnostics (`atlas/assistant/`, `atlas/diagnostics.py`)

- **`Assistant` (`atlas/assistant/assistant.py`):** Context manager wiring all components, desktop/web/auto attachment, anchored start capture (`_is_valid_anchor` accepts only `Edit`/`ComboBox`/`Calendar`/`Spinner` `<= 70%` of client dimensions), executor/verifier assembly, MPF modal button clicking, and teardown.
- **`Controller` & `CommandServer` (`atlas/assistant/controller.py`):** Local `ThreadingHTTPServer` (`127.0.0.1:19768`) dispatching 11 JSON commands.
- **`Diagnostics` (`atlas/diagnostics.py`):** Strictly read-only diagnostic snapshotter outputting `screen.png`, `window.png`, `ui_tree.json`, `uia/*`, `scene.json`, `controls.json`, `mapping.json`, and `summary.json` into `debug/mpf/diag-YYYYMMDD-HHMMSS/`.

---

## 7. Related Documents

- [Configuration Reference](../12-REFERENCE-AND-APPENDICES/configuration-reference.md)
- [Background Processes & Error Flow](../04-WORKING-AND-WORKFLOWS/background-processes-and-error-flow.md)
- [Maintenance, Logging & Monitoring](../11-MAINTENANCE-AND-OPERATIONS/maintenance-logging-and-monitoring.md)
