# Third-Party Integrations and Evaluation Limitations

**Document Purpose:** Summarizes every external SDK, OS integration, and cloud API used by ATLAS AI, alongside honest technical limitations and model/evaluation boundaries.  
**Implementation Status:** `VERIFIED`

---

## 1. Third-Party Integrations Summary

| Integration | Type | Purpose | Optional? | Failure Behaviour | Source Reference |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Microsoft Win32 API & COM UIA** (`pywin32`, `comtypes`, `pywinauto`, `ctypes`) | OS Native | Window discovery, focus, DPI scaling, `PrintWindow`, `WH_MOUSE_LL`, `RegisterHotKey`, `WM_*` input, UIA control reading | Required on desktop | Graceful fallback from `mss` → `ImageGrab` → `PrintWindow`; `pyautogui` → Win32 `WM_*` | `atlas/observe/uia.py`, `window.py`, `atlas/act/mouse.py`, `atlas/vision/capture.py` |
| **Playwright (`playwright.sync_api`)** | Browser Automation | CDP attachment (`connect_over_cdp`) and fallback browser launch for `WebTarget` & `WebFormEngine` | Required for web mode | Only imported when web target is invoked | `atlas/target/web.py`, `atlas/web/form_engine.py` |
| **Chrome DevTools Protocol (CDP)** | Local HTTP/WS | Tab & version discovery on `127.0.0.1:{9222,9229,9230}` | Web attach-first | `cdp_available()` returns `False` after `1.5 s` timeout; falls back to `BROWSER_UIA` | `atlas/web/cdp.py`, `atlas/web/tabs.py` |
| **PaddleOCR / ONNX Runtime** | Local AI/OCR | Offline text recognition for owner-drawn panels and visual dropdowns | Optional | Cached failure flag `_engine_failed`; degrades to `NoopOcrReader` (`[]`) | `atlas/vision/ocr.py` |
| **Tesseract (`pytesseract`)** | Local OCR | Lightweight alternative OCR engine (`OCR_ENGINE=tesseract`) | Optional | Returns `[]` if binary/package missing | `atlas/vision/ocr.py` |
| **OpenCV (`cv2`) + NumPy + Pillow** | Vision/Image | Capture array processing, OCR preprocessing, contour detection, PNG encoding, visual box debug | Core (`cv2` optional) | `preprocess.py` returns unmodified array if `cv2` missing | `atlas/vision/` |
| **RapidFuzz** | String Matching | Fast C++ fuzzy scoring (`ratio`, `partial_ratio`, `token_sort_ratio`) | Core | Required for `SemanticMapper` & `UiaFieldMapBuilder` | `atlas/mapping/mapper.py`, `uia_map.py` |
| **OpenAI / DeepSeek REST API** | Cloud / Local HTTP | Optional VLM scene understanding and LLM recovery advice | Optional | `auto` mode degrades offline to `RuleVisionProvider` + deterministic recovery | `atlas/vision/providers.py`, `atlas/reason/provider.py` |
| **Google Gemini REST API** | Cloud HTTP | Optional Gemini VLM & LLM advisor | Optional | Requires explicit `VISION_PROVIDER=gemini` / `REASONING_PROVIDER=gemini` + key | `atlas/vision/providers.py`, `atlas/reason/provider.py` |
| **`openpyxl`** | Spreadsheet I/O | Optional per-record Excel export (`WORKFLOW_EXCEL_PATH`) | Optional | Logs error if unset/uninstalled (`not in requirements.txt`) | `atlas/workflow/loop.py` |

---

## 2. Evaluation Scope & Honest Technical Limitations

1. **Simulator vs. Production MPF v7.3 Binary:**
   - All `100.0%` desktop accuracy metrics (`3,800/3,800` Phase 1 UIA fields, `114/114` Phase 1 Visual-OCR fields, `114/114` full 38-field Mouse+Keyboard workflow fields) were measured on realistic local `.NET System.Windows.Forms` simulators (`tools/mpf_simulator/`).
   - The real production `MPF Form Filling Software (7.3)` executable was **not running on this development host**; therefore real-binary widget classes (`RichEdit` vs. static `Label`s vs. owner-drawn canvas), custom font OCR quirks, and production server latency remain **`PARTIALLY VERIFIED` / pending live operator run** (`python main.py mpf-read --title "MPF"`).
2. **CPU-Bound OCR Latency:** PaddleOCR runs with `use_gpu=False` on CPU, accounting for `~61.7%` of Visual-OCR-Only runtime (`1.15 s`/viewport, `5.82 s`/record warm). GPU/ONNX acceleration is not configured by default.
3. **VLM Schema Mismatch Risk:** As noted in `atlas/vision/providers.py`, `OpenAIVisionProvider.SCENE_PROMPT` asks for top-level element coordinates whereas `_parse_scene()` expects nested `bbox`/`box`/`bounds`; live VLM accuracy against remote OpenAI/DeepSeek/Gemini models was not benchmarked during local offline runs.
4. **No Cross-Session Persistence for `MethodLearner`:** Learned fastest web DOM methods reset when the process exits (`atlas/universal/learning.py`).

---

## 3. Related Documents

- [AI/ML Vision & Reasoning Architecture](./ai-ml-vision-and-reasoning-architecture.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
- [Test Results & Quality Gates](../09-TESTING-AND-QUALITY/test-results-and-quality-gates.md)
