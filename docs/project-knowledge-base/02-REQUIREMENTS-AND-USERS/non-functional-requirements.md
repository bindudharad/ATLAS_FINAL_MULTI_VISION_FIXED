# Non-Functional Requirements

**Document Purpose:** Documents verified performance, reliability, usability, safety, privacy, portability, and maintainability characteristics of ATLAS AI.  
**Implementation Status:** `VERIFIED` (measured against code constants, benchmarks, and `pyproject.toml`)

---

## 1. Performance Requirements & Measured Compliance

| Category | Target / Design Budget | Verified Measurement | Source Reference |
| :--- | :--- | :--- | :--- |
| **Left-Panel Source Read (UIA)** | Sub-second per record, zero redundant COM walks | **`6.50 ms/record`** (`159.94×` vs. previous `1,039.43 ms`) | `docs/PHASE1_SOURCE_READER_PERFORMANCE.md` |
| **Left-Panel Source Read (Visual OCR)** | Complete multi-scroll OCR without skipping lines | **`7.48 s/record` cold / `5.82 s/record` warm** (`1.94×` / `2.50×` speedup) | `docs/PHASE1_SOURCE_READER_PERFORMANCE.md` |
| **Full 38-Field Desktop Workflow** | High-speed Mouse+Keyboard entry | **`~20.2 s/record`** (`60.7 s` for 3 records / 114 fields; `8.02×` vs. legacy `486.4 s`) | `docs/FINAL_IMPLEMENTATION_REPORT.md` |
| **Web DOM Field Execution** | `100–500 ms/field` target (`run_universal_web.py:50`) | **`~40–55 ms/field`** on bundled generic & React apps | `README.md`, `run_universal_web.py` |
| **Win32 Geometry Refresh** | Avoid full UIA tree rebuilds between scrolls | **`~6 ms`** via `UiaBackend.refresh_win32_nodes()` when child HWND set unchanged | `atlas/observe/uia.py` |
| **Per-Field Hard Timeout** | Prevent infinite hangs on broken controls | `WORKFLOW_FIELD_TIMEOUT = 20.0 s` (desktop), `FIELD_TIMEOUT = 5.0 s` (universal/web) | `atlas/config.py:210, 300` |
| **State-Budget Watchdog** | Detect stuck FSM states | `10 s` default (`WATCHING/WAITING=60 s`, `OBSERVING=45 s`, `THINKING=30 s`) | `atlas/workflow/loop.py` |

---

## 2. Reliability & Fault-Tolerance Requirements

1. **Zero-Silent-Failure Verification:** Every verifiable action (`TYPE`, `SELECT`, `TOGGLE`, `CHOOSE_DATE`, `CLEAR`, `PASTE`, `UPLOAD_FILE`) is verified post-write when `WORKFLOW_VERIFY_AFTER_ACTION=true` (`atlas/act/executor.py`).
2. **DPI & Locked-Session Resilience:** `ensure_dpi_aware()` enables per-monitor DPI awareness (`PROCESS_PER_MONITOR_DPI_AWARE`); `ScreenGrabber` automatically switches from `mss` to `PIL.ImageGrab` after `2` failures within `30 s` and falls back to DPI-aware Win32 `PrintWindow` (with `ComboLBox` compositing) on black frames; `PyAutoGuiDriver` transparently routes inputs via Win32 `WM_*` window messages when `GetForegroundWindow() == 0` (`atlas/vision/capture.py`, `atlas/act/mouse.py`).
3. **Graceful Offline Degradation:** If no VLM/LLM API key is configured, `create_vision_provider()` falls back to `RuleVisionProvider` + local OCR, and `create_llm_provider()` returns `None` so deterministic `RecoveryPlanner` runs without network access (`atlas/vision/providers.py`, `atlas/reason/provider.py`).
4. **Thread Safety:**
   - `MemoryStore` guards SQLite access with `threading.RLock()` and `check_same_thread=False` (`atlas/memory/store.py:43-44`).
   - `EventBus` guards subscribers and bounded history (`500` events) with `threading.RLock()` (`atlas/core/events.py:83`).
   - `Dashboard` consumes events via a bounded `queue.Queue(maxsize=2000)` polled on the Tkinter UI thread (`atlas/dashboard.py`).
   - `MouseClickListener` performs zero COM/UIA calls on the `WH_MOUSE_LL` hook thread (`atlas/observe/click_hook.py`).

---

## 3. Safety, Security & Privacy Requirements

1. **Strict Target Confinement:** `ExecutionSandbox` (`atlas/act/sandbox.py`) blocks clicks outside the target window/PID and keyboard inputs when another app holds foreground focus, auto-pausing on sustained focus loss (3–10 watchdog ticks).
2. **Emergency Operator Control:** System-wide hotkeys (`ESC` pause, `Ctrl+S` stop, `Ctrl+Shift+R` resume, `Ctrl+Shift+Q` quit) plus Dashboard buttons (`START`/`PAUSE`/`RESUME`/`STOP`) allow immediate interruption (`atlas/act/hotkeys.py`, `atlas/dashboard.py`).
3. **Log PII / Secret Sanitization:** `sanitize_secrets()` in `atlas/core/logging.py:129` redacts Bearer tokens, `sk-*` keys, `api_key/token/password/secret` pairs, email addresses, Indian PAN numbers, and 12-digit Aadhaar-like IDs.
4. **Capture Exclusion for HUDs:** `Dashboard` and `Overlay` invoke `SetWindowDisplayAffinity(hwnd, 0x11)` so self-rendered HUD overlays never pollute OCR or VLM screenshots (`atlas/dashboard.py:43`, `atlas/overlay.py:40`).

---

## 4. Portability, Maintainability & Code Quality

| Attribute | Verified Baseline | Source Reference |
| :--- | :--- | :--- |
| **Supported OS** | Windows 10 / 11 (required for desktop Win32/UIA/hotkeys); pure web/unit modules are Python 3.10+ | `requirements.txt` (`platform_system == "Windows"` markers) |
| **Python Version** | Python `3.10+` (`target-version = "py310"`, `python_version = "3.10"`) | `pyproject.toml:3, 22`, `main.py` (`cmd_doctor`) |
| **Linting & Type Checking** | `ruff` (`E, F, W, I, N, B, UP, SIM`, line length `110`) and `mypy` (`atlas/`) | `pyproject.toml:1-25` |
| **Extensibility** | Dynamic plugin loading (`plugins/*/plugin.py`), pluggable `TargetAdapter` & `VisionProvider` interfaces, JSON-driven MPF field/alias catalog | `atlas/plugins/manager.py`, `plugins/mpf/field_mapping.json` |
| **Log Retention** | Rotating log files: `10 MB` per file, `30 days` retention across main, error, and 7 category logs | `atlas/core/logging.py:72-121` |

---

## 5. Related Documents

- [Functional Requirements](./functional-requirements.md)
- [Performance & Scalability](../09-TESTING-AND-QUALITY/performance-and-scalability.md)
- [Security Architecture & Execution Sandbox](../08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md)
