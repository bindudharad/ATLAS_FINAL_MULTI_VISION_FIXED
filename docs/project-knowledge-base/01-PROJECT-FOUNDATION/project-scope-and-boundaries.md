# Project Scope and Boundaries

**Document Purpose:** Defines what is explicitly inside and outside the scope of ATLAS AI, including architectural, platform, safety, and phased development boundaries.  
**Implementation Status:** `VERIFIED` (verified against `atlas/`, `plugins/mpf/`, `docs/PHASE1_IMPLEMENTATION_REPORT.md`, `atlas/act/sandbox.py`, `atlas/universal/restart_policy.py`)

---

## 1. In-Scope Capabilities (`VERIFIED`)

1. **Windows Desktop Application Automation (`atlas/target/desktop.py`, `atlas/act/`, `atlas/observe/`):**
   - Window discovery and attachment by title, click-to-attach (`WH_MOUSE_LL`), HWND handle, or universal attach-first ranking.
   - Native Win32 + COM UI Automation inspection (`atlas/observe/uia.py`) and screen capture (`mss`, `PIL.ImageGrab`, Win32 `PrintWindow`).
   - Mouse, keyboard, clipboard, dropdown, date picker, and scrolling automation (`ATLAS_INPUT_MODE=mouse_keyboard` default and `hybrid` mode).
2. **MPF v7.3 Domain Specialization (`plugins/mpf/`, `atlas/understanding/mpf_source_reader.py`):**
   - Complete 38-field / 5-section left-panel extraction (`MpfSourceReader`) with 4-tier channel fallback (`uia_text`, `uia_elements`, `ocr_batch`, `visual_fallback`) and 10-point validation (`MpfSourceValidator`).
   - Read-only CLI inspection (`python main.py mpf-read`).
   - Full field-driven right-panel filling, confirmation dialog handling (`Yes`), upload verification, `Load Another Form` progression, and optional Excel export (`WORKFLOW_EXCEL_PATH`).
3. **Web Browser Automation (`atlas/web/`, `atlas/target/web.py`):**
   - Discovery of running Chromium/Edge/Brave/Opera/Firefox/Electron processes and CDP ports (`9222`, `9229`, `9230`).
   - Attachment to existing browser tabs over CDP (`connect_over_cdp`) or fallback Playwright launch.
   - Semantic DOM field discovery, filling, verification, and in-memory method speed learning (`WebFormEngine`, `MethodLearner`).
4. **AI / Vision / OCR Augmentation (`atlas/vision/`, `atlas/reason/`):**
   - Optional OpenAI-compatible (e.g., GPT-4o-mini / DeepSeek) and Gemini VLM/LLM integration, plus fully offline rule-based OpenCV + PaddleOCR/Tesseract fallbacks.
5. **Observability, Safety & Remote Control:**
   - `ExecutionSandbox` target confinement + watchdog, global Win32 hotkeys (`ESC`, `Ctrl+S`, `Ctrl+Shift+R`, `Ctrl+Shift+Q`), Tkinter `Dashboard` & `Overlay`, local JSON HTTP `CommandServer` (`127.0.0.1:19768`), SQLite alias memory (`memory.db`), and `Diagnostics` snapshotting.
6. **Local Simulation & Automated Testing (`tools/mpf_simulator/`, `tests/`, `scripts/`):**
   - Native `.NET WinForms` simulators for full MPF workflow and Phase 1 left-panel extraction, bundled generic/React web apps, 66 test modules, and benchmark harnesses.

---

## 2. Explicit Out-of-Scope Items

| Out-of-Scope Area | Status | Rationale / Evidence |
| :--- | :---: | :--- |
| **Linux / macOS Desktop Automation** | `NOT APPLICABLE` | Desktop windowing, UIA, `PrintWindow`, `WH_MOUSE_LL`, and global hotkeys depend on Windows Win32/COM (`pywin32`, `comtypes`, `pywinauto`, `ctypes.windll.user32`). |
| **Multi-User Web SaaS / Cloud Auth** | `NOT APPLICABLE` | No user registration, login database, JWT/OAuth server, or multi-tenant web frontend exists. `CommandServer` is a single-operator localhost HTTP daemon (`127.0.0.1:19768`). |
| **Automated CAPTCHA / Anti-Bot Bypass** | `NOT APPLICABLE` | No CAPTCHA solving or anti-bot evasion code exists; automation targets authorized enterprise data-entry workflows. |
| **Direct Production Server / Database API Hacks** | `NOT APPLICABLE` | ATLAS interacts exclusively through the target application's UI (mouse/keyboard/UIA/DOM) and never calls undocumented MPF backend APIs or mutates external databases. |
| **Training Custom ML / Deep Learning Models** | `NOT APPLICABLE` | ATLAS consumes pre-trained VLM/LLM endpoints and pre-trained PaddleOCR/Tesseract models; no model training scripts or training pipelines exist. |
| **Containerized Desktop Execution (Docker)** | `NOT APPLICABLE` | Win32 desktop UI automation requires an interactive Windows GUI session; no `Dockerfile` or container manifests exist. |

---

## 3. Operational & Safety Boundaries

1. **Target Confinement Boundary:** When `ExecutionSandbox` is attached, every mouse click is validated against the target HWND/PID/client rect and every keyboard action requires the target window to own foreground focus (`atlas/act/sandbox.py`).
2. **Phase 1 Read-Only Boundary:** `python main.py mpf-read` and `MpfSourceReader` are strictly bounded to `x < right_panel_x_boundary` inside the left source panel; they never type, select, scroll the right form, or click **Upload Details**.
3. **No-Relaunch Boundary:** In universal attach-first mode (`AUTO_LAUNCH_TARGET=false`, `ALLOW_BROWSER_LAUNCH=false`), ATLAS refuses to spawn new desktop apps or browsers unless the user explicitly enables auto-launch (`atlas/universal/restart_policy.py`).
4. **No-Double-Submit Boundary:** `ActionExecutor` executes `ActionType.SUBMIT` at most once without retries (`atlas/act/executor.py`), and `AgentLoop` blocks submission when mapping coverage `< 0.95`, any blocker field remains unverified, or `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true` is declined.
5. **No-Silent-Guessing Boundary:** Sensitive dropdown catalogs (`SENSITIVE_DROPDOWN_TOKENS`) reject fuzzy fallback matches; unreadable/conflicting source values are flagged (`UNREADABLE`, `DUPLICATE`, `AMBIGUOUS`) rather than guessed.

---

## 4. Related Documents

- [Project Overview](./project-overview.md)
- [Security Architecture & Execution Sandbox](../08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md)
- [System Context](../03-SYSTEM-ARCHITECTURE/system-context.md)
