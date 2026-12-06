# Architecture Decision Records (ADRs)

**Document Purpose:** Records the major verified architectural decisions found in the ATLAS AI codebase, documenting their context, chosen solution, rationale, and trade-offs.  
**Implementation Status:** `VERIFIED` (derived directly from implementation code and existing audit reports)

---

## ADR-001: Mouse + Keyboard First Desktop Actuation (`ATLAS_INPUT_MODE=mouse_keyboard`)
- **Status:** Accepted & Implemented (`atlas/config.py:234`, `atlas/act/controls.py:444-454`, `atlas/act/mouse.py`).
- **Context:** Target Windows desktop apps (especially legacy WinForms / custom-drawn forms) frequently lack reliable UIA write patterns or only execute validation/cascading events on real mouse/keyboard input.
- **Decision:** Make `mouse_keyboard` the default desktop input mode, explicitly clearing direct UIA/Win32 mutation callbacks (`_value_setter`, `_option_setter`, `_button_invoker`) inside `ControlEngine` while preserving read-only UIA queries (`_value_reader`, `_option_locator`) for fast verification.
- **Trade-Offs:** Eliminates UIA write dependencies and guarantees authentic widget event firing; requires DPI-aware coordinate mapping and careful focus confinement (`ExecutionSandbox`).

## ADR-002: Transparent Locked-Desktop Fallback (`PrintWindow` + Win32 `WM_*`)
- **Status:** Accepted & Implemented (`atlas/vision/capture.py`, `atlas/act/mouse.py:235-596`).
- **Context:** When a Windows desktop locks (`GetForegroundWindow() == 0`), `mss` returns all-black frames and `SendInput`/`pyautogui` inputs are ignored by Windows.
- **Decision:** Automatically fall back to DPI-scaled Win32 `PrintWindow` (compositing visible `ComboLBox` popups) when captures are all-black, and route `PyAutoGuiDriver` actions to Win32 `WM_*` window messages (`PostMessage` for `ComboBox` to avoid modal dropdown deadlocks) when no foreground window is active.
- **Trade-Offs:** Enables unattended simulator testing and resilience against session locks without splitting the control engine.

## ADR-003: Standalone Read-Only Phase 1 Left-Panel Engine (`MpfSourceReader`)
- **Status:** Accepted & Implemented (`atlas/understanding/mpf_source_reader.py`, `main.py` `mpf-read`).
- **Context:** Full COM UIA tree walks (`~1.04 s/record`) and uncached PaddleOCR (`~14.5 s/record`) were major bottlenecks, and operators needed a zero-risk read-only tool to validate real MPF v7.3 extraction before touching destination controls.
- **Decision:** Build a dedicated 4-tier reader (`WM_GETTEXT` → Win32 child statics/UIA → cached `PaddleOcrReader(preprocess=False)` with adaptive left-clipped scrolling → `visual_fallback`) plus a 10-point `MpfSourceValidator` completely isolated from right-panel actions.
- **Measured Outcome:** `159.94×` UIA speedup (`6.50 ms/record`), `1.94×`/`2.50×` visual OCR speedup, `100.0%` field accuracy on 100+ simulator records.

## ADR-004: Universal Attach-First & Strict No-Relaunch Policy (`RestartPolicy`)
- **Status:** Accepted & Implemented (`atlas/universal/attach.py`, `restart_policy.py`, `atlas/config.py:293`).
- **Context:** Blindly spawning new browsers or desktop executables breaks logged-in user sessions and duplicates windows.
- **Decision:** Default `AUTO_LAUNCH_TARGET=False` and `ALLOW_BROWSER_LAUNCH=False`; always discover, classify, score, and attach to existing windows or CDP browser tabs (`9222/9229/9230`) first.
- **Trade-Offs:** Protects live user sessions; requires operators to launch browsers with `--remote-debugging-port` or explicitly opt into `--web` / `AUTO_LAUNCH_TARGET=true`.

## ADR-005: Three-State Verification (`MATCH` / `MISMATCH` / `UNKNOWN`)
- **Status:** Accepted & Implemented (`atlas/act/verification.py`, `atlas/act/executor.py`).
- **Context:** Transient OCR/clipboard read errors previously looked identical to wrong field values, causing destructive overwrite retries.
- **Decision:** Classify every verification into `MATCH`, `MISMATCH`, or `UNKNOWN`; run read-only recovery (`refocus`, sleep, padded bbox) on `UNKNOWN` and never retry mutating writes on `UNKNOWN`.

## ADR-006: Embedded SQLite Alias Memory (`memory.db`) Without Subject Record Persistence
- **Status:** Accepted & Implemented (`atlas/memory/store.py`).
- **Context:** Operators encounter recurring label variants (`DOB`, `Genlder`, `SubCast`), but persisting sensitive member profiles in a local database creates unnecessary privacy liability.
- **Decision:** Use zero-server SQLite (`aliases` and `meta` tables guarded by `RLock`) exclusively for label aliases and metadata.

## ADR-007: Declarative JSON Domain Plugin (`plugins/mpf/`)
- **Status:** Accepted & Implemented (`atlas/plugins/manager.py`, `plugins/mpf/`).
- **Context:** MPF v7.3 contains domain-specific layout splits, typos, and 125+ label aliases that should not pollute generic automation code.
- **Decision:** Encapsulate MPF window keywords, 56 field specs, 125 aliases, 44 AutomationIds, and scene splitting inside `plugins/mpf/` loaded via 6 standardized `Plugin` hooks.

---

## Related Documents

- [Component Relationships & Design Decisions](../03-SYSTEM-ARCHITECTURE/component-relationships-and-design-decisions.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
