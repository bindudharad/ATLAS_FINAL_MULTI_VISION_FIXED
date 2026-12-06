# ATLAS AI — Phase 1 Left-Panel Source Reader Performance Report

**Generated:** 2026-12-06  
**Benchmark Script:** `tools/mpf_simulator/source_panel/benchmark_phase1.py`  
**Raw Measured Data:** `reports/final_validation/phase1_source_benchmark.json`  
**Target Under Test:** Native `.NET System.Windows.Forms` MPF v7.3 Left Source Panel Simulator (`tools/mpf_simulator/source_panel/source_sim_app.ps1`)  
**Important Scope Note:** All measurements below were executed live on this Windows host (`125%` display scaling, Python 3.10.11) against the native WinForms left-panel simulator in both UIA-accessible and owner-drawn Visual-OCR-Only modes. The protected production `MPF Form Filling Software (7.3)` binary was not running on this machine during benchmarking.

---

## 1. Executive Summary

| Benchmark Mode | Metric | Previous Implementation | New `MpfSourceReader` | Measured Speedup | Accuracy |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **UIA / RichTextBox** (10 live records, 380 fields) | Avg extraction time / record | `1,039.43 ms` | **`6.50 ms`** | **`159.94×` faster** | `380 / 380` (`100.0%`) |
| **UIA / RichTextBox** | Full UIA tree scans (10 records) | `10` | **`0`** | Eliminated | `100.0%` |
| **UIA / RichTextBox** | Scroll operations / OCR calls | `0 / 0` | **`0 / 0`** | Zero overhead | `100.0%` |
| **Owner-Drawn Visual-OCR-Only** (3 live records, 114 fields, 0 UIA text) | Avg time / record (incl. cold init) | `14.527 s` | **`7.484 s`** | **`1.94×` faster** | `114 / 114` (`100.0%`) |
| **Owner-Drawn Visual-OCR-Only** | Warm avg time / record (rec 2–3) | `14.527 s` | **`5.821 s`** | **`2.50×` faster** | `100.0%` |
| **Owner-Drawn Visual-OCR-Only** | PaddleOCR initialization time | `16.798 s` (re-init each record) | **`2.017 s`** (cached once) | **`8.33×` faster** | `100.0%` |
| **Owner-Drawn Visual-OCR-Only** | OCR inference total (3 records) | `21.455 s` (`preprocess=True`) | **`13.853 s`** (`preprocess=False`) | **`1.55×` faster** | `100.0%` |

---

## 2. Benchmark A — UIA / Win32 RichTextBox Left Panel (10 Live Records, 380 Fields)

### Previous Implementation (`UiaMapper.build()` + full UIA tree walk)
- **Window attach:** `0.1 ms`
- **Total extract time (10 records):** `10.3943 s` (`11.4617 s` wall incl. simulator record reload)
- **Average per record:** `1,039.43 ms`
- **Full UIA tree scans:** `10` (every record performed a full COM `descendants()` + `scroll_containers()` scan)
- **Matched fields:** `380 / 380` (`100.0%`)

### New `MpfSourceReader` (Channel 1: Direct Win32 `WM_GETTEXTLENGTH` + `WM_GETTEXT`)
- **Window attach:** `0.1 ms`
- **Total extract time (10 records):** `0.0650 s` (`0.9078 s` wall incl. simulator record reload)
- **Average per record:** **`6.50 ms`**
- **Full UIA tree scans:** `0`
- **OCR calls:** `0`
- **Scroll operations:** `0`
- **Matched fields:** `380 / 380` (`100.0%`)
- **Speedup vs. previous implementation:** **`159.94×`**

#### Stage-by-Stage Breakdown (Average per Record)

| Stage | Avg Time (ms) | Share of Total |
| :--- | :---: | :---: |
| Left-panel HWND & boundary detection (`panel_detect_s`) | `3.127 ms` | `48.1%` |
| Unbounded Win32 text extraction (`uia_extract_s`) | `1.717 ms` | `26.4%` |
| Structured 38-field record reconstruction (`reconstruct_s`) | `0.970 ms` | `14.9%` |
| 10-point completeness & schema validation (`validate_s`) | `0.636 ms` | `9.8%` |
| **Total (`total_s`)** | **`6.500 ms`** | **`100%`** |

