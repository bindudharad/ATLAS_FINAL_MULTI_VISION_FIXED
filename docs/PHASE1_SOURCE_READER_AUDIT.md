# Phase 1 — Existing Source Reader Audit (`MRJ Associates — MPF Form Filling Software 7.3`)

**Date:** 2026-12-06
**Scope:** Phase 0 (Reference Video & Docs Review) + Phase 1 (Codebase Audit of Left-Panel Source Reading Pipeline)
**Reference Video:** `Screen Recording 2026-12-05 213235.mp4` (`393.9 s`, `1918×1078`, `30 fps`)

---

## 1. Visual Ground Truth (Left Source Panel in Reference Video)

1. **Exact Layout & Boundaries:**
   - Outer window `MPF Form Filling Software (7.3)` contains a top header (`Shift Time Left` timer + toolbar icons) and a far-left chrome sidebar (`Project Details`, `Shift Details`, `Start MPF`, `View Pro`, `Finish`/`Balance`/`Qty` counters).
   - Centered green-bordered dialog `MPF (Form Filling Page)` splits into:
     - **Upper-Left White Source Panel** (independent vertical scrollbar): displays all **5 sections** and **38 fields** as `Label:Value` lines (`App No:31850251`, `Genlder:Female`, `SubCast:Thiya`, `Height:6.00 / 72 in / 182.9 cm / 1.83 m`, `Annual Income:1 Lakh to 2 Lakh Annually`, etc.).
     - **Lower-Left `Shift Details` Card** (directly under the source panel): teal header `Shift Details`, `Pro No`, `Shift`, `From`, `To`, red countdown timer (`03:59:53`) — **application UI chrome, MUST be excluded**.
     - **Right Destination Form Panel** (independent vertical scrollbar): 38 editable WinForms controls + `Upload Details` button — **MUST NEVER be read as source data**.
2. **Scrolling Behaviour:**
   - The left panel overflows vertically and requires ~2–3 viewports (`L1` Sections 1–2 → `L2` Sections 2–3 → `L3` Sections 3–5) when read visually/by viewport.
   - Consecutive viewports overlap vertically; scrolling stops when the scrollbar reaches the bottom and visible text stops changing.

---

## 2. Existing Source-Reading Codebase Audit

