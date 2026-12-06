# Maintenance, Logging, Monitoring and Backup Guide

**Document Purpose:** Operational runbook for monitoring ATLAS AI runs, interpreting its 9 rotating log files and telemetry artifacts, maintaining domain mappings, and backing up/recovering local state.  
**Implementation Status:** `VERIFIED`

---

## 1. Rotating Log Architecture (`atlas/core/logging.py`)

All log files live under `LOG_FOLDER` (default `logs/`), rotate automatically at **`10 MB`**, and retain for **`30 days`**:

| Log File | Level | Bound Logger | What to Inspect Here |
| :--- | :---: | :--- | :--- |
| `logs/atlas_{YYYY-MM-DD}.log` | `DEBUG` | Root `logger` | Full chronological trace across all subsystems |
| `logs/errors.log` | `ERROR+` | Root `logger` | All exceptions, failed validations, and unrecovered errors |
| `logs/actions.log` | `DEBUG` | `action_logger` | Mouse clicks, keystrokes, pastes, dropdown selections, retries |
| `logs/ocr.log` | `DEBUG` | `ocr_logger` | PaddleOCR/Tesseract calls, line counts, confidence scores |
| `logs/uia.log` | `DEBUG` | `uia_logger` | UIA tree walks, Win32 fast refreshes, scroll container states |
| `logs/timings.log` | `DEBUG` | `timing_logger` | `timed()` block durations and performance measurements |
| `logs/focus.log` | `DEBUG` | `focus_logger` | Foreground window switches and sandbox refocus attempts |
| `logs/verification.log` | `DEBUG` | `verification_logger` | `MATCH` / `MISMATCH` / `UNKNOWN` read-back evidence |
| `logs/watchdog.log` | `DEBUG` | `watchdog_logger` | Level-1 focus watchdog and Level-2 state-budget alerts |

---

## 2. Live Monitoring & Post-Run Telemetry Artifacts

- **Real-Time Monitoring:** Tkinter `Dashboard` (`atlas/dashboard.py`) displays current `AgentState`, record index, active field expected vs. observed values, confidence, verification status, completed/missing field counts, last 20 errors, and a 40-line rolling log.
- **Session Debug Artifacts (`debug/mpf/`):**
  - `start_control.json`, `field_map.json`, `uia_tree.json`, `window_tree.json`, `uia/*`
  - `validation_report_N.json`, `field_driven_perf.json`, `performance/run_metrics.json`
  - `focus_history.json`, `watchdog.json`, `verification_debug.json`, `failure.json`
  - `session/record.json`, `session/timeline.json`
- **Read-Only Health Snapshots:** Run `python main.py diagnose --title "MPF"` whenever an MPF software upgrade changes window titles, control IDs, or layout geometry.

---

## 3. Routine Maintenance Tasks

1. **Disk Cleanup:** Periodically clear `debug/` and `screenshots/` (especially on production workstations where screenshots capture sensitive member records and have no automatic purge timer).
2. **Updating MPF Field Aliases:** Edit `plugins/mpf/field_mapping.json` (`aliases`, `fields`, `automation_ids`) without modifying core code; validate changes by running:
   ```powershell
   python -m pytest -p no:asyncio tests/test_mpf_field_mapping_v73.py tests/test_mpf_source_reader_phase1.py -v
   ```
3. **Refreshing Dependencies:** Re-run `python main.py doctor` after any Python or Playwright upgrade.

---

## 4. Backup & Recovery

| Asset | Backup Priority | Backup / Restore Method |
| :--- | :---: | :--- |
| **`plugins/mpf/field_mapping.json`** | **Critical** | Version-controlled in Git; restore via `git checkout -- plugins/mpf/field_mapping.json` or release archive. |
| **`memory.db`** | **Medium** | Stop ATLAS, copy `memory.db` (plain SQLite file) to backup folder; restore by copying back. Rebuilds cleanly with empty tables if deleted. |
| **`.env`** | **Medium (Encrypted/Secure Only)** | Back up securely offline (never commit to Git); recreate from `.env.example` if lost. |
| **Optional Excel Output (`WORKFLOW_EXCEL_PATH`)** | **High (if enabled)** | Standard daily file backup outside the workspace. |

---

## 5. Related Documents

- [Troubleshooting](./troubleshooting.md)
- [Known Issues & Technical Debt](./known-issues-and-technical-debt.md)
- [Privacy & Data Handling](../08-SECURITY-AND-PRIVACY/privacy-and-data-handling.md)
