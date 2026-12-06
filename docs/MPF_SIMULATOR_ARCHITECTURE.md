# MPF v7.3 Native WinForms Simulator Architecture

**Location:** `tools/mpf_simulator/`
**Purpose:** Provide a real, native Windows `.NET System.Windows.Forms` desktop replica of **MRJ Associates — MPF Form Filling Software (7.3)** so ATLAS can be developed, stressed, benchmarked, and regression-tested end-to-end against real Windows HWNDs, real UI Automation (`pywinauto` UIA), real Win32 messages, real `AutoScroll` panels, and real modal upload dialogs — without touching the protected production MPF server.

---

## 1. Module Inventory

| File | Responsibility |
|---|---|
| `tools/mpf_simulator/__init__.py` | Package marker and public exports |
| `tools/mpf_simulator/synthetic_records.py` | Complete 38-field / 5-section MPF v7.3 data schema, realistic option catalogs (states, districts, religions, long `Cast` & dependent `Sub Cast` maps, `Height` `4ft 5in - 134cm`..`6ft 4in - 193cm`, `Weight` `40 Kgs`..`120 Kgs`, `Education` list, `Occupation`, `Annual Income`), deterministic `generate_batch()`, and `generate_difficult_records()` (long name, empty optional fields, similar/confusable options, leap-year DOB `29 February 1992`, alias/normalization values) |
| `tools/mpf_simulator/mpf_sim_app.ps1` | Standalone PowerShell + `.NET System.Windows.Forms` WinForms desktop application replicating MPF v7.3 layout, all 38 real WinForms controls, independent left & right `AutoScroll` panels, cascading `Cast → Sub Cast` repopulation, modal upload lifecycle, and JSON IPC/state dump |
| `tools/mpf_simulator/launcher.py` | `MpfSimulator` Python context manager that writes batch JSON, spawns `mpf_sim_app.ps1`, waits for HWND readiness, reads authoritative live control state (`state.json`) atomically with `_safe_state_mtime()` retry logic, triggers focus-theft / control commands via `command.json`, and terminates cleanly |
| `tools/mpf_simulator/runner.py` | `run_atlas_on_simulator()`, `make_fast_desktop_config()`, and `compare_record_values()` — wires the real `DataEntryAssistant` / `AgentLoop` / `UiaBackend` to the simulator HWND and compares every live WinForms control's actual value against expected record ground truth |
| `tools/mpf_simulator/benchmark.py` | Live desktop benchmark CLI (`python -m tools.mpf_simulator.benchmark`) comparing `legacy_delays` vs `optimized_fast_desktop` across N 38-field records and writing `reports/final_validation/performance_results.json` |

---

## 2. Faithful Replication of MPF v7.3 UI & Controls

The simulator window (`1320×840`, title `MRJ Associates - MPF Form Filling Software (7.3) [SIMULATOR]`) recreates the exact structure observed in `Screen Recording 2026-12-05 213235.mp4`:

1. **Left Source Panel (`Panel` with `AutoScroll = $true` + `RichTextBox` `txtSourcePanel`):**
   - Renders all 38 source `Label:Value` lines including real MPF v7.3 source quirks (`Genlder`, `Cast`, `SubCast`, blank optional lines, multi-word names, and `Shift Details` / `Project Details` noise text).
   - Scrollable independently from the right destination panel (`left_scroll_y` tracked in `state.json`).
2. **Right Destination Panel (`Panel` with `AutoScroll = $true`):**
   - Contains **5 sections** and **38 real WinForms controls** laid out vertically (~2,150 px tall, requiring multiple independent right-panel scrolls):
     - **Section 1 — Member Basic Information (11 controls):** Read-only/disabled `App No` (`TextBox`), `Full Name` (auto-uppercase `TextBox`), `Date Of Birth` (real `DateTimePicker`, `CustomFormat = "dd MMMM yyyy"`), `Gender`, `Marital Status`, `State`, `District`, `Taluk` (`TextBox`), `Mother Tongue`, `Country`, `City` (`TextBox`).
     - **Section 2 — Religious and Astro Information (8 controls):** `Religion`, `Cast` (long list with confusable items like `Ezhava` vs `Thiya`), cascading `Sub Cast` (dynamically cleared/disabled/repopulated on `Cast` change, with configurable delay), `Star`, `Raasi`, `Gothram` (`TextBox`), `Dosham`, `Time Of Birth` (`TextBox`).
     - **Section 3 — Physical and Habits Information (6 controls):** `Height`, `Weight` (near bottom of viewport), `Body Type`, `Complexion`, `Health Info`, `Any Disability` (includes legitimate `"None"` option), plus `Diet` / `Smoke` / `Drink` mapped per `plugins/mpf/field_mapping.json`.
     - **Section 4 — Family Information (9 controls):** `Father Name`, `Father Occupation`, `Mother Name`, `Mother Occupation`, `Family Status`, `Family Type`, `Family Values`, `Sister`, `Brother`, `Children Boy`, `Children Girl` (per exact 38-field MPF v7.3 mapping).
     - **Section 5 — Education and Career Information (4 controls):** `Education` (long list including `B.Arch`, `D.Arch`, `M.Arch`), `Education In Detail` (`TextBox`), `Occupation`, `Annual Income`, `FAI Code` (`TextBox`).
   - Bottom `Upload Details` WinForms `Button`.
