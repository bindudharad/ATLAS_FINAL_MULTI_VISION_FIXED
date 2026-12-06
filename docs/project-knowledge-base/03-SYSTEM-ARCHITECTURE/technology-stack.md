# Technology Stack

**Document Purpose:** Catalogs every verified language, framework, runtime library, OS subsystem, and developer tool actually used by ATLAS AI, grounded strictly in `requirements.txt`, `requirements-optional.txt`, `pyproject.toml`, and source imports.  
**Implementation Status:** `VERIFIED`

---

## 1. Languages & Runtimes

| Technology | Version / Requirement | Role in Project | Source Evidence |
| :--- | :--- | :--- | :--- |
| **Python** | `>= 3.10` (verified on `3.10.11` locally) | Entire `atlas/` agent, `plugins/`, CLI, `tests/`, benchmark & report scripts | `pyproject.toml:3,22`, `main.py` (`cmd_doctor`) |
| **PowerShell + .NET WinForms** | Windows PowerShell (`-STA`, `System.Windows.Forms`, `System.Drawing`) | Native desktop MPF simulators (`mpf_sim_app.ps1`, `source_sim_app.ps1`) and validation runner (`validate_all.ps1`) | `tools/mpf_simulator/`, `scripts/validate_all.ps1` |
| **JavaScript / HTML / CSS** | Vanilla ES6 (page-evaluated via Playwright) | DOM form discovery (`_DISCOVER_JS`, `_INSPECT_JS`, `field_fingerprint_js`) and bundled test web apps (`index.html`, `react_page.html`) | `atlas/web/form_engine.py`, `atlas/target/web.py`, `tests/web_apps/universal_form/` |
| **SQL (SQLite)** | Stdlib `sqlite3` | Persistent alias and metadata storage (`memory.db`) | `atlas/memory/store.py` |

---

## 2. Core Dependencies (`requirements.txt`)

| Package | Specifier | Actual Usage | Key Modules |
| :--- | :--- | :--- | :--- |
| **`pyautogui`** | `>=0.9.54` | OS-level interactive mouse, wheel, keyboard, and hotkey input (`FAILSAFE=False`, `PAUSE=0.0`) | `atlas/act/mouse.py` |
| **`mss`** | `>=9.0.0` | High-speed primary screen & region capture | `atlas/vision/capture.py`, `atlas/diagnostics.py` |
| **`Pillow` (`PIL`)** | `>=10.0.0` | `ImageGrab` capture fallback, DPI `BILINEAR` resizing, PNG saving, Tesseract input | `atlas/vision/capture.py`, `atlas/vision/ocr.py` |
| **`numpy`** | `>=1.26.0` | RGB image arrays `(H, W, 3)`, pixel-diff stabilization, strided MD5 perceptual hashing | `atlas/vision/capture.py`, `scene.py`, `atlas/act/controls.py`, `atlas/understanding/mpf_source_reader.py` |
| **`loguru`** | `>=0.7.2` | Structured rotating logging across main, error, and 7 category log files | `atlas/core/logging.py` |
| **`python-dotenv`** | `>=1.0.0` | Automatic `.env` loading at `atlas/config.py` import time | `atlas/config.py:19` |
| **`pywin32`** | `>=306` (Windows) | `win32gui`, `win32con`, `win32api`, `win32process` for window enum, focus, `RegisterHotKey`, Win32 messaging | `atlas/observe/window.py`, `atlas/act/mouse.py`, `atlas/act/hotkeys.py`, `atlas/act/sandbox.py` |
| **`comtypes`** | `>=1.2.0` (Windows) | COM UI Automation interfaces (`IUIAutomationValuePattern`, `ScrollPattern`, `SelectionItemPattern`) | `atlas/observe/uia.py` |
| **`pyperclip`** | `>=1.8.2` | Clipboard read/write with sentinel-guarded focused-field read-back & long-text paste | `atlas/act/clipboard.py` |
| **`rapidfuzz`** | `>=3.6.0` | Fuzzy string matching (`ratio`, `partial_ratio`, `token_sort_ratio`) in semantic & hybrid mapping | `atlas/mapping/mapper.py`, `atlas/mapping/uia_map.py` |
| **`pydantic`** | `>=2.0.0` | Listed in `requirements.txt` *(note: core data models in `atlas/` use stdlib `@dataclass` rather than `BaseModel`)* | `requirements.txt:12` |
| **`requests`** | `>=2.31.0` | Outbound REST HTTP calls to OpenAI-compatible and Gemini VLM/LLM APIs | `atlas/vision/providers.py`, `atlas/reason/provider.py` |
| **`playwright`** | `>=1.40.0` | Sync Playwright API for CDP attachment (`connect_over_cdp`), browser launch, DOM actions & verification | `atlas/target/web.py`, `atlas/web/form_engine.py`, `run_universal_web.py` |

