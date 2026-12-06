# Use Cases and User Journeys

**Document Purpose:** Maps the primary real-world use cases, end-to-end user journeys, and interaction flows supported by ATLAS AI.  
**Implementation Status:** `VERIFIED`

---

## 1. Use-Case Diagram

```mermaid
flowchart LR
    OP["Data Entry Operator"]
    QA["QA / Automation Engineer"]
    CLI["Local Controller Client"]

    UC1(["UC-01: Read-Only Left-Panel Extraction<br/>(main.py mpf-read)"])
    UC2(["UC-02: Anchored Desktop MPF Auto-Fill<br/>(run_mpf_test.py / main.py run)"])
    UC3(["UC-03: Human-Approved Upload & Next Record<br/>(--approve-upload)"])
    UC4(["UC-04: Universal Attach-First Web Form Fill<br/>(main.py run --auto / run_universal_web.py)"])
    UC5(["UC-05: Read-Only Window Diagnostics & Doctor<br/>(main.py diagnose / doctor)"])
    UC6(["UC-06: Remote JSON Session Control<br/>(main.py serve :19768)"])
    UC7(["UC-07: Autonomous Simulator Validation & Benchmarking<br/>(scripts/validate_all.ps1)"])

    OP --> UC1
    OP --> UC2
    OP --> UC3
    OP --> UC4
    OP --> UC5
    QA --> UC1
    QA --> UC5
    QA --> UC7
    CLI --> UC6
```

---

## 2. Core Use Cases

### UC-01: Read-Only Left-Panel Extraction (Phase 1)
- **Actor:** Data Entry Operator or QA Engineer.
- **Trigger:** `python main.py mpf-read --title "MPF" --records 1 --out debug/mpf_live_check` (or `--simulator` offline).
- **Preconditions:** Target MPF window is open with a record visible (or `--simulator` flag passed).
- **Flow:**
  1. `MpfSourceReader` attaches to the window HWND and calls `detect_left_panel(hwnd)`.
  2. Executes fastest available channel (`uia_text` → `uia_elements` → `ocr_batch` with left-panel wheel scroll → `visual_fallback`).
  3. Reconstructs all 38 fields across 5 sections, normalizes values while keeping verbatim `original_value`, and runs `MpfSourceValidator` (10 checks).
  4. Restores left-panel scroll position to top (if scrolled) and writes `record_1.json` and `validation_1.json`.
- **Guarantee:** Zero right-panel touches, zero typing, zero uploads.

### UC-02 & UC-03: Anchored MPF Data Entry with Optional Upload Approval
- **Actor:** Data Entry Operator.
- **Trigger:** `python run_mpf_test.py --records 5 --approve-upload`.
- **Journey:**
  1. Operator opens MPF v7.3 with the first record loaded and launches `run_mpf_test.py`.
  2. ATLAS attaches to the MPF window, opens the non-overlapping Tkinter `Dashboard`, and enters `WAITING_FOR_START_FIELD`.
  3. Operator clicks the first editable right-side control (e.g., `MBI Code` or `Full Name`).
  4. ATLAS captures the anchor (`start_control.json`), builds `UiaFieldMap` (`field_map.json`), extracts the left source record, maps all 38 fields, and checks the `0.95` coverage threshold.
  5. ATLAS fills visible right-side fields in strict top-to-bottom order using Mouse+Keyboard input, scrolls the right panel independently for below-the-fold sections, verifies every field (`MATCH` / `ALREADY_CORRECT`), and executes a completeness pass for any retryable field.
  6. ATLAS writes `validation_report_N.json`. With `--approve-upload`, operator reviews and approves submission.
  7. ATLAS scrolls to **Upload Details**, clicks it once, confirms **Yes** in the modal dialog, verifies upload success, clicks **Load Another Form**, waits for the new `App No`, and repeats until `--records 5` or `Ctrl+S` / `STOP`.

### UC-04: Universal Attach-First Web Form Automation
- **Actor:** Operator or QA Engineer.
- **Trigger:** `python main.py run --auto --url "http://localhost:5173" --max-records 3` or `python run_universal_web.py --records 3 --react`.
- **Journey:**
  1. `UniversalTargetDetector` enumerates running windows, browser processes, and CDP tabs on ports `9222/9229/9230`.
  2. `AttachFirstManager` selects Case `A` (`ATTACH_EXISTING`) and connects Playwright over CDP (`connect_over_cdp`) without spawning a duplicate browser.
  3. `WebFormEngine` discovers DOM fields (`_DISCOVER_JS`), maps `SourceRecord` via `SemanticMapper`, selects the fastest learned method from `MethodLearner`, fills/selects/checks each control, and verifies via DOM read-back.
  4. Submits the form and records per-field timing in `UniversalPerformanceReport`.

### UC-05: Read-Only Troubleshooting & Diagnostics
- **Actor:** Operator or QA Engineer.
- **Trigger:** `python main.py doctor` followed by `python main.py diagnose --title "MPF"`.
- **Outcome:** Confirms installed dependencies/Python version and writes a non-invasive snapshot bundle (`screen.png`, `window.png`, `ui_tree.json`, `uia/`, `scene.json`, `controls.json`, `mapping.json`, `summary.json`) under `debug/mpf/diag-<timestamp>/`.

### UC-06: Remote Localhost Session Control
- **Actor:** Local Controller Client.
- **Trigger:** `python main.py serve --port 19768`, followed by HTTP `POST http://127.0.0.1:19768/command`.
- **Journey:** Client sends `{"command": "attach", "title": "MPF"}` → `{"command": "run", "max_records": 3}` → polls `{"command": "status"}` → sends `{"command": "pause"}` / `{"command": "stop"}` → `{"command": "close"}`.

---

## 3. User Interaction & Runtime Control Flow

```mermaid
sequenceDiagram
    actor Op as Operator
    participant CLI as run_mpf_test.py / main.py
    participant HUD as Dashboard / Hotkeys
    participant Ast as Assistant + AgentLoop
    participant Sbx as ExecutionSandbox
    participant App as Target App (MPF / Browser)

    Op->>CLI: Launch command (--records N)
    CLI->>Ast: Initialize Assistant, Plugins, MemoryStore
    CLI->>HUD: Start Dashboard (excluded from capture) & Hotkeys
    Ast->>App: Attach target window / CDP tab
    Op->>App: Click first right-side form control (anchor)
    Ast->>App: Read LEFT panel & build UiaFieldMap
    loop For each queued field (top -> bottom)
        Ast->>Sbx: Validate click/keyboard confinement
        Ast->>App: Click / Type / Select / Date / Scroll
        Ast->>App: Read-back verification (UIA / DOM / Clipboard / OCR)
        Ast-->>HUD: Publish EventBus progress update
    end
    opt Operator presses ESC or clicks PAUSE
        Op->>HUD: ESC / PAUSE
        HUD->>Ast: pause() -> wait_until_resumed()
    end
    Ast->>App: Single-shot Upload Details -> Confirm Yes -> Load Another Form
    CLI-->>Op: Print WorkflowSummary & artifact paths
```

---

## 4. Related Documents

- [User Personas](./user-personas.md)
- [End-to-End Workflow](../04-WORKING-AND-WORKFLOWS/end-to-end-workflow.md)
- [Frontend UI, Dashboard & Overlay](../06-IMPLEMENTATION/frontend-ui-dashboard-and-overlay.md)
