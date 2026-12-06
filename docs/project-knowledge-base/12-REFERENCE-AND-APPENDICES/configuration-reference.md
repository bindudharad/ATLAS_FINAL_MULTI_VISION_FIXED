# Configuration Reference (All 78 Environment Variables)

**Document Purpose:** Complete, line-verified reference for every environment variable loaded by `atlas/config.py` (`14` dataclasses, `78` fields).  
**Implementation Status:** `VERIFIED` (exact names, types, bounds, and defaults verified directly from `atlas/config.py`)

---

## 1. Global, Vision, Reasoning & OCR Settings

| Section | Dataclass Field | Environment Variable | Type / Bounds | Default | Effect |
| :--- | :--- | :--- | :--- | :---: | :--- |
| Top-level | `debug` | `DEBUG_MODE` | `bool` | `False` | Global debug flag |
| `vision` | `provider` | `VISION_PROVIDER` | `str` | `"auto"` | `auto`, `openai`, `gemini`, `local`, `mock` |
| `vision` | `model` | `VISION_MODEL` | `str` | `""` | VLM model name (`gpt-4o-mini` / `gemini-2.0-flash` fallback) |
| `vision` | `api_key` | `VISION_API_KEY` | `str` | `""` | VLM API key (keep empty for offline mode) |
| `vision` | `api_base` | `VISION_API_BASE` | `str` | `""` | Custom OpenAI-compatible or Gemini base URL |
| `vision` | `timeout` | `VISION_TIMEOUT` | `float` `[1, 600]` | `60.0` | HTTP request timeout (s) |
| `vision` | `confidence_threshold` | `VISION_CONFIDENCE_THRESHOLD` | `float` `[0, 1]` | `0.4` | Minimum VLM element confidence |
| `reasoning` | `provider` | `REASONING_PROVIDER` | `str` | `"auto"` | `auto`, `openai`, `gemini` |
| `reasoning` | `model` | `REASONING_MODEL` | `str` | `""` | LLM model name |
| `reasoning` | `api_key` | `REASONING_API_KEY` | `str` | `""` | LLM API key (empty disables LLM advisor) |
| `reasoning` | `api_base` | `REASONING_API_BASE` | `str` | `""` | Custom LLM base URL |
| `reasoning` | `timeout` | `REASONING_TIMEOUT` | `float` `[1, 600]` | `60.0` | HTTP request timeout (s) |
| `reasoning` | `confidence_threshold` | `REASONING_CONFIDENCE_THRESHOLD` | `float` `[0, 1]` | `0.5` | Advisor confidence threshold |
| `ocr` | `engine` | `OCR_ENGINE` | `str` | `"paddle"` | `paddle`, `tesseract`, `none` |
| `ocr` | `lang` | `OCR_LANG` | `str` | `"en"` | OCR language code |
| `ocr` | `confidence_threshold` | `OCR_CONFIDENCE_THRESHOLD` | `float` `[0, 1]` | `0.4` | Minimum OCR line confidence |
| `ocr` | `preprocess` | `OCR_PREPROCESS` | `bool` | `True` | Enable OpenCV preprocessing in `OcrReader` |

---

## 2. Mouse, Typing & Observation Settings

