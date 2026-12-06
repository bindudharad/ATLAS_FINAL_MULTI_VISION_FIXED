# Performance Optimization Opportunities, Roadmap and Contribution Guidelines

**Document Purpose:** Separates verified optimization opportunities and planned roadmap items from implemented functionality, and documents repository coding conventions for contributors.  
**Implementation Status:** `PLANNED` (future improvements only — **not implemented** during this documentation task)

---

## 1. Verified Performance Optimization Opportunities (`PLANNED`)

1. **GPU / ONNX Runtime Acceleration for PaddleOCR (`atlas/vision/ocr.py`):**
   - *Current Bottleneck:* CPU `en_PP-OCRv3` accounts for `61.7%` (`13.85 s` / `12` viewports) of Phase 1 Visual-OCR-Only runtime (`5.82 s/record` warm).
   - *Opportunity:* Enable GPU execution or quantized ONNX Runtime inference to cut warm visual-OCR extraction below `2.5 s/record`.
2. **Persist `MethodLearner` Profiles to SQLite (`atlas/universal/learning.py`, `atlas/memory/store.py`):**
   - *Current Gap:* Learned fastest web DOM methods reset on every process restart.
   - *Opportunity:* Store `MethodLearner.snapshot()` in `memory.db` (`meta` table or dedicated table) so warm method rankings persist across sessions.
3. **Fix `UiaBackend.open_combo_popup_rect()` (`atlas/observe/uia.py:2234`):**
   - *Current Impact:* Broken `_cached_node_at()` call forces dropdowns to fall back from fast popup rect queries to broader keyboard/OCR sweeps.
4. **Enforce `SceneAnalyzer` Cache Eviction (`atlas/vision/scene.py`):**
   - *Current Gap:* `cache_size=32` parameter is unused; enforce LRU eviction for multi-hour sessions.
5. **Deduplicate COM Property Reads (`atlas/observe/uia.py:2678-2681`):**
   - Eliminate duplicate `CurrentVerticalViewSize` / `CurrentVerticalScrollPercent` COM calls during `scroll_container_pattern()`.

---

## 2. Project Roadmap (`PLANNED`)

| Milestone | Scope | Status |
| :--- | :--- | :---: |
| **Milestone A — Live Production MPF v7.3 Phase 1 Verification** | Execute `python main.py mpf-read --title "MPF" --records 1` on real production `.exe`, confirm control channel (`uia_text` vs. `uia_elements` vs. `ocr_batch`), and add any live label typos to `plugins/mpf/field_mapping.json`. | `IN PROGRESS` (ready for operator run) |
| **Milestone B — Defect & Security Hardening Sprint** | Resolve `BUG-01` through `BUG-07` (`open_combo_popup_rect`, `SmartWait.dom_change`, `_drag_scroll`, `FILLED` retry pass, `ESC` hotkey chord, `SCENE_PROMPT` bbox schema) and `SEC-01`/`SEC-02`/`SEC-08` (controller token auth, secret masking in `to_dict()`, `.env` exclusion in `package_zip.py`). | `PLANNED` |
| **Milestone C — Phase 2 Integration of `MpfSourceReader` into Main Loop** | Wire Phase 1's `6.5 ms` `MpfSourceReader` directly as the default left-panel source channel inside `AgentLoop` (while keeping right-side form execution modular and verified). | `PLANNED` |
| **Milestone D — Complete `requirements.txt` & Self-Hosted Windows CI** | Add `pywinauto`, `opencv-python`, `psutil`, and optional `openpyxl` explicitly to manifests; wire `tests/test_mpf_source_reader_phase1.py` as a dedicated stage in `scripts/validate_all.ps1`; optionally add GitHub Actions for pure unit/lint/mypy checks. | `PLANNED` |

---

## 3. Contribution Guidelines (`VERIFIED` from `docs/development.md` & `pyproject.toml`)

1. **Python & Typing:** Target Python `3.10+`, include `from __future__ import annotations` at top of every module, add full type annotations, and verify with `python -m mypy --config-file pyproject.toml atlas`.
2. **Code Style:** Line length `110`, clean imports/lint via `python -m ruff check atlas main.py tests`.
3. **Logging:** Use `loguru` (`from atlas.core.logging import logger`) in library code — avoid bare `print()` outside CLI entry points; redact sensitive strings with `sanitize_secrets()`.
4. **Testing Gate:** Run `python -m pytest -p no:asyncio tests/` and `.\scripts\validate_all.ps1` before committing; never claim simulator passes prove production MPF binary compliance.
5. **Plugin Extensibility:** Prefer adding new target field definitions and aliases via `plugins/<name>/` JSON and `Plugin` hooks rather than hardcoding app-specific logic into `atlas/workflow/loop.py`.

---

## 4. Related Documents

- [Known Issues & Technical Debt](./known-issues-and-technical-debt.md)
- [Performance & Scalability](../09-TESTING-AND-QUALITY/performance-and-scalability.md)
- [Architecture Decision Records](../12-REFERENCE-AND-APPENDICES/architecture-decision-records.md)
