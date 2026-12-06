# System Context

**Document Purpose:** Defines ATLAS AI's system boundary and every external actor, operating system subsystem, desktop/web target, local store, and optional cloud service it interacts with.  
**Implementation Status:** `VERIFIED`

---

## 1. System Context Diagram

```mermaid
flowchart TB
    OP["Human Operator<br/>(CLI, Anchor Click, Dashboard, Hotkeys)"]
    EXT_CLI["Local Controller Client<br/>(HTTP JSON -> 127.0.0.1:19768)"]

    subgraph ATLAS["ATLAS AI Local Agent (Python 3.10+ on Windows 10/11)"]
        CORE["Assistant + AgentLoop + MpfSourceReader + WebFormEngine"]
    end

    WIN["Windows OS APIs<br/>(Win32 User32/Shcore/GDI, COM UIA,<br/>WH_MOUSE_LL, RegisterHotKey, PrintWindow, Clipboard)"]
    MPF["Target Desktop Apps<br/>(MPF Form Filling Software v7.3 /<br/>WinForms Simulators / Electron)"]
    BROW["Running Web Browsers<br/>(Chrome, Edge, Brave, Opera, Firefox)<br/>via CDP 9222/9229/9230 or Playwright"]
    OCR["Local OCR Engines<br/>(PaddleOCR / ONNX Runtime or Tesseract)"]
    AI["Optional Cloud / Local VLM & LLM APIs<br/>(OpenAI / DeepSeek / Gemini REST)"]
    FS["Local Persistence<br/>(SQLite memory.db, plugins/mpf/field_mapping.json,<br/>logs/, debug/, screenshots/, reports/, .xlsx)"]

    OP --> CORE
    EXT_CLI --> CORE
    CORE <--> WIN
    WIN <--> MPF
    CORE <--> BROW
    CORE --> OCR
    CORE -. "Optional (if API key set)" .-> AI
    CORE <--> FS
```

---

## 2. External System Interfaces

| External System | Protocol / Mechanism | Direction | Mandatory? | Source Reference |
| :--- | :--- | :--- | :---: | :--- |
| **Windows Win32 & COM UIA** | `ctypes.windll.user32/shcore/gdi32`, `pywin32`, `comtypes`, `pywinauto`, `pyautogui`, `mss` | Bidirectional | **Yes** (desktop mode) | `atlas/act/mouse.py`, `atlas/observe/uia.py`, `atlas/vision/capture.py` |
| **MPF Form Filling Software (7.3)** | GUI interaction (mouse/keyboard/clipboard) + read-only Win32/UIA/screen inspection | Bidirectional (Read-only in `mpf-read`) | Primary target | `plugins/mpf/`, `atlas/understanding/mpf_source_reader.py` |
| **Chromium / Edge / Firefox Browsers** | HTTP CDP (`127.0.0.1:9222/9229/9230` `/json/version`, `/json/list`) + Playwright `connect_over_cdp` / launch | Bidirectional | Web mode only | `atlas/web/cdp.py`, `atlas/web/tabs.py`, `atlas/target/web.py` |
| **PaddleOCR / Tesseract** | Local Python library (`paddleocr` with `onnxruntime` or `pytesseract` binary) | Outbound call | Optional fallback | `atlas/vision/ocr.py` |
| **OpenAI-Compatible VLM / LLM API** | HTTPS `POST {api_base}/chat/completions` (`Authorization: Bearer`) | Optional outbound | No (`auto` degrades offline) | `atlas/vision/providers.py`, `atlas/reason/provider.py` |
| **Google Gemini VLM / LLM API** | HTTPS `POST {api_base}/v1beta/models/{model}:generateContent` (`x-goog-api-key`) | Optional outbound | No | `atlas/vision/providers.py`, `atlas/reason/provider.py` |
| **SQLite (`memory.db`)** | Python stdlib `sqlite3` (local file) | Read / Write | Yes (auto-created) | `atlas/memory/store.py` |
| **Local Filesystem** | JSON maps/reports, PNG screenshots, rotating `.log` files, optional `.xlsx` | Read / Write | Yes | `atlas/diagnostics.py`, `atlas/core/logging.py`, `atlas/workflow/loop.py` |

---

## 3. Related Documents

- [System Architecture](./system-architecture.md)
- [API Overview](../05-DATABASE-AND-APIS/api-overview.md)
- [Third-Party Integrations & Limitations](../07-ALGORITHMS-AND-AI/third-party-integrations-and-limitations.md)
