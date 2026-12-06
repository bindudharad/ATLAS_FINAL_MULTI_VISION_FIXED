# OCR Preprocessing and Inference

**Document Purpose:** Documents local OCR engine wrapping (`atlas/vision/ocr.py`), OpenCV image preprocessing (`atlas/vision/preprocess.py`), visual OCR dropdown navigation (`VisualDropdownNavigator`), and verified CPU performance characteristics.  
**Implementation Status:** `VERIFIED`

---

## 1. OCR Engine Abstraction (`atlas/vision/ocr.py`)

`create_ocr_reader(config=None)` maintains a process-level cache (`_READER_CACHE`) keyed by `(config.engine, config.lang)` so heavy model initialization happens **once per process** rather than once per record:

| Class | `OCR_ENGINE` | Backend & Invocation | Result Parser |
| :--- | :--- | :--- | :--- |
| **`PaddleOcrReader`** | `"paddle"` (default) | Lazy `_ensure_engine()` tries `PaddleOCR(lang=..., engine="onnxruntime")` → `PaddleOCR(lang=...)` → `PaddleOCR()`; caches failures in `_engine_failed` so broken installs fail fast once. Calls `engine.ocr(bgr, cls=True)` or PaddleOCR v3 `engine.predict(bgr)`. | Handles both PaddleOCR v3 dicts (`rec_texts`, `rec_scores`, `rec_polys`) and v2 page lists (`[[quad, (text, score)], ...]`). Filters by `score >= confidence_threshold`. |
| **`TesseractOcrReader`** | `"tesseract"` | Calls `pytesseract.image_to_data(pil, lang=config.lang, output_type="dict")` (requires external Tesseract OS binary). | Converts `float(conf) / 100.0`, filters by `>= confidence_threshold`. |
| **`NoopOcrReader`** | `"none"` (or unrecognized) | No-op stub. | Always returns `[]`. |

---

## 2. OpenCV Preprocessing Pipeline (`atlas/vision/preprocess.py`)

Used when `OCR_PREPROCESS=true` (default in `OcrConfig`); intentionally **disabled** (`preprocess=False`) in `MpfSourceReader` Channel 3 where clean native desktop screenshots already render sharp text, cutting OCR inference latency by `35.4%` (`21.455 s → 13.853 s` across 3 benchmark records).

Every stage is pure OpenCV, validates `_is_safe_shape` (`>= 4×4`), and catches all errors to return the original array unchanged:

```mermaid
flowchart LR
    RGB["Input RGB Array"] --> GRAY["to_gray()<br/>cv2.COLOR_RGB2GRAY"]
    GRAY --> DEN["denoise()<br/>fastNlMeansDenoising(h=10,7,21)<br/>fallback: medianBlur(3)"]
    DEN --> CLAHE["enhance_contrast()<br/>CLAHE(clipLimit=2.0, tile=8x8)"]
    CLAHE --> DESK["deskew(max_angle=8.0)<br/>Canny(50,150) + HoughLinesP<br/>warpAffine(INTER_CUBIC, BORDER_REPLICATE)"]
    DESK --> OUT["Preprocessed Grayscale -> 3ch BGR for PaddleOCR"]
```

---

## 3. Where Local OCR Is Invoked at Runtime

1. **Phase 1 Left-Panel Fallback (`MpfSourceReader._extract_ocr_scrolled_channel`):** Triggered ONLY when Channel 1 (`WM_GETTEXT`) and Channel 2 (Win32 child statics / UIA) produce incomplete or empty text (e.g., owner-drawn GDI+ or image panels). Uses `PaddleOcrReader(preprocess=False, confidence_threshold=0.35)` with 4×-downsampled MD5 frame deduplication.
2. **Visual Dropdown Selection (`VisualDropdownNavigator` in `atlas/act/controls.py`):** Captures cropped popup bounding boxes (both downward and upward), runs OCR via injected reader, matches `exact_option_match(line, expected)`, clicks the option's screen coordinates, or wheel-scrolls up to 25 steps (`stall_limit=2`).
3. **Verification Fallback (`VisionVerifier` in `atlas/act/verify.py`):** Runs `Assistant._read_region_ocr(bbox)` only if higher-priority `UiaValueVerifier` fails to confirm a desktop field. On empty read, waits `0.35 s` (`_EMPTY_RECAPTURE_DELAY`) and recaptures once, stripping trailing dropdown chevrons (`v`/`|`) via `normalize_ocr_text()`.
4. **Offline Rule Vision (`RuleVisionProvider`):** Attaches OCR text labels to OpenCV-detected form rectangles when no VLM API key is configured.

---

## 4. Verified OCR Performance & Accuracy Facts

From `reports/final_validation/phase1_source_benchmark.json` (executed live on Windows CPU with `en_PP-OCRv3`, `use_gpu=False`):
- **One-time cached initialization:** `2.017 s` (down from `16.798 s` when uncached across 3 records — `8.33×` faster).
- **Per-viewport inference:** `dt_boxes` `~0.10 s` + `rec_res` `~0.60–1.10 s` per `12–17` lines (`1.15 s` average per viewport; `4` viewports per 38-field record).
- **Warm Visual-OCR-Only total per 38-field record:** **`5.821 s/record`** at **`114 / 114` (`100.0%`)** verified field accuracy.

---

## 5. Related Documents

- [AI/ML Vision & Reasoning Architecture](./ai-ml-vision-and-reasoning-architecture.md)
- [Data Processing & Source Extraction Pipeline](./data-processing-and-source-extraction-pipeline.md)
- [Performance & Scalability](../09-TESTING-AND-QUALITY/performance-and-scalability.md)
