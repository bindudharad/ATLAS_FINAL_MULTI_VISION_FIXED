# Performance and Scalability

**Document Purpose:** Consolidates all measured, source-verified benchmark numbers across desktop MPF form filling, Phase 1 left-panel extraction, and web DOM automation, plus identified bottlenecks and scaling characteristics.  
**Implementation Status:** `VERIFIED` (exact figures from `reports/final_validation/phase1_source_benchmark.json`, `docs/PHASE1_SOURCE_READER_PERFORMANCE.md`, `docs/FINAL_IMPLEMENTATION_REPORT.md`, and `README.md`)

---

## 1. Verified Benchmark Summary

| Benchmark | Workload | Baseline (Before) | Optimized (After) | Measured Speedup | Accuracy |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Phase 1 Left-Panel Read (UIA RichTextBox)** | 10 live WinForms records (`380` fields) | `1,039.43 ms/rec` (`10` UIA scans) | **`6.50 ms/rec`** (`0` UIA scans, `0` OCR, `0` scrolls) | **`159.94×`** | `380 / 380` (`100.0%`) |
| **Phase 1 Left-Panel Read (Visual-OCR-Only)** | 3 live WinForms owner-drawn records (`114` fields, 0 UIA text) | `14.527 s/rec` (`16.80 s` init + `21.46 s` OCR) | **`7.484 s/rec` cold / `5.821 s/rec` warm** (`2.02 s` init + `13.85 s` OCR) | **`1.94×` cold / `2.50×` warm** | `114 / 114` (`100.0%`) |
| **Full 38-Field Mouse+Keyboard Desktop Workflow** | 3 live WinForms records (`114` fields) | `486.4 s` total (`~162.1 s/rec` legacy delays) | **`60.7 s` total** (`~20.2 s/rec`) | **`8.02×`** | `114 / 114` (`100.0%`) |
| **Web DOM Attach-Existing Engine** | Generic & React-style web forms (`run_universal_web.py`) | Target budget: `100–500 ms/field` | **`~40–55 ms/field`** (`0` new browser processes) | Beats target | Verified via DOM read-back |

---

## 2. Phase 1 Stage-Level Latency Breakdown (`phase1_source_benchmark.json`)

### UIA / RichTextBox Path (`6.50 ms/record` average)
| Stage | Avg Duration | Share |
| :--- | :---: | :---: |
| Win32 left-panel detection (`panel_detect_s`) | `3.127 ms` | `48.1%` |
| Unbounded `WM_GETTEXT` read (`uia_extract_s`) | `1.717 ms` | `26.4%` |
| 38-field record reconstruction (`reconstruct_s`) | `0.970 ms` | `14.9%` |
| 10-point validation (`validate_s`) | `0.636 ms` | `9.8%` |

### Owner-Drawn Visual-OCR-Only Path (`22.451 s` across 3 records)
- **PaddleOCR inference (`12` viewports, CPU `en_PP-OCRv3`):** `13.853 s` (`61.7%` — primary bottleneck; `~1.15 s`/viewport).
- **Scroll + stabilization + scroll-to-top (`18` wheel ops, `39` screenshots):** `4.462 s` (`19.9%` — `~1.49 s`/record).
- **One-time cached PaddleOCR model load:** `2.017 s` (`9.0%` amortized to `0 s` on records 2+).

---

## 3. Scalability Model & Constraints

1. **Single-Workstation Interactive Desktop Ceiling:** Desktop mouse/keyboard automation operates sequentially on one foreground Windows session (`1` active target window per workstation). Horizontal scaling requires multiple Windows workstations or Windows VMs (each running its own interactive GUI session).
2. **Long-Running Multi-Record Stability:**
   - `EventBus` bounds in-memory history to `500` events (`atlas/core/events.py`).
   - `Dashboard` bounds its queue to `2,000` events, rolling log to `40` lines, and error history to `20` entries (`atlas/dashboard.py`).
   - `MethodLearner` bounds per-field timing history to `50` entries (`atlas/universal/learning.py`).
   - `UiaBackend` caches scroll containers (`TTL 3 s`, max `16`) and dropdown options (`TTL 600 s`), clearing control caches on every scroll and record transition (`_invalidate_stale_state`).
   - **Unbounded Growth Watch Item:** `SceneAnalyzer._cache` (`atlas/vision/scene.py`) checks `cache_ttl=2.0 s` on lookup but does **not** enforce `cache_size=32` eviction, and `debug/`/`screenshots/` files accumulate on disk across hundreds of records if `WORKFLOW_LOG_SCREENSHOTS=true`.

---

## 4. Related Documents

- [Performance Optimization & Roadmap](../11-MAINTENANCE-AND-OPERATIONS/performance-optimization-and-roadmap.md)
- [OCR Preprocessing & Inference](../07-ALGORITHMS-AND-AI/ocr-preprocessing-and-inference.md)
- [Test Results & Quality Gates](./test-results-and-quality-gates.md)
