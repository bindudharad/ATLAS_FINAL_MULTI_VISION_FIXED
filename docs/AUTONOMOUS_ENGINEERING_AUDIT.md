# Autonomous Engineering Audit (Part 1 & Post-Fix Resolution)

**Date:** 2026-12-06
**Branch:** `main` (HEAD `f9416ed` + local autonomous engineering changes preserved intact, unpushed)
**Reference Application:** MRJ Associates — MPF Form Filling Software (7.3)
**Reference Video:** `Screen Recording 2026-12-05 213235.mp4` (`393.9 s`, `1918×1078`, `30 fps`)

---

## 1. Initial Audit Findings (Pre-Autonomous Engineering)

Prior to autonomous desktop simulation and live WinForms testing, the repository had 609 passing tests across 62 test files, **0 of which exercised real Windows UI Automation (UIA) or native WinForms desktop controls**:

| Tier | Pre-Audit Files | Pre-Audit Status | Real Desktop UIA Proof? |
|---|---:|---|---|
| **Pure Unit Tests** | 35 | Passing | No |
| **Mocked UIA / Win32 Tests** | 25 | Passing (stub COM/Win32 objects) | No |
| **Real Web (Playwright) Tests** | 2 | Passing (10 browser DOM tests) | Browser DOM only — not WinForms |
| **Real Windows UIA Desktop Tests** | **0** | *(missing — critical gap)* | **None** |
| **Live Production MPF v7.3 Tests** | **0** | *(app not running locally)* | None |

In addition, **no local MPF desktop simulator existed** (only a browser HTML fixture under `tests/web_apps/universal_form/`).

---

## 2. Eight Real WinForms Desktop Bugs Caught by Live Simulation & Resolved

Once a real `.NET System.Windows.Forms` MPF v7.3 simulator (`tools/mpf_simulator/mpf_sim_app.ps1`) was launched and driven end-to-end by ATLAS (`UiaBackend` + `AgentLoop` + `ActionExecutor` + `ControlEngine`), **8 genuine desktop bugs that all 609 mocked tests completely missed** were exposed and fixed:

| # | Defect Discovered Live on WinForms | Root Cause | Fix Applied |
|---|---|---|---|
| 1 | `Date Of Birth` (`SysDateTimePick32`) invisible to `editable_fields()` and clamped `29 February 1992` to `28 February 1992` | WinForms `DateTimePicker` exposes `control_type="Pane"` (excluded from `EDITABLE_CONTROL_TYPES`) and clamps day `29` unless year is changed before month/day | Added `SysDateTimePick32` recognition (`ElementType.DATE_PICKER`), cross-process `WM_GETTEXT` read-back, and leap-year-safe Win32 segment setter (`01 → Year → Month → Day`) in `atlas/observe/uia.py` & `atlas/act/controls.py` |
| 2 | `ComboBox` (`DropDownList`) failed to select options, returned label text when unselected, and missed cascading `Sub Cast` triggers | WinForms `DropDownList` exposes native Win32 `ComboBox` messages (`CB_GETCURSEL`, `CB_GETLBTEXT`, `CB_SETCURSEL`, `WM_COMMAND`) rather than closed UIA `SelectionItem` children | Added 64-bit-safe Win32 `ComboBox` read/list/select helpers firing `CBN_SELENDOK` + `CBN_SELCHANGE` in `atlas/observe/uia.py` |
| 3 | `AgentLoop` crashed with `AttributeError: 'AgentLoop' object has no attribute '_sandbox'` on the first right-panel scroll | `self._sandbox` was referenced in `_scroll_to_target()` (`atlas/workflow/loop.py`) without being initialized in `__init__` | Initialized `self._sandbox = getattr(executor, "_sandbox", None)` in `atlas/workflow/loop.py` |
| 4 | `Any Disability = "None"` rejected as placeholder (`expected='None' observed='None' → MISMATCH`), causing ~40 s OCR retry loops | `is_placeholder("None")` rejected `"None"` even when `"None"` was the expected value | Short-circuited exact normalized match before placeholder rejection across all 4 verifiers in `atlas/act/verify.py` |
| 5 | Sensitive dropdown safety check bypassed on WinForms HWNDs | `action.field_id` was `"h:<hwnd>"` so `is_sensitive_dropdown("h:...")` returned `False` | Passed `h:<hwnd>:<reason>` into `select_option()` in `atlas/act/executor.py` and short-circuited unavailable sensitive options when authoritative Win32 options exist |
| 6 | Pre-write no-op check triggered ~20 s PaddleOCR cold-start & clipboard waits on every empty field | `ActionExecutor._fast_precheck_verify()` failed to unwrap `VerificationEngine` wrapping `CompositeVerifier` | Unwrapped `VerificationEngine` and ran `UiaValueVerifier` only for desktop pre-write checks (`atlas/act/executor.py`) |
| 7 | `Date Of Birth` merged with `Gender` and `Marital Status` into a bogus 3-control `DateGroupTarget` | `_group_candidates()` grouped vertical non-date combos adjacent to a single `DateTimePicker` | Restricted `DateGroupTarget` grouping to same-row multi-part date controls (`atlas/workflow/field_engine.py`) |
| 8 | 99.7 s/record desktop latency (200 ms per single click + ~3 s COM `descendants()` per scroll + modal timeout under `confirm_delay_ms=400`) | `PyAutoGuiDriver.click()` passed `interval=0.2` on single clicks; scroll refresh ran full COM tree walk; `_click_mpf_dialog_button` relied on slow COM scan | Set `interval=0.0` for single clicks (`atlas/act/mouse.py`), added `~6 ms` live Win32 scroll refresh (`refresh_win32_nodes`) + `< 2 ms` `EnumChildWindows` button invocation + `6 s` modal polling (`atlas/observe/uia.py`, `atlas/workflow/loop.py`, `atlas/assistant/assistant.py`) |

---

## 3. Post-Fix Verification Matrix (Strict Tier Separation)

Verified via single-command `.\scripts\validate_all.ps1` (`exit 0`, `reports/final_validation/workflow_summary.json` → `"overall_status": "PASS"`):

| Tier | Scope | Suites / Files | Passed | Failed | Errors |
|---|---|---|---:|---:|---:|
| **1. Unit + Mocked UIA/Win32** | Core mapping, source parsing, controls, executor, metrics, dashboard | 59 test files (`existing_main` minus Playwright) | 573 | 0 | 0 |
| **2. Real Web (Playwright)** | Browser DOM automation (`test_web.py`, `test_universal_form_engine.py`) | 2 test files (inside `existing_main`) | 10 | 0 | 0 |
| **3. Mocked UIA Flow** | `tests/test_uia_flow.py` (2 pre-existing headless hangs deselected) | 1 test file (`existing_uia_flow`) | 26 | 0 | 0 |
| **4. Real Native WinForms Simulator (Desktop UIA)** | Live `.NET System.Windows.Forms` MPF v7.3 E2E (4) + Stress/Fault Injection (7) | `test_mpf_simulator_e2e.py`, `test_mpf_stress_and_failures.py` | **11** | **0** | **0** |
| **5. Live Production MPF v7.3** | Protected production executable (not running locally) | 0 (not executed locally) | 0 | 0 | 0 |
| **TOTAL AUTOMATED** | | **64 test files** | **620** | **0** | **0** |
