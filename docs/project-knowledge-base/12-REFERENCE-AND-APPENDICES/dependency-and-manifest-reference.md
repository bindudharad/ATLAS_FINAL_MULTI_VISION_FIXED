# Dependency and Manifest Reference

**Document Purpose:** Exact reference for `requirements.txt`, `requirements-optional.txt`, `pyproject.toml`, and unlisted runtime imports verified in the codebase.  
**Implementation Status:** `VERIFIED`

---

## 1. `requirements.txt` (13 Core Dependencies)

| Package | Specifier | Platform Filter | Primary Usage |
| :--- | :--- | :--- | :--- |
| `pyautogui` | `>=0.9.54` | All | Interactive mouse/keyboard input (`atlas/act/mouse.py`) |
| `mss` | `>=9.0.0` | All | Fast screen/region capture (`atlas/vision/capture.py`) |
| `Pillow` | `>=10.0.0` | All | `ImageGrab`, DPI resize, PNG I/O, Tesseract input |
| `numpy` | `>=1.26.0` | All | Image arrays, pixel diffs, strided MD5 hashing |
| `loguru` | `>=0.7.2` | All | 9-sink rotating logging (`atlas/core/logging.py`) |
| `python-dotenv` | `>=1.0.0` | All | `.env` auto-loading (`atlas/config.py`) |
| `pywin32` | `>=306` | `platform_system == "Windows"` | Win32 GUI/process/hotkey APIs |
| `comtypes` | `>=1.2.0` | `platform_system == "Windows"` | COM UI Automation pattern interfaces |
| `pyperclip` | `>=1.8.2` | All | Clipboard read/paste (`atlas/act/clipboard.py`) |
| `rapidfuzz` | `>=3.6.0` | All | Fuzzy string scoring (`atlas/mapping/`) |
| `pydantic` | `>=2.0.0` | All | Declared in manifest (core models use stdlib `@dataclass`) |
| `requests` | `>=2.31.0` | All | Optional OpenAI/Gemini REST HTTP clients |
| `playwright` | `>=1.40.0` | All | CDP attachment & DOM automation (`atlas/target/web.py`, `atlas/web/`) |

---

## 2. `requirements-optional.txt` (OCR Fallback Extras)

| Package | Specifier | Status in File | Usage |
| :--- | :--- | :---: | :--- |
| `paddleocr` | `>=2.7.0` | Active | Primary local OCR (`PaddleOcrReader`) |
| `onnxruntime` | `>=1.17.0` | Active | Inference backend for PaddleOCR 3.x without `paddlepaddle` |
| `pytesseract` | `>=0.3.10` | Commented out | Alternative lightweight OCR (requires Tesseract OS binary) |

---

## 3. Additional Imported Packages Not Listed in `requirements.txt`

| Package | Imported By | Role |
| :--- | :--- | :--- |
| `pywinauto` | `atlas/observe/uia.py` | COM UI Automation wrapper (`Desktop`, `UIAElementInfo`, `IUIA`) |
| `opencv-python` (`cv2`) | `atlas/vision/preprocess.py`, `providers.py`, `debug.py`, `_analyze_video*.py` | Image preprocessing, contour heuristics, PNG base64 encode, debug box drawing |
| `psutil` | `atlas/vision/capture.py`, `atlas/web/browser_discovery.py`, `atlas/universal/detector.py` | Process enumeration & PID-to-executable lookup |
| `openpyxl` | `atlas/workflow/loop.py` (`_append_excel_row`) | Optional Excel workbook export (`WORKFLOW_EXCEL_PATH`) |

---

## 4. `pyproject.toml` Tooling Configuration

- **`[tool.ruff]`:** `line-length = 110`, `target-version = "py310"`, `extend-exclude = ["atlas/vision/ocr_engine.py"]`.
- **`[tool.ruff.lint]`:** `select = ["E", "F", "W", "I", "N", "B", "UP", "SIM"]`; `ignore = ["B008", "B024", "B027", "B904", "E501", "N802", "SIM105", "SIM108", "UP006", "UP007"]`.
- **`[tool.mypy]`:** `python_version = "3.10"`, `warn_unused_configs = true`, `ignore_missing_imports = true`, `files = ["atlas"]`.

---

## Related Documents

- [Technology Stack](../03-SYSTEM-ARCHITECTURE/technology-stack.md)
- [System Requirements & Installation](../10-INSTALLATION-AND-DEPLOYMENT/system-requirements-and-installation.md)
