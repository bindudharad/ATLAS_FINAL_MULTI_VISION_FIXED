# Security Architecture and Execution Sandbox

**Document Purpose:** Documents the runtime safety and security controls implemented in ATLAS AI to prevent unintended OS actions, cross-window leaks, accidental submissions, and rogue process launches.  
**Implementation Status:** `VERIFIED` (source: `atlas/act/sandbox.py`, `atlas/act/hotkeys.py`, `atlas/act/executor.py`, `atlas/workflow/loop.py`, `atlas/universal/restart_policy.py`)

---

## 1. Defense-in-Depth Control Layers

```mermaid
flowchart TB
    L1["Layer 1: Process Launch Control<br/>RestartPolicy (AUTO_LAUNCH_TARGET=False, ALLOW_BROWSER_LAUNCH=False)"]
    L2["Layer 2: Target Confinement<br/>ExecutionSandbox (HWND / PID / client_rect / foreground focus check)"]
    L3["Layer 3: Continuous Watchdogs<br/>Sandbox Focus Watchdog (0.25s) + State-Budget Watchdog"]
    L4["Layer 4: Operator Emergency Controls<br/>Global HotkeyManager (ESC, Ctrl+S, Ctrl+Shift+R, Ctrl+Shift+Q) + Dashboard STOP"]
    L5["Layer 5: Submission & Data Integrity Gates<br/>Coverage >= 0.95, 0 Blockers, Single-Shot SUBMIT, Optional Approval, Sensitive Exactness"]
    L6["Layer 6: Capture & Log Hygiene<br/>SetWindowDisplayAffinity(0x11) + sanitize_secrets() + SQLite parameterized queries"]

    L1 --> L2 --> L3 --> L4 --> L5 --> L6
```

---

## 2. Execution Sandbox (`atlas/act/sandbox.py`)

- **States (`SandboxState`):** `STOPPED` → `attach()` → `READY` → `set_running()` → `RUNNING` ↔ `PAUSED` → `REATTACHING` → `FAILED` / `STOPPED`.
- **Click Confinement (`validate_click(x, y)`):**
  - If `target.pid == 0` (Electron/Chromium wrappers): strictly confines `(x, y)` inside `target.client_rect`.
  - Otherwise: checks `WindowFromPoint((x, y))` against `GA_ROOT == target.handle`, `GA_PARENT == target.handle`, or matching `target.pid`.
  - If occluded and `auto_refocus=True`: calls `_refocus_target(target)`, sleeps `0.2 s`, re-checks `WindowFromPoint`; falls back to `client_rect` check; otherwise rejects with `(False, "click outside target window")`.
- **Keyboard Confinement (`validate_keyboard()`):**
  - Enforced before `TYPE`, `CLEAR`, `PASTE`, `TAB`, `PRESS_ENTER`, `PRESS_ESCAPE`, `SUBMIT`.
  - Requires `GetForegroundWindow()` (or its `GA_ROOT`/`GA_ROOTOWNER`) to match `target.handle`; attempts one `_refocus_target` (`SW_RESTORE` + `VK_MENU` tap + `SetForegroundWindow` + `AttachThreadInput`) before blocking.
- **Daemon Watchdog (`_watchdog_loop`):**
  - Checks target liveness (`assert_target_alive()` → transitions `REATTACHING` → `FAILED` after `5` attempts) and focus every `0.25 s` while `RUNNING`.
  - After `3` consecutive focus-lost ticks (5 s cooldown), calls `_refocus_target()`; pauses unconditionally at `10` lost ticks (`"Focus lost. Waiting for MPF."`); auto-resumes when focus returns.

---

## 3. Global Emergency Hotkeys (`atlas/act/hotkeys.py`)

Registered system-wide via Win32 `RegisterHotKey` on a dedicated daemon thread:
- `ESC` (`id=1`): Immediate pause.
- `Ctrl+S` (`id=2`): Safe stop (releases inputs and terminates loop).
- `Ctrl+Shift+R` (`id=3`): Resume from pause.
- `Ctrl+Shift+Q` (`id=4`): Quit safely.

---

## 4. Action, Submit & File-Upload Safety Controls

- **Single-Shot Non-Retried Submit:** `ActionExecutor._execute_with_recovery` executes `ActionType.SUBMIT` at most once (zero retries) so network or UI lag never causes duplicate submissions (`atlas/act/executor.py`).
- **Pre-Upload Approval Gate:** `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true` (`--approve-upload`) requires explicit operator approval after generating `validation_report_N.json` (`atlas/workflow/loop.py`).
- **Read-Only Isolation:** `main.py mpf-read` (`MpfSourceReader`) and `main.py diagnose` (`Diagnostics`) never load `ActionExecutor` or send right-panel clicks/keys.
- **File Upload Safety:** Desktop `upload_file` types the explicit path into the file dialog; Web `WebFormEngine._upload` calls Playwright `locator.set_input_files()`; bundled test server `tests/web_apps/universal_form/server.py` checks `str(target).startswith(str(HERE))` to prevent path traversal when serving static files.

---

## 5. Related Documents

- [Secrets & Environment Security](./secrets-and-environment-security.md)
- [Privacy & Data Handling](./privacy-and-data-handling.md)
- [Security Limitations & Hardening](./security-limitations-and-hardening.md)
