# Known Issues, Resolved Live Defects & Live-Production Validation Checklist

**Updated:** 2026-12-06 (Post Mouse+Keyboard-First Override)

---

## 1. Real Desktop Bugs Discovered & Resolved Autonomously

### Phase A — Native WinForms UIA & Workflow Defects (8 Resolved)
1. **WinForms `SysDateTimePick32` invisible & leap-year clamping (`29 February 1992`)** — resolved in `atlas/observe/uia.py` & `atlas/act/controls.py`.
2. **WinForms `ComboBox` (`DropDownList`) read-back & cascading `Cast → Sub Cast` triggers** — resolved in `atlas/observe/uia.py`.
3. **`AgentLoop._sandbox` missing attribute crash on first right-panel scroll** — resolved in `atlas/workflow/loop.py`.
4. **`Any Disability = "None"` rejected as placeholder** — resolved in `atlas/act/verify.py`.
5. **Sensitive dropdown safety bypassed on HWND field IDs** — resolved in `atlas/act/executor.py` & `atlas/act/controls.py`.
6. **Pre-write verification triggering PaddleOCR/clipboard stalls on empty fields** — resolved in `atlas/act/executor.py`.
7. **`DateGroupTarget` mis-grouping `Date Of Birth` with `Gender`/`Marital Status`** — resolved in `atlas/workflow/field_engine.py`.
8. **Modal confirmation timeouts & stuck-record duplicate upload prevention** — resolved in `atlas/workflow/loop.py` & `atlas/assistant/assistant.py`.

### Phase B — Mouse+Keyboard-First & Visual OCR Desktop Defects (6 Additional Resolved)
9. **Mixed-DPI Scaling Shift (`125%` monitor DPI vs `96-DPI` WinForms `ComboLBox` & `PrintWindow`):**
   - `LB_GETITEMHEIGHT` returned unscaled 96-DPI pixels and `PrintWindow` painted 96-DPI content into the top-left corner of a 125%-DPI bitmap, shifting clicks off by 1 row on bottom dropdown items.
   - **Resolved** in `atlas/observe/uia.py` (`option_bbox`) and `atlas/vision/capture.py` (`_print_single_hwnd`) using live `GetDpiForWindow` / `GetDpiForMonitor` ratio scaling.
10. **Viewport Overshoot on Right-Panel Mouse Wheel Scroll:**
    - Uncapped wheel bursts scrolled > 600 px on a 596 px panel, overshooting fields 18–22 above the top edge.
    - **Resolved** in `atlas/workflow/scroller.py` (capped to ~55% of panel height on safe left margin `left + 4`) and `atlas/workflow/loop.py` (added upward scroll recovery if a target sits above `viewport.top`).
11. **`VisualDropdownNavigator` Crop-Relative `y` Shift Bug Near Top of Screen:**
    - Checking `row_bbox.left < active_box.left` and `row_bbox.top < active_box.top` independently failed when `row_bbox.top >= active_box.top` near `y=96`.
    - **Resolved** in `atlas/act/controls.py` by shifting both axes atomically whenever either axis is crop-relative.
12. **Synchronous `SendMessage` Blocking on Open WinForms `ComboBox` Modal Tracking Loop:**
    - **Resolved** in `atlas/act/mouse.py` by using `PostMessage` for `ComboBox` clicks & keys while keeping synchronous `SendMessage` for `ComboLBox`/`Edit`/`Button`/`SysDateTimePick32`.
13. **Unbounded Recursion in `UiaBackend._collect_texts()` on Cyclic UIA Subtrees:**
    - **Resolved** in `atlas/observe/uia.py` with `depth <= 24` and `visited` runtime-id/handle tracking.
14. **Open Dropdown Popup Leaking Onto Next Field After `ALREADY_CORRECT` Skip:**
    - When a focus `CLICK` opened a dropdown and `_check_already_correct()` skipped `SELECT`, the open `ComboLBox` intercepted the next field's click (`Any Disability` overwriting `Health Info`).
    - **Resolved** in `atlas/act/executor.py` and `atlas/act/controls.py` by dismissing open popups with `Escape` on `ALREADY_CORRECT` / `already selected` skips.

---

## 2. Environment & Honest Operational Caveats

1. **Unlocked Interactive Desktop vs. Locked Workstation (`GetForegroundWindow() == 0`):**
   - On an **unlocked interactive desktop** (`fg != 0`, normal human session), `PyAutoGuiDriver` (`atlas/act/mouse.py`) dispatches **100% OS hardware `SendInput` / `pyautogui` mouse & keyboard events** and `ScreenGrabber` captures via `mss`.
   - When Windows is **locked / non-interactive** (`fg == 0`, as in headless CI or while the user is away from the screen), Windows drops OS `SendInput` and returns black frames from `mss`; `PyAutoGuiDriver` seamlessly routes equivalent Win32 mouse & keyboard window messages (`WM_MOUSEMOVE`, `WM_LBUTTONDOWN`/`WM_LBUTTONUP`, `WM_MOUSEWHEEL`, `WM_KEYDOWN`/`WM_CHAR`/`WM_KEYUP`, `WM_PASTE`) to the exact control at `(x, y)` and `ScreenGrabber` captures real rendered pixels via `PrintWindow`. Both modes execute **zero** UIA write/select/invoke/scroll-pattern shortcuts.
2. **Global `pytest-asyncio` Plugin Conflict (Python 3.10):** Always invoke pytest with `-p no:asyncio` (handled automatically in `scripts/validate_all.ps1`).
3. **Two Pre-Existing Hanging Tests in `tests/test_uia_flow.py`:** `test_field_driven_loop_multi_record_reset_detection` and `test_excel_export_appends_one_row_per_record` hang in non-interactive sessions (deselected in `validate_all.ps1`; multi-record lifecycle is verified live in `tests/test_mpf_simulator_e2e.py`).
4. **Unlisted `pywinauto` Dependency in `requirements.txt`:** Installed locally; kept out of `requirements.txt` to avoid unrequested dependency churn.

---

## 3. Remaining Live Production MPF v7.3 Verification Items

The actual protected **MRJ Associates — MPF Form Filling Software (7.3)** binary was **not running** locally (`live_production_mpf_tested: false`). Before unattended batch runs, perform **one** safe supervised check on the live app on an unlocked desktop:

1. Run `python run_mpf_test.py --diagnose --title "MPF"` (read-only).
2. Run `python run_mpf_test.py --records 1 --field-driven --auto --approve-upload` (fills & verifies all 38 fields via Mouse + Keyboard while gating `Upload Details` behind explicit approval).
3. Inspect the 38 live controls and `debug/mpf/validation_report_1.json` + `debug/mpf/field_driven_perf.json`; approve upload only for an authorized test record.