3. **Modal Upload & Record Transition Lifecycle:**
   - Clicking `Upload Details` opens `Upload Member Profile Confirmation` (`Yes` / `No` buttons) after optional `confirm_delay_ms`.
   - Clicking `Yes` validates required fields, captures a snapshot of all 38 live control values into `uploaded_records[]` (unless `upload_error=True`), displays `MPF (Uploading Form)` for `upload_delay_ms`, then displays `The form (<AppNo>) upload has been completed successfully.` with a `Load Another Form` button.
   - Clicking `Load Another Form` shows `MPF (Downloading Form)` for `download_delay_ms`, resets all 38 controls, and loads the next synthetic record (or keeps the previous `App No` when `stick_previous_record=True`).

---

## 3. Authoritative State Inspection & Fault Injection

### STA-Safe JSON IPC
Because `.NET System.Windows.Forms` requires all UI reads/writes on the STA GUI thread, `mpf_sim_app.ps1` runs a 50 ms WinForms `Timer` using `$this` / `$script:` state:
- Writes `state.json` atomically (`state.json.tmp` → `Move-Item -Force`) containing:
  - `app_no`, `record_index`, `total_records`
  - `controls`: exact live runtime text of all 38 controls directly from `.Text` / `.SelectedItem` / `.Value.ToString("dd MMMM yyyy")`
  - `left_scroll_y`, `right_scroll_y`
  - `modal_state` (`none`, `confirm`, `uploading`, `upload_success`, `upload_error`, `downloading`)
  - `uploaded_records`: exact snapshots of every submitted record
- Polls `command.json` for external fault triggers (e.g., `steal_focus` spawns a temporary foreground window mid-run).

### Supported Fault Injection Parameters (`MpfSimulator`)
| Parameter | Simulated Real-World Condition |
|---|---|
| `dependent_delay_ms` | Slow cascading `Sub Cast` repopulation after `Cast` selection |
| `confirm_delay_ms` | Delayed `Upload Member Profile Confirmation` dialog appearance |
| `upload_delay_ms` | Server upload latency (`MPF (Uploading Form)`) |
| `download_delay_ms` | Next-record download latency (`MPF (Downloading Form)`) |
| `upload_error` | Server validation rejection during upload (`ERROR: Server validation failed`) |
| `stick_previous_record` | Server bug returning the same `App No` after `Load Another Form` (tests duplicate-upload protection) |
| `steal_focus()` | External desktop window stealing focus mid-entry |

---

## 4. Honest Fidelity Boundary vs. Live Production MPF v7.3

The simulator exercises the **exact same OS stack** as production MPF v7.3 (Windows HWNDs, `.NET System.Windows.Forms`, Win32 `Edit`/`ComboBox`/`SysDateTimePick32`/`Button`, real `pywinauto` UIA, real mouse/keyboard focus, real `AutoScroll`). However, **simulator testing does not replace a final check on the live production binary**, because production MPF v7.3 may differ in:
1. Whether its left source panel uses a `RichTextBox`, a custom owner-drawn control, or an image/non-UIA surface requiring OCR fallback.
2. Exact production `ComboBox` styles (`DropDownList` vs owner-drawn / custom virtualized lists) and exact server-side option spellings.
3. Whether `Upload Member Profile Confirmation` is a child Form or an owned top-level Win32 `#32770` `MessageBox` HWND (ATLAS inspects both the target window and foreground modal HWND).
4. Live network/server latency (~34 s upload / ~32 s download observed in the reference video).
