# Open Questions, Release History and Documentation Maintenance Guide

**Document Purpose:** Tracks verified Git release history, unresolved engineering questions/assumptions (clearly separating verified facts from unknowns), and guidelines for maintaining this knowledge base.  
**Implementation Status:** `VERIFIED`

---

## 1. Verified Git History Summary (Branch `main`)

| Commit | Date / Context | Summary |
| :--- | :--- | :--- |
| `2256d38` | Initial commit | Initial ATLAS AI repository import |
| `f9416ed` | Upstream baseline (`origin/main`) | Core ATLAS AI desktop/web automation, UIA backend, universal attach-first layer, MPF plugin |
| `4765f45` | Current baseline (`atlas_final/main`, `v1.4.0`) | Mouse+Keyboard-first architecture override, native `.NET WinForms` full & Phase 1 left-panel simulators, Phase 1 ultra-fast `MpfSourceReader` (`159.94×` UIA / `1.94×` OCR speedup), read-only `mpf-read` CLI, 9-stage `validate_all.ps1`, and 633-test suite |

*(Package version constant: `atlas/__init__.py` → `__version__ = "1.4.0"`.)*

---

## 2. Open Questions & Explicitly Labeled Assumptions

| # | Question / Uncertainty | Status | How to Resolve |
| :---: | :--- | :---: | :--- |
| **OQ-01** | Which exact left-panel Windows control class does the live production `MPF Form Filling Software (7.3)` binary expose (`RichEdit20W`, static child `Label`s, or owner-drawn/image canvas)? | `UNKNOWN` | Run `python main.py mpf-read --title "MPF" --records 1 --out debug/mpf_live_check` on a workstation running production MPF v7.3 and check `panel.detection_method` + `fields.*.extraction_method` in `record_1.json`. |
| **OQ-02** | Are there additional label typos or dynamic cascading dropdown latencies in production MPF v7.3 beyond the 38 fields and typos (`Genlder`, `SubCast`, `Cast`) observed in `Screen Recording 2026-12-05 213235.mp4`? | `UNKNOWN` | Inspect `extra_pairs` and `validation_1.json` from the live read-only run. |
| **OQ-03** | Should `OVERLAY_COMMAND_PORT` (`19765`) be implemented in `atlas/overlay.py` or removed from `atlas/config.py` and `.env.example`? | `UNKNOWN` | Product decision for next cleanup sprint. |
| **OQ-04** | Should `CommandServer` (`127.0.0.1:19768`) require a bearer token and redact `api_key` fields from `POST config`? | `PLANNED` | Recommended in `SEC-01` / `SEC-02`. |
| **OQ-05** | Should `MethodLearner` persist web DOM timing profiles to `memory.db` across runs? | `PLANNED` | Currently strictly in-memory (`atlas/universal/learning.py`). |

---

## 3. Suggested Root `README.md` Improvements (Not Applied — Root `README.md` Preserved Untouched)

Per strict protection rules, the root `README.md` was **not modified**. In a future documentation PR, maintainers may optionally consider updating root `README.md` to:
1. Link directly to [`docs/project-knowledge-base/00-DOCUMENTATION-INDEX.md`](../00-DOCUMENTATION-INDEX.md).
2. Update the historical `"189/189 tests passing"` bullet to reflect the current 66-file / 633-test suite and `-p no:asyncio` tip.
3. Document the new `python main.py mpf-read` Phase 1 CLI subcommand and `ATLAS_INPUT_MODE=mouse_keyboard` default.
4. Note the additional packages (`pywinauto`, `opencv-python`, `psutil`, `openpyxl`) alongside `requirements.txt`.

---

## 4. Documentation Maintenance Guide

When modifying ATLAS AI in future sprints, update the corresponding knowledge-base documents in the same PR:
- **New/changed env vars (`atlas/config.py`):** Update [Configuration Reference](./configuration-reference.md) and [Environment & Database Configuration](../10-INSTALLATION-AND-DEPLOYMENT/environment-and-database-configuration.md).
- **New CLI command or `Controller` endpoint (`main.py`, `controller.py`):** Update [Complete API Reference](../05-DATABASE-AND-APIS/complete-api-reference.md) and [Running & Packaging Guide](../10-INSTALLATION-AND-DEPLOYMENT/running-and-packaging-guide.md).
- **New SQLite table/column (`atlas/memory/store.py`):** Update [Database Architecture & Schema](../05-DATABASE-AND-APIS/database-architecture-and-schema.md) and [Database Data Dictionary & CRUD](../05-DATABASE-AND-APIS/database-data-dictionary-and-crud.md).
- **Bug fix for `BUG-01`..`BUG-07` or `SEC-01`..`SEC-08`:** Mark resolved in [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md) and [Security Limitations & Hardening](../08-SECURITY-AND-PRIVACY/security-limitations-and-hardening.md).
- **New module/plugin/test file:** Add to [File & Folder Reference](../06-IMPLEMENTATION/file-and-folder-reference.md) and [Unit & Integration Testing](../09-TESTING-AND-QUALITY/unit-and-integration-testing.md).

---

## Related Documents

- [00-DOCUMENTATION-INDEX.md](../00-DOCUMENTATION-INDEX.md)
- [DOCUMENTATION-STATUS.md](../DOCUMENTATION-STATUS.md)
