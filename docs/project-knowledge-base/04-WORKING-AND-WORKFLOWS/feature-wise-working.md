# Feature-Wise Working

**Document Purpose:** Traces the internal implementation of every major user-facing feature in ATLAS AI (trigger, input, processing, validation, output, failure handling, and source references).  
**Implementation Status:** `VERIFIED`

---

## 1. Feature: Phase 1 Ultra-Fast Left-Panel Source Reading (`mpf-read`)
- **Entry:** `python main.py mpf-read` → `MpfSourceReader.read_window(hwnd, mode)` (`atlas/understanding/mpf_source_reader.py`).
- **Processing:**
  1. `detect_left_panel(hwnd)` enumerates visible child Win32 HWNDs in `< 3.2 ms`, computes `right_panel_x_boundary = min(right_edit_xs) - 8`, clips right of `Project Details` and above `Shift Details`, and selects `win32_richedit` → `win32_left_panel` → `win32_left_labels` → `geometric_split`.
  2. **Channel 1 (`uia_text`):** Calls `_win32_full_text(source_hwnd)` (`WM_GETTEXTLENGTH` + `WM_GETTEXT`, max 256 KB). Succeeds in `~1.7 ms` with `0` scrolls/OCR.
  3. **Channel 2 (`uia_elements`):** Reads child static labels under `source_hwnd` (including scrolled-off WinForms `Label` rows), falling back to 1 `UiaBackend.descendants()` pass.
  4. **Channel 3 (`ocr_batch`):** Uses process-cached `PaddleOcrReader(preprocess=False, confidence_threshold=0.35)`. Crops `panel_bbox` minus `22 px` scrollbar, scrolls inside left panel via `HumanMouse` (`notches = clamp(height // 160, 2, 4)` ≈ 45–55% overlap), waits up to `0.28 s` for 2×-strided pixel-diff stabilization, reconstructs OCR lines (`reconstruct_ocr_lines`), stops after `2` identical bottom frames or identical line signatures, and restores scroll to top (`total_notches + 6` up).
  5. `parse_source_text_lines()` → `consolidate_observations()` → `MpfSourceValidator.validate()` (10 checks across all 38 fields).
- **Failure Handling:** Flags `MISSING`, `UNREADABLE`, `AMBIGUOUS` (swapped section codes, invalid `dob`), `DUPLICATE` (conflicting non-overlap values) in `validation_N.json`; never touches right panel.

---

## 2. Feature: Universal Attach-First Target Selection (`--auto`)
- **Entry:** `Assistant.attach_auto()` (`atlas/assistant/assistant.py:235`) → `AttachFirstManager.plan()` (`atlas/universal/attach.py`).
- **Processing:**
  1. `UniversalTargetDetector.discover()` merges visible Win32 windows (excluding shell classes `Progman`/`WorkerW`/`Shell_TrayWnd`/`DV2ControlHost`), running browser processes (`BrowserDiscovery`), and open CDP tabs (`GET 127.0.0.1:{9222,9229,9230}/json/list`).
  2. `ApplicationClassifier.classify()` assigns `TargetEnvironment` (`CHROME_BROWSER`, `EDGE_BROWSER`, `ELECTRON`, `DESKTOP_UIA`, etc.) and capability set (`DOM`, `CDP`, `UIA`, `KEYBOARD`, `MOUSE`, `VISION`).
  3. Candidates are scored with explicit weights (`+35` exact title, `+30` active foreground, `+20` URL domain, `+20` app name, `+15` expected form, `+15` field labels, `-50` hidden, `-40` minimized, `-100` unrelated).
  4. `AttachFirstManager` maps the winning candidate to Cases `A–H` (`ATTACH_EXISTING`, `BROWSER_UIA`, `LAUNCH`, `WAIT`), gated by `RestartPolicy.permit_launch()`.
- **Failure Handling:** If no candidate exists and `AUTO_LAUNCH_TARGET=false`, raises `AttachFirstError` instead of spawning an unwanted duplicate process.

---

## 3. Feature: Multi-Tier Dropdown & Visual OCR Dropdown Selection
- **Entry:** `ControlEngine.select_option(bbox, value, options, field_id)` (`atlas/act/controls.py:538-666`).
- **Processing (in `mouse_keyboard_first=True` default mode):**
  1. Pre-reads current value via `_value_reader`; skips if `exact_option_match` already true (pressing `Escape` if popup open).
  2. Checks `is_sensitive_dropdown(field_id)` against 22 tokens (`cast`, `sub_cast`, `religion`, `nakshatra`, `rashi`, `education`, `height`, `weight`, `district`, `state`, etc.).
  3. **Tier 1:** Visible option bbox via `_option_locator` → mouse click.
  4. **Tier 2:** Opens popup and scrolls `popup_rect_provider` (up to `25 × 5` notches via `scroll_at`) clicking matching row, pressing `Escape` on miss.
  5. **Tier 3:** Verified keyboard sweep (`_select_by_verified_keyboard`: force-click → `Home` → `Down` up to 140 steps checking live `value_reader` → `Enter` on exact match, `Escape` on miss).
  6. **Tier 4:** `VisualDropdownNavigator` (captures before-frames below and above control to detect downward OR upward popup → runs PaddleOCR on popup crop → clicks `exact_option_match` row or wheel-scrolls up to 25 times with stall limit 2).
  7. **Tier 5–6:** Static `options` arrow-count or type+Enter (blocked for sensitive dropdowns).
