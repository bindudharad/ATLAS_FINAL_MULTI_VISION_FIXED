# User Personas

**Document Purpose:** Defines anonymized, realistic personas representing the people and automated systems that operate, test, integrate, and extend ATLAS AI.  
**Privacy Notice:** All personas below are strictly fictional and anonymized. No real personal records or private operator details are included.  
**Implementation Status:** `VERIFIED` (workflows mapped to actual CLI, HUD, API, and test entry points)

---

## 1. Persona 1 — Priya (MPF Data Entry Operator)

- **Role:** Full-time back-office operator processing member profile records in **MRJ Associates — MPF Form Filling Software (7.3)** on a Windows 10/11 workstation.
- **Technical Skill:** Comfortable running pre-configured PowerShell commands and operating desktop applications; not a Python developer.
- **Goals:**
  - Complete shifts faster with zero typo or dropdown-selection errors.
  - Maintain real-time visibility into which field is being filled and pause immediately if an unexpected popup appears.
  - Review validation reports before production uploads (`--approve-upload`).
- **Primary ATLAS Interfaces:**
  - `python run_mpf_test.py --records 10 --approve-upload` (starts with Tkinter `Dashboard` enabled by default).
  - `python main.py mpf-read --title "MPF" --records 1` (read-only verification of left-panel source data).
  - Global emergency hotkeys: `ESC` (pause), `Ctrl+S` (stop), `Ctrl+Shift+R` (resume), `Ctrl+Shift+Q` (quit).
- **Pain Points Addressed:** Repetitive scrolling through 38 fields and 80+ item caste/district dropdowns, shift-timer pressure, and fear of accidental bad uploads.

---

## 2. Persona 2 — Arjun (QA & Automation Engineer)

- **Role:** Engineer responsible for verifying accuracy, regression safety, DPI resilience, and execution speed before operator rollout.
- **Technical Skill:** Proficient in Python, `pytest`, PowerShell, Windows UI Automation, and Playwright/CDP.
- **Goals:**
  - Run automated desktop and web tests without manually clicking through production MPF software.
  - Measure exact per-field, per-section, and per-record latency before and after changes.
  - Capture diagnostic bundles when a live application layout changes.
- **Primary ATLAS Interfaces:**
  - `scripts/validate_all.ps1` (9-stage validation pipeline generating JUnit XML & `reports/final_validation/`).
  - `python -m tools.mpf_simulator.benchmark` and `python -m tools.mpf_simulator.source_panel.benchmark_phase1`.
  - `python main.py diagnose --title "MPF" --out debug/mpf` and `python diagnose_mpf_attach.py`.
  - `python run_universal_web.py --records 3 --react`.

---

## 3. Persona 3 — Meera (Plugin & Core Software Developer)

- **Role:** Developer maintaining `atlas/` modules or extending ATLAS AI to support new desktop/web form applications or updated MPF field layouts.
- **Technical Skill:** Senior Python engineer familiar with Win32 APIs, COM UIA, OpenCV, PaddleOCR, Playwright, and `ruff`/`mypy`.
- **Goals:**
  - Add field aliases or new widget definitions without rewriting core workflow logic.
  - Plug in new target adapters (`TargetAdapter`), vision providers (`VisionProvider`), or domain plugins (`Plugin`).
  - Preserve internal invariants (NO SCROLL RULE, `VerificationStatus`, `SandboxState`, `StateMachine` transitions).
- **Primary ATLAS Interfaces:**
  - `plugins/mpf/field_mapping.json` & `plugins/mpf/plugin.py`.
  - `atlas/` abstract interfaces (`TargetAdapter`, `ControlInterface`, `FieldVerifier`, `Plugin`).
  - Quality gates: `python -m pytest -p no:asyncio tests`, `ruff check`, `mypy`.

---

## 4. Persona 4 — Local Orchestrator Service (External Script / UI Wrapper)

- **Role:** A local launcher script or desktop supervisor tool that programmatically controls an ATLAS instance on the same Windows workstation.
- **Goals:**
  - Query live agent state (`status`), trigger `attach`/`run`/`pause`/`resume`/`stop`, inspect `aliases`, and inject newly confirmed aliases (`learn_alias`).
- **Primary ATLAS Interfaces:**
  - `python main.py serve --port 19768` (`atlas/assistant/controller.py` JSON over `127.0.0.1:19768`).

---

## 5. Related Documents

- [User Roles & Permissions](./user-roles-and-permissions.md)
- [User Data & Profiles](./user-data-and-profiles.md)
- [Use Cases & User Journeys](./use-cases-and-user-journeys.md)