---

## 3. Additional Libraries Imported in Source (Beyond `requirements.txt`)

> **Important Packaging Discovery (`VERIFIED`):** The following third-party libraries are imported by source modules (typically with graceful `try/except ImportError` guards) and should be installed in the environment when those features are used:

| Package | Where Imported | Manifest Status | Behaviour If Absent |
| :--- | :--- | :--- | :--- |
| **`pywinauto`** | `atlas/observe/uia.py` (`Desktop`, `UIAElementInfo`, `IUIA`) | Not listed in `requirements.txt` | Required for COM UI Automation backend (`UiaBackend`) |
| **`opencv-python` (`cv2`)** | `atlas/vision/preprocess.py`, `providers.py`, `debug.py`, `_analyze_video.py` | Checked as optional in `main.py doctor` | Preprocessing/rule-vision/PNG base64 encoding degrade gracefully or skip |
| **`psutil`** | `atlas/vision/capture.py`, `atlas/web/browser_discovery.py`, `atlas/universal/detector.py` | Not listed in `requirements.txt` | Falls back safely (executable lookup returns `""`; browser discovery degrades) |
| **`paddleocr` & `onnxruntime`** | `atlas/vision/ocr.py` (`PaddleOcrReader`) | Listed in `requirements-optional.txt` | Falls back to `NoopOcrReader` / empty OCR list |
| **`pytesseract`** | `atlas/vision/ocr.py` (`TesseractOcrReader`) | Commented in `requirements-optional.txt` | Only used if `OCR_ENGINE=tesseract` |
| **`openpyxl`** | `atlas/workflow/loop.py` (`_append_excel_row`) | Not listed in `requirements.txt` | Only needed when `WORKFLOW_EXCEL_PATH` / `--excel` is set |
| **`tkinter`** | `atlas/dashboard.py`, `atlas/overlay.py` | Python standard library on Windows | HUD disabled gracefully if unavailable |

---

## 4. Development, Static Analysis & Testing Tools

| Tool | Config / Usage | Evidence |
| :--- | :--- | :--- |
| **`pytest`** | Always run with `-p no:asyncio` on this host to avoid `pytest-asyncio` collection crash | `tests/`, `scripts/validate_all.ps1` |
| **`ruff`** | `line-length = 110`, `target-version = "py310"`, rules `E, F, W, I, N, B, UP, SIM` | `pyproject.toml:1-19` |
| **`mypy`** | `python_version = "3.10"`, `ignore_missing_imports = true`, `files = ["atlas"]` | `pyproject.toml:21-25` |
| **Git** | Version control (`main` branch, `atlas_final` & `origin` remotes) | `.gitignore`, `.git/` |

---

## 5. Related Documents

- [System Requirements & Installation](../10-INSTALLATION-AND-DEPLOYMENT/system-requirements-and-installation.md)
- [Dependency & Manifest Reference](../12-REFERENCE-AND-APPENDICES/dependency-and-manifest-reference.md)
- [Third-Party Integrations & Limitations](../07-ALGORITHMS-AND-AI/third-party-integrations-and-limitations.md)
