# Troubleshooting Guide

**Document Purpose:** Practical Symptom → Root Cause → Verified Resolution runbook covering real operational, desktop, DPI, OCR, browser, and test issues verified in ATLAS AI.  
**Implementation Status:** `VERIFIED`

---

## 1. Desktop Attachment & Focus Issues

| Symptom | Root Cause | Verified Resolution |
| :--- | :--- | :--- |
| **"No matching MPF window found" (exit code 1)** | Target window is closed, minimized without title match, or title differs from `"MPF"`. | Open MPF v7.3, check exact title via `python diagnose_mpf_attach.py --all`, and pass `--title "<substring>"` or use click-to-attach (`--attach`). |
| **Clicks or typing have no effect on elevated target window** | Windows UIPI blocks standard-privilege `SendInput`/`WM_*` messages into an elevated ("Run as Administrator") process. | Run PowerShell / ATLAS at the same Windows privilege level as the target MPF app. |
| **Agent pauses repeatedly with `"Focus lost. Waiting for MPF."`** | Another application stole foreground focus for `>= 10` sandbox watchdog ticks (`atlas/act/sandbox.py`). | Click back into the MPF window (auto-resumes) or press `Ctrl+Shift+R`. Check `debug/mpf/focus_history.json` to identify which window stole focus. |
| **Clicks land slightly off on 125% / 150% Windows scaling** | Mixed DPI between monitor scaling and 96-DPI WinForms apps. | Ensure `ensure_dpi_aware()` runs at startup (`atlas/act/mouse.py`) and avoid overriding Python executable DPI compatibility settings. |
| **Agent stops or pauses unexpectedly when dismissing a dropdown** | Global bare `ESC` hotkey (`atlas/act/hotkeys.py:76`) caught a programmatic `Escape` press during interactive desktop runs. | Press `Ctrl+Shift+R` to resume; see `SEC-05` / `KNOWN-04` in [Known Issues & Technical Debt](./known-issues-and-technical-debt.md). |

---

## 2. Source Extraction, Dropdown & Scroll Issues

| Symptom | Root Cause | Verified Resolution |
| :--- | :--- | :--- |
| **`mpf-read` reports missing or unrecognized labels on live MPF** | Live MPF v7.3 uses a previously unseen spelling typo or label variant. | Inspect `debug/mpf_live_check/record_1.json` (`extra_pairs` and `validation.missing_required`), then add the variant alias to `plugins/mpf/field_mapping.json` (and `_EXTENDED_LABEL_TO_SCHEMA` if needed). |
| **Visual-OCR mode takes `~15+ s` on first run** | One-time PaddleOCR `en_PP-OCRv3` model download/load on CPU (`~2 s` cached after download). | Allow first run to cache weights under `~/.paddleocr/`; subsequent records reuse the process-cached `PaddleOcrReader` (`~5.8 s/rec` warm). |
| **Sensitive dropdown (`Cast`, `Sub Cast`, `Education`, etc.) fails instead of picking similar item** | Intentional `SENSITIVE_DROPDOWN_TOKENS` safety guard forbids fuzzy option guessing when the exact normalized value is absent (`atlas/act/controls.py:34`). | Verify the source spelling matches the dropdown catalog or check dependent parent dropdown (`Cast` must be selected before `Sub Cast` populates). |
| **Right-panel scroll wheel changes a ComboBox instead of scrolling the form** | ComboBox retained focus when scrolling in legacy/hybrid mode. | Keep default `ATLAS_INPUT_MODE=mouse_keyboard` so `PanelScroller._focus_wheel` positions cursor at left margin `(left+4, center_y)` without clicking. |
| **Submission blocked with `mapping_coverage < 0.95` or blockers** | Fewer than 95% of left-panel source fields mapped to right controls, or a field ended in `FAILED` / `FILLED` (`UNKNOWN`). | Inspect `debug/mpf/validation_report_N.json` and `debug/mpf/field_map.json`, or run `python main.py diagnose --title "MPF"`. |

---

## 3. Web, CDP & Test Execution Issues

| Symptom | Root Cause | Verified Resolution |
| :--- | :--- | :--- |
| **`AttachFirstError` / refuses to launch browser** | No running Chrome/Edge with `--remote-debugging-port` found and `AUTO_LAUNCH_TARGET=false` (by design). | Start browser with `--remote-debugging-port=9222` (matching `CDP_PORTS`) OR pass `--web` explicitly OR set `AUTO_LAUNCH_TARGET=true`. |
| **`pytest` crashes immediately during test collection** | Host `pytest-asyncio` plugin incompatibility. | Always invoke pytest with `-p no:asyncio`: `python -m pytest -p no:asyncio tests/`. |
| **`python main.py doctor` exits 1 even when core deps are installed** | Optional modules (`cv2`, `paddleocr`, `playwright`) missing (`main.py:243` folds optional results into overall `ok`). | Install optional packages (`pip install -r requirements-optional.txt` + `pip install opencv-python` + `python -m playwright install chromium`) or inspect which line failed. |
| **Excel export (`--excel`) fails** | `openpyxl` is not listed in `requirements.txt`. | Run `pip install openpyxl`. |

---

## 4. Related Documents

- [Known Issues & Technical Debt](./known-issues-and-technical-debt.md)
- [Maintenance, Logging & Monitoring](./maintenance-logging-and-monitoring.md)
- [Running & Packaging Guide](../10-INSTALLATION-AND-DEPLOYMENT/running-and-packaging-guide.md)