> **Why it is `159.94×` faster:** Instead of walking the full COM UI Automation tree on every record (~`1.04 s` per scan), `MpfSourceReader.detect_left_panel()` uses a native Win32 `EnumChildWindows` pass (`3.13 ms`) to locate the exact left source HWND (`RichEdit20W` / left panel) and right-panel X boundary, then reads the entire multi-section text buffer directly via `WM_GETTEXTLENGTH` + `WM_GETTEXT` (`1.72 ms`) — retrieving all 38 fields below the fold without scrolling, screenshotting, or invoking COM UIA.

---

## 3. Benchmark B — Owner-Drawn Visual-OCR-Only Scrolled Panel (3 Live Records, 114 Fields)

This mode tests the worst-case production scenario where the target application renders the left panel using custom GDI+ painting with **zero** UIA text nodes and **zero** Win32 `WM_GETTEXT` text, requiring real mouse-wheel scrolling inside the left panel, real screenshots, and real PaddleOCR inference.

### Previous OCR Pipeline (Uncached `PaddleOcrReader(preprocess=True)` + Naive Fixed Scroll)
- **Total time (3 records):** `43.581 s`
- **Average per record:** `14.527 s`
- **OCR initialization total:** `16.798 s` (model reloaded repeatedly)
- **OCR inference total:** `21.455 s` (`preprocess=True` OpenCV grayscale/upscale/CLAHE overhead)
- **Screenshots taken:** `12`
- **Scroll operations:** `9`

### New `MpfSourceReader` (Channel 3: Cached `PaddleOcrReader(preprocess=False)` + Adaptive Left-Panel Scroll + Stabilization)
- **Total time (3 records):** **`22.451 s`** (`1.94×` faster overall)
- **Average per record (including cold model load):** **`7.484 s`**
- **Warm average per record (records 2 & 3):** **`5.821 s`** (`2.50×` faster)
- **OCR initialization total:** **`2.017 s`** (loaded once, cached across records)
- **OCR inference total:** **`13.853 s`** (`12` OCR viewport calls across 3 records = `4` viewports/record, avg `1.15 s`/viewport on CPU)
- **Scroll + pixel-diff stabilization + scroll-to-top total:** `4.462 s` (`1.49 s`/record across `18` total wheel operations: `3` down + `3` up per record)
- **Screenshots taken:** `39` (`12` OCR captures + stabilization/bottom-detection probes via `mss`/`PrintWindow`)
- **Matched fields:** **`114 / 114` (`100.0%`)**
- **Right-panel touches / right-panel mouse wheels:** **`0 / 0`**

---

## 4. Slowest Operations & Remaining Optimization Headroom

1. **CPU PaddleOCR Recognition (`13.853 s` across 12 viewports = `61.7%` of Visual-OCR runtime):**
   - `en_PP-OCRv3` runs on CPU (`use_gpu=False`) with `dt_boxes` taking `~0.10 s` and `rec_res` taking `~0.60–1.10 s` per viewport crop (`12–17` text lines).
   - **Already optimized in Phase 1:** Cached singleton OCR instance (`16.8 s` → `2.0 s`), disabled redundant OpenCV preprocessing (`preprocess=False`, cutting inference by `35.4%`), and cropped strictly to the detected left-panel bounding box.
   - **Future option (if real MPF is OCR-only):** Enabling ONNX Runtime / GPU acceleration or parallel line recognition could reduce warm OCR time below `2.5 s/record`.
2. **Scroll Stabilization & Bottom-Detection Probes (`4.462 s` across 3 records = `19.9%` of Visual-OCR runtime):**
   - Each wheel scroll polls up to 2–3 frames (`~60 ms` apart) for pixel stability plus 1 extra probe at the bottom to prove end-of-panel, followed by smooth scroll-to-top restoration.
   - **Why kept:** Skipping stabilization risks capturing mid-scroll torn frames; `1.49 s/record` is an intentional reliability guardrail that guarantees `100.0%` field completeness and zero skipped middle rows.
3. **Win32 Panel Detection (`3.127 ms` on UIA path):**
   - Already sub-4 ms and re-checks the live window geometry safely on every record so window moves or resizes never rely on stale coordinates.

---

## 5. Reproduction Command

```powershell
python -m tools.mpf_simulator.source_panel.benchmark_phase1 --uia-records 10 --ocr-records 3 --output reports/final_validation/phase1_source_benchmark.json
```
