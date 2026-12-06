# Project Vision and Mission

**Document Purpose:** Articulates the guiding vision, mission, and architectural principles evidenced across the ATLAS AI codebase and design documents.  
**Implementation Status:** `VERIFIED` (derived from `README.md`, `docs/architecture.md`, `docs/FINAL_IMPLEMENTATION_REPORT.md`, `atlas/config.py`, `atlas/universal/attach.py`)

---

## 1. Vision

Build a dependable, high-speed, human-emulating desktop and web automation agent that can visually and structurally understand split-screen data-entry software—starting with **MRJ Associates MPF Form Filling Software (7.3)**—and execute complete multi-record workflows accurately, safely, and transparently without brittle coordinate-only scripts or destructive relaunches.

---

## 2. Mission

1. **Reproduce the Real Human Data-Entry Workflow:** Read source records cleanly from the left source panel, fill every visible and below-the-fold right-side control in strict reading order, handle cascading dropdowns and date pickers accurately, verify every value before submission, and advance seamlessly through multi-record queues (`atlas/workflow/loop.py`, `atlas/act/controls.py`).
2. **Mouse-and-Keyboard-First Resilience:** Ensure desktop automation does not break when an application omits UI Automation write patterns by making physical mouse, wheel, keyboard, and clipboard control the default interaction layer (`ATLAS_INPUT_MODE=mouse_keyboard` in `atlas/config.py:234`, `atlas/act/controls.py:444`).
3. **Never Launch Duplicate User Sessions (Attach-First):** Discover, classify, score, and attach to already-open desktop windows or browser tabs (`DISCOVER -> CLASSIFY -> ATTACH -> VERIFY -> AUTOMATE`), only launching a new process when explicitly authorized (`AUTO_LAUNCH_TARGET=true`, default `false` in `atlas/config.py:293`).
4. **Never Assume Success — Verify Everything:** Read back entered values via UIA, DOM, clipboard, or OCR (`atlas/act/verify.py`, `atlas/act/verification.py`), distinguish genuine `MISMATCH` from read-only `UNKNOWN`, and block form submission whenever required coverage or verification gates fail.
5. **Local-First Autonomous Validation:** Validate every module against realistic native `.NET System.Windows.Forms` simulators (`tools/mpf_simulator/`) and local web apps (`tests/web_apps/universal_form/`) before touching protected production software.

---

## 3. Core Engineering Principles

| Principle | Concrete Codebase Realization | Source Reference |
| :--- | :--- | :--- |
| **Loose Coupling via Interfaces** | `TargetAdapter`, `ControlInterface`, `FieldVerifier`, `VisionProvider`, `LLMProvider`, `OcrReader`, `Plugin` | `atlas/target/base.py`, `atlas/act/controls.py`, `atlas/act/verify.py`, `atlas/vision/providers.py`, `atlas/plugins/manager.py` |
| **No-Scroll-Before-Visible-Complete** | `ViewportModel.can_scroll` enforces filling and verifying all visible controls before scrolling downward | `atlas/workflow/viewport.py` |
| **Strict Safety Confinement** | `ExecutionSandbox` confines clicks and keystrokes to the attached target HWND/PID; `ActionExecutor` never retries `SUBMIT` | `atlas/act/sandbox.py`, `atlas/act/executor.py` |
| **Zero-Guess Integrity** | `SENSITIVE_DROPDOWN_TOKENS` forbid fuzzy option guessing; `MpfSourceValidator` flags `MISSING`, `UNREADABLE`, `AMBIGUOUS`, and `DUPLICATE` instead of fabricating values | `atlas/act/controls.py:34`, `atlas/understanding/mpf_source_reader.py` |
| **Graceful Degradation Without Cloud Keys** | `VISION_PROVIDER=auto` and `REASONING_PROVIDER=auto` run fully offline using Win32/UIA + OpenCV heuristics + local PaddleOCR when no API key is configured | `atlas/vision/providers.py:517`, `atlas/reason/provider.py:137` |
| **Privacy-Conscious Observability** | `sanitize_secrets()` redacts tokens, emails, PAN, and Aadhaar-like IDs in logs; HUD windows call `SetWindowDisplayAffinity(0x11)` so screenshots exclude overlays | `atlas/core/logging.py:129`, `atlas/dashboard.py:43`, `atlas/overlay.py:40` |

---

## 4. Related Documents

- [Project Overview](./project-overview.md)
- [Problem Statement](./problem-statement.md)
- [Project Objectives](./project-objectives.md)
- [Architecture Decision Records](../12-REFERENCE-AND-APPENDICES/architecture-decision-records.md)
