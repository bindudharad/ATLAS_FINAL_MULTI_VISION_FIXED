# Desktop Automation Implementation

**Document Purpose:** Deep technical reference for ATLAS AI's Windows desktop actuation, observation, verification, sandbox confinement, and hotkey subsystems (`atlas/act/` and `atlas/observe/`).  
**Implementation Status:** `VERIFIED`

---

## 1. Input Drivers & Coordinate Handling (`atlas/act/mouse.py`, `keyboard.py`, `clipboard.py`)

### DPI Awareness & Coordinate Conversion
- `ensure_dpi_aware()` (`atlas/act/mouse.py`): Calls `shcore.SetProcessDpiAwareness(2)` (`PROCESS_PER_MONITOR_DPI_AWARE`), falling back to `user32.SetProcessDPIAware()`.
- `WindowCoordinateMapper`: Tracks live `client_rect()` (`GetClientRect` + `ClientToScreen`), `dpi_scale()` (`GetDpiForWindow / 96.0`), `to_screen()`, `to_relative()`, and `geometry_changed()` so moved/resized windows never rely on stale coordinates.

### Dual-Path `PyAutoGuiDriver` (`atlas/act/mouse.py`)
Disables `pyautogui.FAILSAFE` and sets `pyautogui.PAUSE = 0.0`, tracking telemetry (`moves`, `clicks`, `right_clicks`, `wheels`, `drags`, `key_presses`, `chars_typed`, `hotkeys`, `os_sendinput_events`, `win32_msg_events`):
1. **Interactive Unlocked Desktop:** Uses `pyautogui` (`moveTo`, `click`, `rightClick`, `mouseDown/Up`, `scroll`, `typewrite`, `press`, `hotkey`).
2. **Locked / Non-Interactive Desktop Fallback (`GetForegroundWindow() == 0` or `force_win32_messages=True`):**
   - Resolves the deepest interactive child HWND via `_find_visible_popup_at()` (same-PID `ComboLBox` popups) and `_hit_child_hwnd()` (`EnumChildWindows`, preferring smallest-area `edit/combobox/button/sysdatetimepick32/richedit/listbox`).
   - Sends `WM_MOUSEMOVE`, `WM_LBUTTONDOWN/UP` (**uses `PostMessage` on `ComboBox`** to prevent modal dropdown loop deadlocks, `SendMessage` elsewhere), `WM_MOUSEWHEEL`, `WM_KEYDOWN/CHAR/UP`, `CB_SHOWDROPDOWN(0x014F)` on Enter/Escape, and hotkeys (`Ctrl+A → EM_SETSEL`, `Ctrl+V → WM_PASTE`, `Ctrl+C → WM_COPY`, `Ctrl+Z → WM_UNDO`).

### Human-Like Wrappers & Clipboard
- **`HumanMouse`:** Direct move when `ATLAS_FAST_MODE=true`; otherwise cubic `_bezier_path` with `_ease_in_out`, jitter, and 15% pre-click hesitation.
- **`HumanKeyboard`:** Instant typing in `fast_mode`; otherwise randomized keystroke delays + 30% word-boundary pause; provides `clear_field()` (`Ctrl+A` + `Backspace`) and `paste_text()`.
- **`ClipboardEngine` (`atlas/act/clipboard.py`):** Primes clipboard with `_SENTINEL = "\u0000atlas-clipboard-sentinel\u0000"` before `Ctrl+A` + `Ctrl+C` in `read_focused()`; returns `""` if sentinel unchanged so stale clipboard text never causes false verification matches.

---

## 2. Control Engine & Dropdown / Date Specialists (`atlas/act/controls.py`)

