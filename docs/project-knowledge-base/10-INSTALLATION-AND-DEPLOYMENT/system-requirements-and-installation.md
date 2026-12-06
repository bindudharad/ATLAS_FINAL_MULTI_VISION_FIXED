# System Requirements and Installation Guide

**Document Purpose:** Exact hardware, OS, Python, and dependency installation instructions verified against `requirements.txt`, `requirements-optional.txt`, `pyproject.toml`, and `main.py doctor`.  
**Implementation Status:** `VERIFIED`

---

## 1. System Prerequisites

| Requirement | Verified Minimum / Target | Notes |
| :--- | :--- | :--- |
| **Operating System** | Windows 10 or Windows 11 (64-bit) | Required for Win32/COM UIA desktop automation, `WH_MOUSE_LL`, `PrintWindow`, `RegisterHotKey`, and `.NET WinForms` simulators. |
| **Python** | Python `3.10+` (verified on `3.10.11`) | Checked by `python main.py doctor`; `pyproject.toml` targets `py310`. |
| **Windows PowerShell** | Built-in Windows PowerShell 5.1+ (`-STA`) | Required for `tools/mpf_simulator/*.ps1` and `scripts/validate_all.ps1`. |
| **Display & DPI** | Any standard desktop scaling (`100%`, `125%`, `150%`, etc.) | `ensure_dpi_aware()` enables per-monitor DPI awareness (`PROCESS_PER_MONITOR_DPI_AWARE`). |
| **RAM / CPU** | 4+ GB RAM (8+ GB recommended if running PaddleOCR locally) | PaddleOCR `en_PP-OCRv3` runs on CPU (`use_gpu=False`) and downloads models into `~/.paddleocr/`. |

---

## 2. Step-by-Step Installation (Windows PowerShell)

```powershell
# 1. Clone the repository
git clone --branch main https://github.com/bindudharad/ATLAS_FINAL_MULTI_VISION_FIXED.git
cd ATLAS_FINAL_MULTI_VISION_FIXED

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install core dependencies
pip install -r requirements.txt

# 4. Install optional OCR engines (recommended for visual dropdowns & OCR-only panels)
pip install -r requirements-optional.txt

# 5. Install additional runtime packages imported by desktop UIA / CV / browser discovery / Excel export
#    (Verified in codebase audit as imported outside requirements.txt)
pip install pywinauto opencv-python psutil openpyxl

# 6. Install Chromium browser for Playwright (only needed for --web / run_universal_web.py)
python -m playwright install chromium

# 7. Create local .env from template (optional — works offline out of the box)
Copy-Item .env.example .env

# 8. Verify installation health
python main.py doctor
```

---

## 3. What `python main.py doctor` Checks (`main.py:209-245`)

1. Python version `>= 3.10`.
2. Core module imports: `numpy`, `PIL`, `mss`, `loguru`, `rapidfuzz`, `requests`, `dotenv`, `win32gui`, `pyautogui`, `pyperclip`.
3. Optional module imports: `cv2`, `paddleocr`, `playwright` *(note: `cmd_doctor` currently treats optional check failures as setting overall `ok = False` at `main.py:243`)*.
4. Screen resolution via `pyautogui.size()`.

---

## 4. Related Documents

- [Environment & Database Configuration](./environment-and-database-configuration.md)
- [Running & Packaging Guide](./running-and-packaging-guide.md)
- [Dependency & Manifest Reference](../12-REFERENCE-AND-APPENDICES/dependency-and-manifest-reference.md)
