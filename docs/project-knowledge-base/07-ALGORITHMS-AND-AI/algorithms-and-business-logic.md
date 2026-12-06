# Algorithms and Business Logic

**Document Purpose:** Explains the exact deterministic algorithms, scoring formulas, geometric heuristics, and domain business rules implemented across ATLAS AI.  
**Implementation Status:** `VERIFIED`

---

## 1. Two-Pass Semantic Field Mapping Algorithm (`atlas/mapping/mapper.py`)

`SemanticMapper.map(record, fields)` (`threshold=0.55`, `type_strict=True`, `_SCORE_GAP=0.05`) runs in two strict passes so high-certainty matches claim targets before fuzzy candidates compete:

1. **Pass 1 — Exact / Alias Match (Source-First):**
   - Resolves `source_canonical = AliasResolver.resolve(source_label)` (chained with cycle guard, seeded by `123` `DEFAULT_ALIASES` + `125` MPF plugin aliases + SQLite `memory.db`).
   - Looks up target indexed by `normalize_label(target.label)`.
   - Must satisfy `_type_ok(target, source_canonical)` and `value_ok(target.label, value)`.
   - Assigns confidence `0.98` (exact normalized match) or `0.93` (alias match), `method = "exact"`.
2. **Pass 2 — Fuzzy Match (Target-First in `(bbox.y, bbox.x)` Order):**
   - `_similarity(s, t)` computes:
     1. Canonical equality → `(1.0, "exact")`.
     2. **Known-Concept Collision Guard:** if both `s` and `t` belong to `aliases.known()` and `s != t` → `(0.0, "incompatible")`.
     3. `token = fuzz.token_sort_ratio(s, t) / 100.0`; if `>= 0.98` → `(token, "token")`.
     4. **Containment:** if `len(s) >= 4` and `len(t) >= 4` and one is substring of the other → `0.5 + 0.4 * (min_len / max_len)` (`"containment"`).
     5. **Blended Fuzzy:** `score = max(token * 0.6 + ratio * 0.4, partial * 0.85)`; if `score < 0.75` and both lengths `< 5`, apply `score *= 0.8`.
   - **Mutual-Best Guard:** Rejects with `"ambiguous-source"` if any other remaining target scores `> score + 0.05` for the same source.
   - **Runner-Up Gap Guard:** Rejects with `"ambiguous-target"` if `best_score - runner_up_score < 0.05`.

---

## 2. Hybrid UIA Field Mapping Algorithm (`atlas/mapping/uia_map.py`)

`build_hybrid_mappings(left_labels, right_fields)` maps native desktop controls in two passes:
- **Pass 1 (Field-First Semantic):** Scores each right field's `name`/`automation_id` against unused left labels (expanding multiline RichTextBox colon lines into synthetic nodes): exact/alias = `0.99`, else `max(token_sort_ratio, ratio) / 100.0`, accepting `>= 0.55` (`method="semantic"`).
- **Pass 2 (Nearest-Right Geometry):** For remaining named fields, selects the closest unused source strictly to the left (`fx > lx`) minimizing `|fy - ly| + |fx - lx| + max(0, fy - ly) * 0.01`, blocked if both resolve to distinct known concepts. Assigns fixed `confidence = 0.82` (`method="geometry"`).

---

## 3. Window & Target Candidate Ranking Algorithms

### Desktop Title Match (`atlas/vision/capture.py::_title_score`)
- Exact match: `100.0` | Prefix match: `90.0` | Substring match: `70.0` | Word-overlap ratio: `overlap * 60.0`.
- Rejects `PID <= 0`, shell classes (`Progman`, `WorkerW`, `Shell_TrayWnd`, `DV2ControlHost`), and system processes (`dwm.exe`, `winlogon.exe`, `csrss.exe`, `wininit.exe`, `fontdrvhost.exe`).

### Universal Target Scoring (`atlas/universal/detector.py`)
$$\text{Score} = \sum w_i \cdot \mathbb{1}(\text{signal}_i)$$
Weights: Exact title (`+35`), Foreground (`+30`), URL domain (`+20`), App name (`+20`), Expected form (`+15`), Known field labels (`+15`), Browser compat (`+10`), UIA controls (`+10`), DOM fields (`+10`), Recent interaction (`+5`), Hidden (`-50`), Minimized (`-40`), Unrelated (`-100`). Confidence starts at `0.50` (`+0.15` DOM, `+0.10` CDP, `+0.10` URL, `+0.05` UIA, `+0.05` foreground, `-0.25` hidden/minimized, `-0.20` unknown), clamped to `[0.0, 1.0]`.

---

## 4. Geometric, Scroll, Date & Control Algorithms

1. **Element Deduplication (`atlas/understanding/fields.py::dedupe`):** Removes duplicate elements of identical `ElementType` whose bounding-box Intersection-over-Union `IoU > 0.85` when labels match or one is empty.
2. **Upload Button Selection (`atlas/mapping/uia_map.py::_pick_upload_button`):** Word-boundary regex coverage `len(token) / len(label)` sorted by `(-is_strong_verb, -coverage, -top, -left)` so strong bottom-right submit buttons win.
3. **Date Triplet Merging (`atlas/workflow/field_engine.py::_merge_date_groups`):** Groups 3 adjacent ComboBoxes on the same horizontal row / shared parent / unnamed structural pattern into one `DateGroupTarget`, splitting day/month/year automatically.
4. **Leap-Day-Safe WinForms Date Entry (`atlas/act/controls.py::choose_date`):** When `day >= 29`, enters `01 → Year → Month → Day` so Windows does not reject day `29/30/31` while the control temporarily holds a non-leap year or February.
5. **Adaptive Split-Panel Scrolling (`atlas/workflow/scroll.py::DualPanelScroll`):** Computes density-adaptive wheel notches (`5/6/7`), self-correcting toward `(min_pixels + max_pixels) // 2` clamped to `[3, 8]`, and marks `at_bottom=True` only when `stall >= stall_limit` and `more_content is not True`.
6. **HUD Non-Overlapping Corner Selection (`atlas/hud_placement.py::compute_overlay_position`):** Tests monitor corners `[top-right, top-left, bottom-right, bottom-left]` for zero AABB intersection with `target_rect`; falls back to `(margin, 0)` on maximized windows.
7. **Method Speed Ranking (`atlas/universal/learning.py::MethodProfile.best_method`):** Requires `attempts >= 2` and `success_rate >= 0.6`, choosing max `success_rate`, then min `avg_ms`, then max `attempts`.

---

## 5. Related Documents

- [Data Processing & Source Extraction Pipeline](./data-processing-and-source-extraction-pipeline.md)
- [Validation Rules](../05-DATABASE-AND-APIS/validation-rules.md)
- [Workflow, Scrolling & Plugin Implementation](../06-IMPLEMENTATION/workflow-scrolling-and-plugin-implementation.md)