| Module | Existing Capabilities (Reuse) | Gaps & Bottlenecks Identified for Phase 1 |
|---|---|---|
| `atlas/understanding/source.py` | Defines `MPF_SECTION_SCHEMA` (5 sections, 38 fields), `_MPF_LABEL_TO_SCHEMA` (with `genlder`, `cast`, `subcast` aliases), `structure_mpf_record()`, `SourceRecord`, and `LeftPanelSourceExtractor` (UIA → OCR → Vision hierarchy + basic per-record cache). | 1. `LeftPanelSourceExtractor` is abstract (takes callback lambdas; not wired to real Win32 panel detection, mouse-wheel scrolling, stabilization wait, or scroll restoration).<br>2. Silently drops duplicate labels with conflicting values (`if label not in merged`) instead of flagging `DUPLICATE`/`AMBIGUOUS`.<br>3. No per-field provenance (`displayed_label`, `original_value` vs `normalized_value`, `extraction_method`, `confidence`, `viewport_index`, `screenshot_ref`).<br>4. No explicit `SourceFieldStatus` (`EXTRACTED`, `MISSING`, `UNREADABLE`, `AMBIGUOUS`, `DUPLICATE`, `NOT_APPLICABLE`). |
| `atlas/mapping/uia_map.py` | `is_noise_label()` (filters MPF v7.3 chrome, timers, section headers, modal sentences), `pair_source_pairs()` (expands multi-line `Label:Value` blobs), `UiaFieldMapBuilder`. | 1. Full `UiaFieldMapBuilder.build()` walks the entire window including all right-side controls (~3 s COM walk) even when only reading the left panel.<br>2. Does not track active section headers while parsing multiline text (loses section disambiguation context).<br>3. Multi-line wrapped values (long names/addresses wrapping onto a second line without `:`) are dropped instead of attached to the preceding label.<br>4. Does not track excluded chrome counts or validate cross-field value shapes. |
| `atlas/observe/uia.py` | `UiaBackend`, `refresh_win32_nodes()`, `_win32_dtp_text()` (`WM_GETTEXT`), `scroll_containers()`. | 1. `descendants()` takes ~2.5–3.5 s via COM; direct Win32 `EnumChildWindows` + `WM_GETTEXT` on the left panel takes `< 2 ms` (**> 1,000× faster**). |
| `atlas/vision/capture.py` | `ScreenGrabber` (`mss` + BitBlt + mixed-DPI `PrintWindow` fallback). | Ready to reuse directly for left-panel crop capture & pixel-diff scroll stabilization. |
| `atlas/vision/ocr.py` & `atlas/vision/preprocess.py` | `PaddleOcrReader` (lazy singleton engine cache per instance), `preprocess()` (CLAHE, NLM denoise, deskew). | 1. `preprocess=True` runs `cv2.fastNlMeansDenoising` on every crop (slow on crisp digital WinForms fonts). Setting `preprocess=False` by default for crisp desktop captures and reserving CLAHE/retry for low-confidence crops dramatically speeds up batched OCR.<br>2. No OCR line-grouping helper for split-column (`Label:` left, `Value` right) OCR bounding boxes. |
| `atlas/core/record_builder.py` | `RecordBuilder` (noise filtering + `missing_required` list + `no_record.json`). | Only checks presence of required labels; does not validate all 38 concepts, unreadable OCR gibberish, duplicate conflicts, cross-field code/value shape mismatches, or scroll-bottom confirmation. |
| `atlas/workflow/loop.py` | `_collect_source_pairs()` collects UIA pairs first, falling back to OCR. | Tightly coupled to the full form-filling loop; no standalone read-only extraction mode or left-panel scroll restoration. |
| `tests/test_mpf_source_extraction.py` | 4 unit tests (noise filter, colon-blob parse, 5-section JSON, mocked `LeftPanelSourceExtractor`). | 0 real Windows desktop left-panel extraction tests; 0 visual-OCR-only scrolled panel tests; 0 100-record synthetic dataset tests. |

---

## 3. Phase 1 Engineering Strategy (Reuse + Dedicated Orchestrator)

1. **Create `atlas/understanding/mpf_source_reader.py`** coordinating existing `UiaBackend`, `ScreenGrabber`, `PaddleOcrReader`, `HumanMouse`/`PyAutoGuiDriver`, `is_noise_label`, `MPF_SECTION_SCHEMA`, and `SourceRecord` — without duplicating existing engines or modifying right-side filling code.
2. **Reading Hierarchy:**
   - **Channel 1 (< 2 ms):** Direct Win32/UIA left-panel text buffer read (`RichEdit` / `Edit` / UIA `ValuePattern`) — 0 scrolls, 0 OCR when complete.
   - **Channel 2:** Structured left-panel accessibility/Win32 child text elements (strictly bounded left of editable right-side controls and above `Shift Details`).
   - **Channel 3:** Batched local `PaddleOCR` with adaptive real mouse-wheel scrolling inside the left panel, pixel-diff stabilization wait, overlap deduplication, reliable bottom detection, and scroll-to-top restoration.
   - **Channel 4:** Optional visual fallback hook.
3. **Create `MpfSourceValidator`** enforcing all 10 validation checks and explicit 6-state field statuses.
4. **Create `tools/mpf_simulator/source_panel/`** supporting BOTH UIA-accessible AND Owner-Drawn Visual-OCR-Only native WinForms panels, plus a 100+ synthetic record dataset generator and real desktop performance benchmark.
5. **Add read-only CLI:** `python main.py mpf-read` (never touches right-side form, never uploads).