| Section | Dataclass Field | Environment Variable | Type / Bounds | Default | Effect |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `mouse` | `bezier_steps` | `MOUSE_BEZIER_STEPS` | `int` | `35` | Bezier curve points when `fast_mode=False` |
| `mouse` | `speed` | `MOUSE_SPEED` | `float` | `0.35` | Movement speed factor |
| `mouse` | `min_delay` | `MOUSE_MIN_DELAY` | `float` | `0.05` | Min move delay (s) |
| `mouse` | `max_delay` | `MOUSE_MAX_DELAY` | `float` | `0.25` | Max move delay (s) |
| `mouse` | `pause_before_click` | `MOUSE_PAUSE_BEFORE_CLICK` | `float` | `0.08` | Pre-click pause (s) |
| `mouse` | `pause_after_click` | `MOUSE_PAUSE_AFTER_CLICK` | `float` | `0.10` | Post-click pause (s) |
| `mouse` | `jitter_px` | `MOUSE_JITTER_PX` | `int` | `3` | Click jitter radius (px) |
| `mouse` | `double_click_interval` | `MOUSE_DOUBLE_CLICK_INTERVAL` | `float` | `0.30` | Double-click gap (s) |
| `mouse` / `typing` | `fast_mode` | `ATLAS_FAST_MODE` | `bool` | `True` | Shared fast-mode switch (direct moves & instant typing) |
| `typing` | `min_delay` | `TYPING_MIN_DELAY` | `float` | `0.05` | Min per-char delay (s) |
| `typing` | `max_delay` | `TYPING_MAX_DELAY` | `float` | `0.25` | Max per-char delay (s) |
| `typing` | `pause_after` | `TYPING_PAUSE_AFTER` | `float` | `0.15` | Post-type pause (s) |
| `typing` | `use_clipboard_for_long` | `TYPING_USE_CLIPBOARD_FOR_LONG` | `bool` | `True` | Use `Ctrl+V` for long values |
| `typing` | `clipboard_min_length` | `TYPING_CLIPBOARD_MIN_LENGTH` | `int` | `25` | Character threshold for clipboard paste |
| `typing` | `simulate_typos` | `TYPING_SIMULATE_TYPOS` | `bool` | `False` | Inject & fix synthetic typos (note: `.env.example` shows `true`, code defaults `False`) |
| `typing` | `typo_rate` | `TYPING_TYPO_RATE` | `float` `[0, 1]` | `0.02` | Typo probability |
| `typing` | `dropdown_wait` | `DROPDOWN_ANIMATION_WAIT` | `float` | `0.15` | Wait after opening dropdown (s) |
| `observe` | `poll_interval` | `OBSERVE_POLL_INTERVAL` | `float` `[0.05, 60]` | `0.8` | Background observer poll interval (s) |
| `observe` | `capture_format` | `OBSERVE_CAPTURE_FORMAT` | `str` | `"png"` | Screenshot format |
| `observe` | `screenshot_dir` | `OBSERVE_SCREENSHOT_DIR` | `Path` | `screenshots` | Screenshot folder (auto-created) |

---

## 3. Workflow Settings (`WorkflowConfig`)

| Field | Environment Variable | Type | Default | Effect |
| :--- | :--- | :--- | :---: | :--- |
| `verify_after_action` | `WORKFLOW_VERIFY_AFTER_ACTION` | `bool` | `True` | Verify every verifiable action post-write |
| `max_retries_per_action` | `WORKFLOW_MAX_RETRIES_PER_ACTION` | `int` | `3` | Retry count on failure / mismatch |
| `retry_delay` | `WORKFLOW_RETRY_DELAY` | `float` | `0.8` | Sleep between retries (s) |
| `next_record_timeout` | `WORKFLOW_NEXT_RECORD_TIMEOUT` | `float` | `120.0` | Timeout waiting for next record (s) |
| `next_record_poll` | `WORKFLOW_NEXT_RECORD_POLL` | `float` | `1.5` | Poll interval for next record (s) |
| `max_records` | `WORKFLOW_MAX_RECORDS` | `int` | `0` | Max records per run (`0` = unlimited) |
| `log_screenshots` | `WORKFLOW_LOG_SCREENSHOTS` | `bool` | `True` | Save annotated debug screenshots |
| `scan_reveal_fields` | `WORKFLOW_SCAN_REVEAL_FIELDS` | `bool` | `True` | Enable reveal-scroll pass in viewport mode |
| `field_driven` | `WORKFLOW_FIELD_DRIVEN` | `bool` | `True` | Use field-driven `PendingFieldQueue` loop |
| `field_driven_scroll` | `WORKFLOW_FIELD_DRIVEN_SCROLL` | `bool` | `True` | Enable right-panel scrolling in field-driven mode |
| `field_timeout` | `WORKFLOW_FIELD_TIMEOUT` | `float` | `20.0` | Hard per-field wall-clock deadline (s) |
| `field_scroll_attempts` | `WORKFLOW_FIELD_SCROLL_ATTEMPTS` | `int` | `6` | Max scroll attempts per off-viewport field |
| `field_retries` | `WORKFLOW_FIELD_RETRIES` | `int` | `1` | Per-target retry count in `_fill_from_queue` |
| `noop_detect` | `WORKFLOW_NOOP_DETECT` | `bool` | `True` | Skip fields already holding expected value |
| `mapping_coverage_threshold` | `WORKFLOW_MAPPING_COVERAGE_THRESHOLD` | `float` | `0.95` | Minimum mapped source coverage before submit |
| `mapping_recovery_max_attempts` | `WORKFLOW_MAPPING_RECOVERY_MAX_ATTEMPTS` | `int` | `2` | Mapping recovery attempts if coverage `< threshold` |
| `excel_path` | `WORKFLOW_EXCEL_PATH` | `str` | `""` | Optional `.xlsx` export file path |
| `require_upload_approval` | `WORKFLOW_REQUIRE_UPLOAD_APPROVAL` | `bool` | `False` | Require operator confirmation before upload |
| `input_mode` | `ATLAS_INPUT_MODE` | `str` | `"mouse_keyboard"` | `"mouse_keyboard"` (default) or `"hybrid"` |

