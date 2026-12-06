# Test Results and Quality Gates

**Document Purpose:** Records the exact, actually executed test runs and static quality gate checks on this repository, strictly distinguishing verified executions from pre-existing exclusions and unverified production-binary checks.  
**Implementation Status:** `VERIFIED`

---

## 1. Executed Test & Quality Gate Results

| Suite / Gate | Exact Command Executed | Scope / Tier | Measured Result | Date Verified |
| :--- | :--- | :--- | :---: | :---: |
| **Syntax Compilation** | `python -m py_compile atlas/understanding/mpf_source_reader.py main.py tools/mpf_simulator/source_panel/*.py tests/test_mpf_source_reader_phase1.py` | Static check | **PASS** (`exit 0`) | 2026-12-06 |
| **Phase 1 Left-Panel Suite** | `python -m pytest -p no:asyncio tests/test_mpf_source_reader_phase1.py -v --tb=short` | Unit + Live WinForms (UIA, Visual OCR, Labels) + CLI | **7 / 7 PASSED** (`58.59 s`) | 2026-12-06 |
| **Core Unit Regression Suite** | `python -m pytest -p no:asyncio tests --ignore=tests/test_uia_flow.py --ignore=tests/test_mpf_simulator_e2e.py --ignore=tests/test_mpf_stress_and_failures.py --ignore=tests/test_mouse_keyboard_first.py --ignore=tests/test_mpf_source_reader_phase1.py -q` | Tier 1 (Unit & Mocked + Web) | **583 / 583 PASSED** (`153.47 s`) | 2026-12-06 |
| **Mocked UIA Flow Suite** | `python -m pytest -p no:asyncio tests/test_uia_flow.py -k "not test_field_driven_loop_multi_record_reset_detection and not test_excel_export_appends_one_row_per_record" -q` | Tier 2 (Mocked UIA) | **26 / 26 PASSED** (`3.15 s`, `2` deselected) | 2026-12-06 |
| **Full Autonomous Pipeline (`validate_all.ps1`)** | `scripts/validate_all.ps1` (Stages 1–9: `doctor`, `py_compile`, Tier 1, Tier 2, `test_mpf_simulator_e2e.py` [4], `test_mpf_stress_and_failures.py` [7], `test_mouse_keyboard_first.py` [4], benchmark, reports) | Tiers 1–3 (Pre-Phase-1 baseline) | **624 / 624 PASSED** (`exit 0`) | 2026-12-06 |
| **Live Production MPF v7.3 Binary** | `python main.py mpf-read --title "MPF" --records 1` | Tier 4 (Production `.exe`) | **NOT EXECUTED** (binary not running on dev host) | Pending operator run |

---

## 2. Documented Pre-Existing Test Exclusions (`scripts/validate_all.ps1` Stage 4)

Two tests in `tests/test_uia_flow.py` are explicitly deselected in `scripts/validate_all.ps1` (preserving pre-existing repository behavior):
1. `test_field_driven_loop_multi_record_reset_detection` — pre-existing hang under mocked reset polling.
2. `test_excel_export_appends_one_row_per_record` — depends on optional `openpyxl` / mocked multi-record loop completion.

*(Note: `tests/test_mpf_source_reader_phase1.py` was added in Phase 1 and passes `7/7` independently; `scripts/validate_all.ps1` does not yet separate it into its own named stage, so if `validate_all.ps1` is run today Stage 3 will collect it automatically alongside Tier 1.)*

---

## 3. Configured Static Analysis Gates (`pyproject.toml`)

```powershell
python -m ruff check atlas main.py tests
python -m mypy --config-file pyproject.toml atlas
```
- **Ruff:** `line-length = 110`, `target-version = "py310"`, rules `E, F, W, I, N, B, UP, SIM`, ignoring `B008, B024, B027, B904, E501, N802, SIM105, SIM108, UP006, UP007`; excludes `atlas/vision/ocr_engine.py`.
- **Mypy:** `python_version = "3.10"`, `warn_unused_configs = true`, `ignore_missing_imports = true`, `files = ["atlas"]`.

---

## 4. Related Documents

- [Performance & Scalability](./performance-and-scalability.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
- [GitHub & CI/CD Workflow](../10-INSTALLATION-AND-DEPLOYMENT/github-and-ci-cd-workflow.md)