- **`ControlEngine(ControlInterface)`:**
  - When `mouse_keyboard_first=True` (default), clears `_value_setter`, `_option_setter`, and `_button_invoker`, keeping only read-only UIA/Win32 queries active.
  - **`type_value()`:** Pre-reads current value (skips if case-insensitive match) → `_ensure_focus()` (deduplicated per bbox) → `clear_field()` (unless confirmed empty) → pastes via `ClipboardEngine` if `len >= 25` else types.
  - **`select_option()`:** 6-tier cascade (`_option_locator` click → open popup wheel-scroll up to `25 × 5` notches → sensitive short-circuit → `_select_by_verified_keyboard` `Home` + up to `140 × Down` → `VisualDropdownNavigator` OCR scroll → static options/type+Enter blocked for 22 `SENSITIVE_DROPDOWN_TOKENS`).
  - **`VisualDropdownNavigator`:** Captures before-frames below and above the control to detect both downward and upward popups (diff `>= 0.8` or `popup_rect_provider`), scans PaddleOCR lines, adjusts crop-relative vs. screen-relative coordinates atomically, clicks `exact_option_match`, or wheel-scrolls up to 25 times (`stall_limit=2`), sending `Escape` on miss.
  - **`choose_date()`:** Leap-day-safe WinForms `DateTimePicker` segment entry (`01 → Right×2 → YYYY → Left → MM → Left → DD → Enter` when `day >= 29`, else `DD → Right → MM → Right → YYYY → Enter`).

---

## 3. UIA & Win32 Observation Backend (`atlas/observe/uia.py`, `window.py`, `click_hook.py`)

- **`UiaBackend` (singleton, `3,206` lines):**
  - Combines `pywinauto.Desktop(backend="uia")` + `comtypes` patterns (`ValuePattern`, `SelectionItemPattern`, `ExpandCollapsePattern`, `ScrollPattern`, `ScrollItemPattern`) with 64-bit safe `SendMessageW` helpers (`_win32_combo_options`, `_win32_combo_current_text`, `_win32_combo_select`, `_win32_dtp_text`, `_win32_dtp_set_date`, `_win32_button_click`).
  - **`refresh_win32_nodes(hwnd)`:** Refreshes geometry/value/enabled states in `~6 ms` when visible child HWND set is unchanged (avoiding `~1 s` COM tree walks).
  - **`option_bbox()`:** Reads `CB_GETDROPPEDSTATE` + `GetComboBoxInfo` + `LB_GETTOPINDEX`/`LB_GETITEMHEIGHT` with mixed-DPI scaling (`GetDpiForWindow`/`GetDpiForMonitor`).
  - **`discover_overflow_containers()`:** Finds Chromium/Electron scrollable containers whose descendants overflow `box.bottom` even without `ScrollPattern`.
- **`WindowAttacher` (`window.py`):** Title/foreground/handle/click attachment (`WH_MOUSE_LL` in `click_hook.py`), PID=0 recovery via `OpenThread(0x0800)` + `GetProcessIdOfThread`, and focus restoration (`SW_RESTORE` + `VK_MENU` tap + `AttachThreadInput`).

---

## 4. Executor, Verification & Sandbox (`executor.py`, `verify.py`, `verification.py`, `sandbox.py`, `hotkeys.py`)

- **`ActionExecutor`:** Enforces `ExecutionSandbox`, pre-write `ALREADY_CORRECT` skip (via fast UIA-only check), live bbox refresh (`_bbox_refresher`), off-viewport `_scroll_into_view`, single-shot non-retried `SUBMIT`, and `VerificationEngine.verify_with_read_recovery()` across `CompositeVerifier` (`UIA → Vision → Target → Clipboard`).
- **`ExecutionSandbox`:** 7-state FSM (`ATTACHING`, `READY`, `RUNNING`, `PAUSED`, `REATTACHING`, `STOPPED`, `FAILED`) + daemon focus watchdog (`0.25 s` tick, auto-refocus at 3 ticks, auto-pause at 10 ticks).
- **`HotkeyManager`:** Daemon Win32 `RegisterHotKey` loop (`ESC` pause, `Ctrl+S` stop, `Ctrl+Shift+R` resume, `Ctrl+Shift+Q` quit).

---

## 5. Related Documents

- [Workflow, Scrolling & Plugin Implementation](./workflow-scrolling-and-plugin-implementation.md)
- [Security Architecture & Execution Sandbox](../08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
