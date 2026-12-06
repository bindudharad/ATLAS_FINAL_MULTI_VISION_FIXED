# GitHub and CI/CD Workflow

**Document Purpose:** Documents the verified Git repository topology, remotes, branching model, local automated quality gate pipeline, and current CI/CD automation status.  
**Implementation Status:** `VERIFIED`

---

## 1. Repository & Remote Topology

| Property | Verified Value |
| :--- | :--- |
| **Default Branch** | `main` |
| **Primary Push Remote (`atlas_final`)** | `https://github.com/bindudharad/ATLAS_FINAL_MULTI_VISION_FIXED.git` |
| **Upstream Origin Remote (`origin`)** | `https://github.com/bindudharad/Data-Entry-working-Agent.git` |
| **CI/CD Workflows (`.github/workflows/`)** | `NOT APPLICABLE` / `PLANNED` — No `.github/workflows/` directory or GitHub Actions YAML exists in the repository. |

---

## 2. Local Automated Quality Gate Pipeline (`scripts/validate_all.ps1`)

In the absence of cloud GitHub Actions (which cannot easily drive interactive Windows WinForms desktop sessions without dedicated Windows self-hosted runners), quality assurance runs locally via `scripts/validate_all.ps1`:

1. **Stage 1:** `python main.py doctor`
2. **Stage 2:** `python -m py_compile` across `21` core Python modules
3. **Stage 3:** Core unit & web suite (`pytest -p no:asyncio`) → `junit/existing_main.xml`
4. **Stage 4:** Mocked UIA flow (`tests/test_uia_flow.py`, 26 tests) → `junit/existing_uia_flow.xml`
5. **Stage 5:** Full 38-field live WinForms E2E (`tests/test_mpf_simulator_e2e.py`) → `junit/mpf_simulator_e2e.xml`
6. **Stage 6:** Fault injection & stress (`tests/test_mpf_stress_and_failures.py`) → `junit/mpf_stress_and_failures.xml`
7. **Stage 7:** Mouse+Keyboard-first & visual OCR dropdowns (`tests/test_mouse_keyboard_first.py`) → `junit/mpf_mouse_keyboard_first.xml`
8. **Stage 8:** Profiled desktop benchmark (`tools/mpf_simulator/benchmark.py`) → `reports/final_validation/performance_results.json`
9. **Stage 9:** Report consolidation (`scripts/generate_validation_reports.py`) → `reports/final_validation/{test_results,failed_tests,field_accuracy,workflow_summary}.json` + `final_report.md`

### Recommended Pre-Push Local Gate
```powershell
python -m ruff check atlas main.py tests
python -m mypy --config-file pyproject.toml atlas
python -m pytest -p no:asyncio tests/test_mpf_source_reader_phase1.py -v --tb=short
.\scripts\validate_all.ps1 -BenchmarkRecords 2
```

---

## 3. Safe Git Hygiene Rules

- Never run `git add .` blindly without checking `git status` — ensure `.env`, `memory.db`, `debug/`, `logs/`, `screenshots/`, and `reports/` remain untracked via `.gitignore`.
- Never commit API keys or production MPF screenshots containing personal member records.
- Always verify `git diff --cached --stat` before committing.

---

## 4. Related Documents

- [Test Results & Quality Gates](../09-TESTING-AND-QUALITY/test-results-and-quality-gates.md)
- [Performance Optimization & Roadmap](../11-MAINTENANCE-AND-OPERATIONS/performance-optimization-and-roadmap.md)
- [Open Questions, History & Doc Maintenance](../12-REFERENCE-AND-APPENDICES/open-questions-history-and-doc-maintenance.md)
