# System Architecture

**Document Purpose:** Presents the complete layered architecture of ATLAS AI, explaining how desktop automation, Phase 1 left-panel extraction, universal attach-first discovery, web DOM automation, and observability fit together.  
**Implementation Status:** `VERIFIED`

---

## 1. Architectural Style

ATLAS AI uses a **Pipelined Facade + Adapter + Event-Driven Agent Architecture**:
- **Facade Layer (`Assistant` in `atlas/assistant/assistant.py`):** Single composition root that wires configuration, `MemoryStore`, `EventBus`, `PluginManager`, vision/OCR/LLM providers, input drivers, `ExecutionSandbox`, `HotkeyManager`, target adapters, `ActionExecutor`, and `AgentLoop`.
- **Target & Control Adapter Pattern:** `TargetAdapter` (`DesktopTarget`, `WebTarget`), `ControlInterface` (`ControlEngine`, `DomControlEngine`), `FieldVerifier` (`UiaValueVerifier`, `TargetFieldVerifier`, `ClipboardVerifier`, `VisionVerifier`), and `VisionProvider` decouple the workflow loop from OS/browser mechanics.
- **Event-Driven UI & Telemetry:** `StateMachine` (`39` states) and `AgentLoop` publish immutable `Event` objects (`31` `EventType`s) to the thread-safe singleton `EventBus`, consumed asynchronously by `Dashboard`, `Overlay`, and plugins (`MpfPlugin`).
- **Modular Standalone Sub-Engines:** `MpfSourceReader` (`atlas/understanding/mpf_source_reader.py`) and `WebFormEngine` (`atlas/web/form_engine.py`) can execute independently (via `main.py mpf-read` and `run_universal_web.py`) or compose into the full agent workflow.

---

## 2. Layered Architecture Diagram

```mermaid
flowchart TB
    subgraph ENTRY["1. Entry Points & Control Surfaces"]
        CLI["main.py (run / serve / doctor / version / diagnose / mpf-read)<br/>run_mpf_test.py | run_universal_web.py"]
        HTTP["CommandServer<br/>127.0.0.1:19768"]
        HUD["Tkinter Dashboard & Overlay<br/>+ hud_placement.py"]
        HK["Global HotkeyManager<br/>(ESC / Ctrl+S / Ctrl+Shift+R / Q)"]
    end

    subgraph ORCH["2. Orchestration & Core Infrastructure"]
        AST["Assistant Facade (atlas/assistant/assistant.py)"]
        FSM["StateMachine (39 states) & EventBus (31 events)"]
        PLUG["PluginManager + plugins/mpf (MpfPlugin, MpfDetector, MpfWorkflow)"]
        CFG["AppConfig (78 env vars) & 7-Category Logging & Metrics"]
    end

    subgraph DISCOVER["3. Universal Discovery & Target Adapters"]
        UNI["Universal Layer: Detector, Classifier, AttachFirstManager, RestartPolicy"]
        DT["DesktopTarget + WindowAttacher + MouseClickListener"]
        WT["WebTarget + BrowserDiscovery + CDP + Tabs"]
    end

    subgraph PERCEIVE["4. Perception, Understanding & Mapping"]
        VIS["ScreenGrabber (mss/BitBlt/PrintWindow) + SceneAnalyzer + VisionProviders + OCR"]
        UIA["UiaBackend (COM UIA + Win32 Fast Refresh)"]
        SRC["MpfSourceReader (4-tier Phase 1) & SourceReader & RecordBuilder"]
        MAP["SemanticMapper + AliasResolver + value_shape + UiaFieldMapBuilder"]
    end

    subgraph WORKFLOW["5. Planning, Workflow & Execution"]
        LOOP["AgentLoop (Field-Driven & Viewport-Driven) + PendingFieldQueue + DualPanelScroll"]
        WFE["WebFormEngine + MethodLearner + SmartWait"]
        PLAN["ActionPlanner + RecoveryPlanner + LLMAdvisor"]
        EXEC["ActionExecutor + VerificationEngine + CompositeVerifier"]
        CTRL["ControlEngine (Mouse+Keyboard First) / DomControlEngine + PanelScroller"]
        SBX["ExecutionSandbox + Watchdog Thread"]
    end

    subgraph STORE["6. Persistence"]
        DB["MemoryStore (SQLite memory.db: aliases, meta)"]
        JSON["field_mapping.json, debug/*, reports/*, logs/*, .xlsx"]
    end

    CLI --> AST
    HTTP --> AST
    HUD <--> FSM
    HK --> AST
    AST --> FSM
    AST --> PLUG
    AST --> CFG
    AST --> UNI
    UNI --> DT
    UNI --> WT
    DT --> VIS
    DT --> UIA
    WT --> VIS
    WT --> WFE
    VIS --> SRC
    UIA --> SRC
    SRC --> MAP
    MAP --> LOOP
    MAP --> WFE
    LOOP --> PLAN
    LOOP --> EXEC
    EXEC --> CTRL
    EXEC --> SBX
    MAP <--> DB
    AST --> JSON
```

---

## 3. Core Architectural Invariants

1. **Single Composition Root:** All runtime dependencies are wired inside `Assistant.__init__` and `Assistant._build_executor` / `_build_loop`, avoiding hidden global state except three explicit singletons: `get_event_bus()`, `UiaBackend.instance()`, and the OCR reader process cache (`create_ocr_reader`).
2. **Vision-First + Structural Fast Paths:** Web targets keep vision-first observation (`page.screenshot` → `SceneAnalyzer`) synced to DOM selectors (`_sync_scene_to_dom`), while desktop MPF runs combine fast native Win32 reads (`_win32_full_text`, `refresh_win32_nodes`) with Mouse+Keyboard-first actuation (`ATLAS_INPUT_MODE=mouse_keyboard`).
3. **Strict Separation of Read-Only vs. Mutating Code Paths:** `MpfSourceReader` (`main.py mpf-read`) and `Diagnostics` (`main.py diagnose`) contain zero form-filling or submission code.
4. **Verification Before Commit:** No desktop form submission is permitted while any source-backed field in `PendingFieldQueue` is outside `{VERIFIED, ALREADY_CORRECT}` or while mapping coverage is below `WORKFLOW_MAPPING_COVERAGE_THRESHOLD` (`0.95`).

---

## 4. Related Documents

- [Module Architecture](./module-architecture.md)
- [Component Relationships & Design Decisions](./component-relationships-and-design-decisions.md)
- [Complete Project Working](../04-WORKING-AND-WORKFLOWS/complete-project-working.md)
