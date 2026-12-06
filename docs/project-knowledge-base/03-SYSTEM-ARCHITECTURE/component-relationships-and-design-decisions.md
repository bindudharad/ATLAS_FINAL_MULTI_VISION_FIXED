# Component Relationships and Design Decisions

**Document Purpose:** Documents the formal interface boundaries between subsystems, how components communicate at runtime, and the verified architectural design decisions embedded in the codebase.  
**Implementation Status:** `VERIFIED`

---

## 1. Core Abstraction Interfaces

ATLAS AI relies on seven abstract interfaces to keep orchestration (`Assistant`, `AgentLoop`) decoupled from OS, browser, vision, and domain specifics:

| Interface | File | Concrete Implementations | Consumed By |
| :--- | :--- | :--- | :--- |
| **`TargetAdapter`** | `atlas/target/base.py` | `DesktopTarget`, `WebTarget` | `Assistant`, `AgentLoop` |
| **`ControlInterface`** | `atlas/act/controls.py` | `ControlEngine` (desktop), `DomControlEngine` (web) | `ActionExecutor` |
| **`InputDriver`** | `atlas/act/mouse.py` | `PyAutoGuiDriver` (interactive + locked-desktop Win32 `WM_*`) | `HumanMouse`, `HumanKeyboard`, `ClipboardEngine` |
| **`FieldVerifier`** | `atlas/act/verify.py` | `UiaValueVerifier`, `TargetFieldVerifier`, `ClipboardVerifier`, `VisionVerifier`, `CompositeVerifier` | `VerificationEngine`, `ActionExecutor` |
| **`VisionProvider`** | `atlas/vision/providers.py` | `OpenAIVisionProvider`, `GeminiVisionProvider`, `RuleVisionProvider`, `MockVisionProvider` | `SceneAnalyzer` |
| **`OcrReader`** | `atlas/vision/ocr.py` | `PaddleOcrReader`, `TesseractOcrReader`, `NoopOcrReader` | `RuleVisionProvider`, `MpfSourceReader`, `Assistant._read_region_ocr` |
| **`LLMProvider`** | `atlas/reason/provider.py` | `OpenAILLMProvider`, `GeminiLLMProvider` | `LLMAdvisor` → `RecoveryPlanner` |
| **`Plugin`** | `atlas/plugins/manager.py` | `MpfPlugin` (`plugins/mpf/plugin.py`) | `PluginManager` → `Assistant`, `AgentLoop`, `PanelScroller` |

---

## 2. Runtime Component Communication Map

```mermaid
flowchart LR
    subgraph Wiring["Assistant Composition Root"]
        A["Assistant"]
    end

    A -->|injects callbacks| CE["ControlEngine<br/>(mouse_keyboard_first=True)"]
    A -->|wires 4 verifiers| CV["CompositeVerifier<br/>UIA -> Vision -> Target -> Clipboard"]
    A -->|wires sandbox + recovery| EX["ActionExecutor"]
    A -->|wires queues + callbacks| AL["AgentLoop"]
    AL -->|set_reobserve| EX
    AL -->|refresh_action_bbox| EX
    AL -->|publish Event| EB["EventBus Singleton"]
    EB -->|queue.Queue| DASH["Tkinter Dashboard"]
    EB -->|on_event| PLG["PluginManager -> MpfPlugin"]
    EX -->|validate_click / keyboard| SBX["ExecutionSandbox"]
    EX -->|dispatch| CE
    EX -->|verify_with_read_recovery| VE["VerificationEngine"]
    VE --> CV
    CE --> HM["HumanMouse / HumanKeyboard / ClipboardEngine"]
    HM --> DRV["PyAutoGuiDriver"]
    DRV -->|unlocked| OS["SendInput / pyautogui"]
    DRV -->|locked GetForegroundWindow==0| W32["Win32 WM_* Messages"]
```

---

## 3. Verified Architectural Design Decisions

1. **Mouse + Keyboard First Default (`ATLAS_INPUT_MODE=mouse_keyboard`):**
   - *Evidence:* `atlas/config.py:234`, `atlas/assistant/assistant.py:171`, `atlas/act/controls.py:444-454`.
   - *Decision:* When `mouse_keyboard_first=True`, `ControlEngine` deliberately clears `_value_setter`, `_option_setter`, and `_button_invoker` so all writes/selections/clicks use real mouse and keyboard inputs, while keeping read-only UIA/Win32 queries (`_value_reader`, `_option_locator`) for fast verification.
   - *Reason:* Target desktop applications often lack writable UIA patterns or trigger side-effects only on real input events.
2. **Transparent Locked-Desktop Fallback Inside `PyAutoGuiDriver` & `ScreenGrabber`:**
   - *Evidence:* `atlas/act/mouse.py:235-596`, `atlas/vision/capture.py`.
   - *Decision:* Rather than failing when Windows locks the workstation (`GetForegroundWindow() == 0`), `ScreenGrabber` falls back from `mss` to DPI-aware Win32 `PrintWindow` (compositing `ComboLBox` popups) and `PyAutoGuiDriver` dispatches `WM_*` window messages directly to the hit child HWND (using `PostMessage` on `ComboBox` to avoid modal dropdown deadlocks).
3. **Read-Only Isolation for Phase 1 Source Reading (`MpfSourceReader`):**
   - *Evidence:* `atlas/understanding/mpf_source_reader.py`, `main.py` (`cmd_mpf_read`).
   - *Decision:* Keep left-panel extraction decoupled from `AgentLoop` and right-side form controls, computing a hard `right_panel_x_boundary` and using unbounded `WM_GETTEXTLENGTH` + `WM_GETTEXT` (`6.5 ms/record`) before ever scrolling or invoking PaddleOCR.
4. **Universal Attach-First & Zero Unintended Relaunch (`RestartPolicy`):**
   - *Evidence:* `atlas/universal/attach.py`, `atlas/universal/restart_policy.py`, `atlas/config.py:293`.
   - *Decision:* Default `AUTO_LAUNCH_TARGET=False` and `ALLOW_BROWSER_LAUNCH=False` guarantee ATLAS attaches to existing windows or CDP tabs rather than spawning duplicate authenticated sessions.
5. **Three-State Verification (`MATCH` / `MISMATCH` / `UNKNOWN`):**
   - *Evidence:* `atlas/act/verification.py`, `atlas/act/executor.py`.
   - *Decision:* Never retry a mutating write when verification returns `UNKNOWN` (read failure/empty/whole-window clipboard); instead execute read-only recovery (`refocus`, sleep, padded bbox) so valid typed text is never corrupted.
6. **Lazy Runtime Config Evaluation (`default_factory` in `AppConfig`):**
   - *Evidence:* `atlas/config.py:58-95`.
   - *Decision:* Environment variables are evaluated when `load_config()` runs—not at import time—allowing CLI flags (`run_mpf_test.py`) and tests to override `os.environ` cleanly before instantiation.

---

## 4. Related Documents

- [System Architecture](./system-architecture.md)
- [Architecture Decision Records](../12-REFERENCE-AND-APPENDICES/architecture-decision-records.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