- **Failure Handling:** Always sends `Escape` on miss so no stray popup leaks onto the next field; never guesses approximate options for sensitive fields.

---

## 4. Feature: Date Picker & Triplet Date Group Entry
- **Entry:** `ControlEngine.choose_date()` (`atlas/act/controls.py`) and `DateGroupTarget` (`atlas/workflow/field_engine.py`).
- **Processing:**
  - Single WinForms `DateTimePicker`: Pre-checks `dates_match()`; detects word-month DTP format (`"dd MMMM yyyy"`). In Mouse+Keyboard mode, clicks left day segment and uses leap-day-safe ordering: if `day >= 29`, types `01 → Right → Right → YYYY → Left → MM → Left → DD → Enter` (preventing Windows from rejecting `29` on a non-leap year before the year is set); otherwise `DD → Right → MM → Right → YYYY → Enter`.
  - 3-ComboBox Date Triplets: `build_field_queue()` collapses 3 adjacent Day/Month/Year combos on the same visual row into one `DateGroupTarget`, selects each sub-combo, then verifies across the union bounding box.

---

## 5. Feature: Independent Right-Panel Scrolling
- **Entry:** `AgentLoop._scroll_to_target()` → `ScrollCapabilityCache` → `PanelScroller` (`atlas/workflow/scroller.py`).
- **Processing:**
  - `pick_left_right_containers()` filters invalid (`-1.0%`) and full-window (`>= 90%` area) wrappers to isolate the right form container.
  - In `mouse_keyboard_first=True`, skips DOM and UIA `ScrollPattern` and uses `_focus_wheel`: moves cursor to the safe left margin `(left+4, center_y)` **without clicking** (preventing ComboBoxes from capturing wheel events) and sends `2–7` notches capped to `55%` of panel height.
  - In legacy/hybrid mode, escalates `dom → pattern → wheel → scrollbar-drag → keyboard → plugin-override` across `1×/2×/3×` distances (up to `900 px`).
  - Invalidates `UiaBackend` control cache + `ControlEngine` focus cache, waits `scroll_settle`, and runs `refresh_win32_nodes()` (`~6 ms`).

---

## 6. Feature: Verification, No-Op Skipping & Recovery
- **Entry:** `ActionExecutor.execute()` (`atlas/act/executor.py`).
- **Processing:**
  1. **No-Op Skip:** `_check_already_correct()` runs only `UiaValueVerifier` (desktop) or `TargetFieldVerifier` (web); matching fields immediately return `ALREADY_CORRECT` (`~1 ms`, zero typing).
  2. **Post-Write Verification:** Refreshes live bbox via `_bbox_refresher`, calls `VerificationEngine.verify_with_read_recovery()` across `CompositeVerifier` (`UIA → Vision → Target → Clipboard`).
  3. `MATCH` resets failure counters. `UNKNOWN` runs read-only recovery (`refocus` textboxes only, `0.15s × level` sleep, padded bbox on final attempt) and returns without retrying writes. `MISMATCH` invokes `RecoveryPlanner.decide()` (`LLMAdvisor` optional → `WAIT×3 → CLICK×2 → ANALYZE×2 → STOP`).

---

## 7. Feature: Human Approval, Upload & Next-Record Progression
- **Entry:** `AgentLoop._submit_field_driven()` & `_verify_submit()` (`atlas/workflow/loop.py`).
- **Processing:** Writes `validation_report_N.json`; checks zero blockers & optional `_request_upload_approval()`; scrolls upload button into view; clicks **Upload Details** once; polls up to `6 s` for modal **Yes** button; polls live window text for error tokens (immediate abort) vs. success / `"load another form"`; clicks **Load Another Form** if more records remain; aborts safely if duplicate `App No` persists after download.

---

## 8. Related Documents

- [End-to-End Workflow](./end-to-end-workflow.md)
- [Desktop Automation Implementation](../06-IMPLEMENTATION/desktop-automation-implementation.md)
- [Algorithms & Business Logic](../07-ALGORITHMS-AND-AI/algorithms-and-business-logic.md)
