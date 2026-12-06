# Project Overview — ATLAS AI

**Document Purpose:** High-level business and technical introduction to **ATLAS AI** for engineers, architects, operators, evaluators, and future AI coding agents.  
**Implementation Status:** `VERIFIED` (codebase version `1.4.0`, defined in `atlas/__init__.py`)

---

## 1. Official Identity

| Attribute | Verified Value | Source Evidence |
| :--- | :--- | :--- |
| **Official Project Name** | **ATLAS AI** (`Atlas AI Computer Agent`) | `atlas/__init__.py` (`__project__ = "ATLAS AI"`, `APP_TITLE = "Atlas AI Computer Agent"`) |
| **Version** | `1.4.0` | `atlas/__init__.py` (`__version__ = "1.4.0"`) |
| **Primary Domain** | Windows Desktop & Web Form Data Entry Automation (Specialized for **MRJ Associates — MPF Form Filling Software v7.3**) | `README.md`, `plugins/mpf/field_mapping.json`, `atlas/understanding/mpf_source_reader.py` |
| **Project Category** | Hybrid Human-Emulating Desktop/Web Automation Agent with Vision, OCR, Semantic Mapping, and Verification | `atlas/assistant/assistant.py`, `atlas/workflow/loop.py`, `atlas/web/form_engine.py` |
| **Primary Language & Runtime** | Python 3.10+ on Windows 10/11 (PowerShell `.NET WinForms` used for local simulators & validation runner) | `pyproject.toml`, `requirements.txt`, `tools/mpf_simulator/` |

---

## 2. What the Project Is

**ATLAS AI** is a modular Windows automation agent designed to observe an open desktop or web application, read structured source records, semantically map fields to destination form controls, execute human-like mouse/keyboard or DOM interactions, verify every entered value, and repeat across multi-record queues.

Its primary production target is **MRJ Associates — MPF Form Filling Software (7.3)**, a split-pane Windows desktop application where:
- The **left panel** displays member profile records grouped into 5 sections (**38 canonical fields**).
- The **right panel** contains scrollable destination inputs (textboxes, cascading dropdowns, date pickers, and an **Upload Details** submit button).
- Surrounding chrome includes a far-left **Project Details** sidebar, a lower-left **Shift Details** timer block, and modal confirmation / download dialogs.

Beyond MPF, ATLAS includes a **Universal Attach-First Layer** (`atlas/universal/`) and a **Playwright/CDP Web DOM Engine** (`atlas/web/`, `atlas/target/web.py`) that allow it to attach to already-running Chromium/Edge/Firefox browsers or generic Windows applications without launching duplicate instances.

---

## 3. Core Architecture at a Glance

ATLAS operates as a closed-loop pipelined agent orchestrated by `Assistant` (`atlas/assistant/assistant.py`) and driven by `AgentLoop` (`atlas/workflow/loop.py`):

```mermaid
flowchart LR
    OBS["Observe<br/>Window / Screen / UIA / DOM"] --> UND["Understand<br/>SourceReader / MpfSourceReader / Fields"]
    UND --> MAP["Map & Reason<br/>SemanticMapper / ActionPlanner / LLMAdvisor"]
    MAP --> ACT["Execute<br/>Mouse+Keyboard ControlEngine or WebFormEngine"]
    ACT --> VER["Verify<br/>UIA / DOM / Clipboard / OCR Read-Back"]
    VER -->|Mismatch| REC["RecoveryPlanner<br/>Wait / Refocus / Re-observe"]
    REC --> ACT
    VER -->|Verified| SUB["Approve & Submit<br/>Upload Details -> Next Record"]
    SUB --> OBS
```

### Dual Operating Modes
1. **Mouse + Keyboard First Desktop Mode (`ATLAS_INPUT_MODE=mouse_keyboard`, default):** Drives the desktop application through real mouse clicks, scrolling, keyboard typing, clipboard paste, and visual/UIA read-back (`atlas/act/mouse.py`, `atlas/act/controls.py`), with transparent Win32 message fallback (`WM_*` + `PrintWindow`) when the Windows desktop is locked.
2. **Phase 1 Standalone Read-Only Left-Panel Engine (`python main.py mpf-read`):** Dedicated 4-tier extractor (`atlas/understanding/mpf_source_reader.py`) that reads and validates all 38 left-panel fields without ever touching right-side controls.
3. **Web DOM & Universal Attach-First Mode (`--web`, `--auto`, `run_universal_web.py`):** Connects to existing Chrome/Edge tabs over Chrome DevTools Protocol (`CDP`) or launches Playwright as a last resort, filling and verifying DOM elements via `WebFormEngine` (`atlas/web/form_engine.py`).

---

## 4. Verified Capabilities & Measured Benchmarks

> **Scope Transparency:** All live desktop metrics below were measured on native `.NET System.Windows.Forms` simulators replicating MPF v7.3. The protected production `MPF Form Filling Software (7.3)` binary was not executed during automated local validation (`PARTIALLY VERIFIED` on production binary; `VERIFIED` on simulators and unit/web suites).

| Capability | Verification Scope | Measured Result | Source Evidence |
| :--- | :--- | :--- | :--- |
| **Phase 1 Left-Panel Extraction (UIA RichTextBox)** | 10 live WinForms simulator records (380 fields) | **`6.50 ms/record`** (`159.94×` faster than `1,039.43 ms`), `100.0%` accuracy | `docs/PHASE1_SOURCE_READER_PERFORMANCE.md`, `reports/final_validation/phase1_source_benchmark.json` |
| **Phase 1 Left-Panel Extraction (Owner-Drawn OCR Only)** | 3 live WinForms simulator records (114 fields, 0 UIA text) | **`7.48 s/record` cold / `5.82 s/record` warm** (`1.94×` / `2.50×` speedup), `100.0%` accuracy | `docs/PHASE1_SOURCE_READER_PERFORMANCE.md` |
| **Full 38-Field Mouse+Keyboard Desktop Workflow** | 3 live WinForms simulator records (114 fields) | **`60.7 s` total** vs. `486.4 s` legacy (`8.02×` speedup), `100.0%` accuracy | `docs/FINAL_IMPLEMENTATION_REPORT.md`, `tests/test_mouse_keyboard_first.py` |
| **Web DOM Attach-Existing Engine** | Bundled generic + React-style web apps via CDP | **`~40–55 ms/field`**, `0` new browser processes | `README.md`, `run_universal_web.py`, `UNIVERSAL_AUTOMATION_REPORT.md` |
| **Automated Test Coverage** | Repository test suite (`tests/`) | **66 test files / 633 tests** (`616/616` passed in latest Phase 1 + regression sweep; `624/624` in `scripts/validate_all.ps1`) | `tests/`, `docs/PHASE1_IMPLEMENTATION_REPORT.md` |

---

## 5. Related Documents

- [Project Vision & Mission](./project-vision-and-mission.md)
- [Problem Statement](./problem-statement.md)
- [Project Features Inventory](./project-features-inventory.md)
- [System Architecture](../03-SYSTEM-ARCHITECTURE/system-architecture.md)
- [Complete Project Working](../04-WORKING-AND-WORKFLOWS/complete-project-working.md)