---

## 4. Overlay, Controller, Memory, Logging, Plugins & Universal Settings

| Section | Field | Environment Variable | Type | Default | Effect |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `overlay` | `enabled` | `OVERLAY_ENABLED` | `bool` | `False` | Enable floating status overlay |
| `overlay` | `animation_fps` | `OVERLAY_ANIMATION_FPS` | `int` | `30` | Declared only (unused in `overlay.py`) |
| `overlay` | `command_port` | `OVERLAY_COMMAND_PORT` | `int` | `19765` | Declared only (no socket bound in `overlay.py`) |
| `controller` | `command_port` | `CONTROLLER_COMMAND_PORT` | `int` | `19768` | Local HTTP `CommandServer` port |
| `memory` | `db_path` | `MEMORY_DB_PATH` | `str` | `"memory.db"` | SQLite database file path |
| `memory` | `alias_learning` | `MEMORY_ALIAS_LEARNING` | `bool` | `True` | Persist learned aliases to SQLite |
| `log` | `level` | `LOG_LEVEL` | `str` | `"DEBUG"` | Console log level (`DEBUG`/`INFO`/`WARNING`/`ERROR`) |
| `log` | `folder` | `LOG_FOLDER` | `Path` | `logs` | Log output folder (auto-created) |
| `plugins` | `enabled` | `PLUGINS_ENABLED` | `bool` | `True` | Enable dynamic plugin loading |
| `plugins` | `directory` | `PLUGINS_DIR` | `Path` | `plugins` | Plugin scan directory |
| `universal` | `target_mode` | `TARGET_MODE` | `str` | `"AUTO"` | Universal target mode |
| `universal` | `auto_launch_target` | `AUTO_LAUNCH_TARGET` | `bool` | `False` | Allow launching missing target app |
| `universal` | `prefer_existing_target` | `PREFER_EXISTING_TARGET` | `bool` | `True` | Prefer already-open windows/tabs |
| `universal` | `allow_browser_launch` | `ALLOW_BROWSER_LAUNCH` | `bool` | `False` | Allow launching a new browser process |
| `universal` | `max_recovery_attempts` | `MAX_RECOVERY_ATTEMPTS` | `int` | `3` | Universal recovery retry cap |
| `universal` | `field_timeout` | `FIELD_TIMEOUT` | `float` | `5.0` | Universal / `WebFormEngine` field timeout (s) |
| `universal` | `target_discovery_timeout` | `TARGET_DISCOVERY_TIMEOUT` | `float` | `5.0` | Candidate discovery timeout (s) |
| `universal` | `ocr_fallback` | `OCR_FALLBACK` | `bool` | `True` | Permit OCR fallback |
| `universal` | `vision_fallback` | `VISION_FALLBACK` | `bool` | `True` | Permit vision fallback |
| `universal` | `smart_wait` | `SMART_WAIT` | `bool` | `True` | Enable `SmartWait` adaptive polling |
| `universal` | `learn_methods` | `LEARN_METHODS` | `bool` | `True` | Enable in-memory `MethodLearner` |
| `universal` | `strict_focus_guard` | `STRICT_FOCUS_GUARD` | `bool` | `True` | Strict foreground focus guarding |
| `universal` | `cdp_ports` | `CDP_PORTS` | `list[int]` | `[9222, 9229, 9230]` | Comma-separated CDP ports to probe |

---

## Related Documents

- [Environment & Database Configuration](../10-INSTALLATION-AND-DEPLOYMENT/environment-and-database-configuration.md)
- [Validation Rules](../05-DATABASE-AND-APIS/validation-rules.md)
