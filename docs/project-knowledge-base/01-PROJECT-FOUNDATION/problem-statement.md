# Problem Statement

**Document Purpose:** Explains the exact operational and technical problems ATLAS AI was built to solve, grounded in the reference video analysis and existing repository audits.  
**Implementation Status:** `VERIFIED` (evidenced in `docs/VIDEO_WORKFLOW_ANALYSIS.md`, `docs/VIDEO_SCROLL_ANALYSIS.md`, `docs/VIDEO_DROPDOWN_ANALYSIS.md`, `docs/PHASE1_SOURCE_READER_AUDIT.md`, `CURRENT_BOTTLENECK_MAP.md`)

---

## 1. Business & Operational Problem

Operators using **MRJ Associates — MPF Form Filling Software (7.3)** must repeatedly transcribe **38 structured fields across 5 sections** (`Member Basic Information`, `Religious and Astro Information`, `Physical and Habits Information`, `Family Information`, and `Education and Career Information`) from a scrollable left-hand source pane into a scrollable right-hand desktop form, then confirm upload, wait for server download, and repeat for the next record under a shift timer.

Manual data entry in this workflow suffers from:
1. **High per-record time and fatigue:** The reference screen recording (`Screen Recording 2026-12-05 213235.mp4`, `393.9 s`) demonstrates repetitive scrolling, searching through 30–140-item dropdown catalogs (states, districts, castes, sub-castes, educations, heights, weights), and manual date selection across 26 comboboxes, 10 textboxes, 1 read-only textbox, and 1 date picker per record.
2. **Error-prone confusable labels and options:** Real MPF forms contain label typos (`Genlder`, `SubCast`, `Cast`), five visually similar section codes (`MBI Code`, `RAI Code`, `PHI Code`, `FAI Code`, `ECI Code`), and nearly identical dropdown options (`Ezhava` vs. `Ezhuthachan`, `D.Arch` vs. `DCA`, `Fakir` vs. `Faqir`).
3. **Strict submission risk:** Uploading an incomplete or mismatched record to the production MPF server cannot easily be undone, requiring high-confidence field verification and optional human approval before clicking **Upload Details**.

---

## 2. Technical Automation Problems Solved by ATLAS AI

Standard RPA or macro scripts fail on MPF v7.3 and modern desktop/web forms due to seven specific technical obstacles verified in this repository:

| # | Technical Problem | Why Naive Scripts Fail | How ATLAS AI Addresses It | Source Reference |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Split-panel scrolling & off-viewport fields** | Both left source and right form clip content below the fold; scrolling while a ComboBox has focus hijacks the wheel and corrupts dropdown selections. | `MpfSourceReader` reads full left-panel text via `WM_GETTEXTLENGTH` (0 scrolls) or adaptive left-clipped wheel OCR; `PanelScroller._focus_wheel` positions at left margin `(left+4, center_y)` without clicking. | `atlas/understanding/mpf_source_reader.py`, `atlas/workflow/scroller.py` |
| **2** | **UI chrome contamination** | Surrounding panels (`Project Details`, `Shift Details`, countdown timers `01:45:22`, section banners, buttons) pollute OCR and UIA text dumps. | `NOISE_LABELS_EXACT`, `NOISE_SECTION_HEADERS`, `NOISE_PHRASE_FRAGMENTS`, and `is_noise_label()` filter chrome at every extraction boundary. | `atlas/mapping/uia_map.py`, `atlas/core/record_builder.py` |
| **3** | **Slow repeated UIA/OCR scans** | Full COM UIA tree walks take `~1.04 s` per scan, and uncached PaddleOCR initialization takes `~5–16 s`, creating severe per-record latency. | Win32 `refresh_win32_nodes()` (`~6 ms`), `_win32_full_text()` (`~1.7 ms`), process-cached `PaddleOcrReader`, and `SceneAnalyzer` MD5 TTL cache. | `atlas/observe/uia.py`, `atlas/understanding/mpf_source_reader.py`, `atlas/vision/ocr.py` |
| **4** | **Complex dropdowns & cascading dependencies** | Long non-searchable lists, upward-opening popups near screen bottom, and dependent fields (`Cast -> Sub Cast`, `Country -> State -> City`) fail simple typing or single-shot selection. | Multi-tier `ControlEngine.select_option`, `VisualDropdownNavigator` (downward + upward OCR scroll), `SENSITIVE_DROPDOWN_TOKENS` exact-match guard, and `_wait_target_enabled()` backoff. | `atlas/act/controls.py`, `atlas/workflow/loop.py` |
| **5** | **DPI scaling & locked Windows sessions** | Mixed monitor DPI (e.g., 125% desktop vs. 96 DPI WinForms) shifts popup coordinates; locked sessions return black `mss` frames and drop `SendInput`. | `ensure_dpi_aware()`, `GetDpiForWindow`/`GetDpiForMonitor` scaling in `PrintWindow` & `option_bbox`, and automatic Win32 `WM_*` message dispatch when `GetForegroundWindow() == 0`. | `atlas/act/mouse.py`, `atlas/vision/capture.py`, `atlas/observe/uia.py` |
| **6** | **False failures vs. true mismatches** | Treating a transient clipboard/OCR read failure the same as a wrong value triggers destructive overwrite loops. | `VerificationEngine` separates `MATCH`, `MISMATCH`, and `UNKNOWN`, running read-only recovery before escalating and never retrying writes on `UNKNOWN`. | `atlas/act/verification.py`, `atlas/act/executor.py` |
| **7** | **Duplicate browser/app launches** | Blindly calling Playwright `launch()` or spawning a second desktop app breaks authenticated user sessions. | `AttachFirstManager` + `RestartPolicy` (`AUTO_LAUNCH_TARGET=false`) attach to existing windows or CDP tabs (`9222/9229/9230`) first. | `atlas/universal/attach.py`, `atlas/universal/restart_policy.py` |

---

## 3. Related Documents

- [Project Overview](./project-overview.md)
- [Project Objectives](./project-objectives.md)
- [Performance & Scalability](../09-TESTING-AND-QUALITY/performance-and-scalability.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
