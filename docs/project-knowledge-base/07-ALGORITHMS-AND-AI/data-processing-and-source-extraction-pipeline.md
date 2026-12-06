# Data Processing and Source Extraction Pipeline

**Document Purpose:** Details the Phase 1 ultra-fast left-panel extraction pipeline (`atlas/understanding/mpf_source_reader.py`) and generic source extraction (`atlas/understanding/source.py`, `atlas/mapping/uia_map.py`).  
**Implementation Status:** `VERIFIED`

---

## 1. Phase 1 4-Tier Extraction Hierarchy (`MpfSourceReader`)

```mermaid
flowchart TD
    HWND["Target Window HWND"] --> DET["detect_left_panel(hwnd)<br/>Win32 EnumChildWindows (<3.2 ms)"]
    DET --> T1{"Tier 1: RichEdit / Edit<br/>WM_GETTEXTLENGTH + WM_GETTEXT"}
    T1 -->|>= 1 line & complete| PARSE
    T1 -->|Empty / unavailable| T2{"Tier 2a: Win32 Child Statics<br/>Tier 2b: UiaBackend.descendants"}
    T2 -->|Complete| PARSE
    T2 -->|Owner-drawn / 0 text| T3["Tier 3: Cached PaddleOCR<br/>preprocess=False, conf>=0.35<br/>Adaptive left wheel scroll (2-4 notches)<br/>2x-strided pixel-diff stabilization (<=0.28s)<br/>Bottom detection + scroll-to-top restore"]
    T3 --> T4{"Optional visual_fallback?"}
    T4 -->|Configured & empty| VF["Tier 4: visual_fallback(panel_bbox)"] --> PARSE
    T4 -->|Not needed| PARSE["parse_source_text_lines()<br/>Section headers + chrome filter + line split + wrap merge"]
    PARSE --> CONS["consolidate_observations()<br/>normalize_source_value + overlap dedupe + status tagging"]
    CONS --> VAL["MpfSourceValidator.validate()<br/>10-point check across all 38 MPF v7.3 fields"]
```

---

## 2. Left-Panel Boundary Detection (`_detect_left_panel_win32`)

1. Enumerates all visible child HWNDs under `hwnd` via Win32 `EnumChildWindows` (`~3.1 ms`).
2. Computes `right_panel_x_boundary = min(right_edit_xs) - 8` from right-half interactive controls (`ComboBox`, `DateTimePicker`, `Edit`).
3. Locates far-left `Project Details` sidebar right edge and lower-left `Shift Details` top edge to exclude UI chrome.
4. Priority order for selecting the left panel geometry:
   1. `win32_richedit` — `RichEdit*` or left-half `Edit` containing `>= 3` colons.
   2. `win32_left_panel` — scrollable WinForms `Panel` trimmed strictly left of `right_panel_x_boundary` and above `Shift Details`.
   3. `win32_left_labels` — union bounding box of non-noise left static labels.
   4. `geometric_split` — fallback left half (`client_width // 2`).

---

## 3. OCR Line Reconstruction & Splitting

- **`reconstruct_ocr_lines(items, line_tol_px=10)`:** Sorts tokens by `(center_y, left)`, clusters tokens within `max(line_tol_px, height // 2)` px vertically into logical rows, sorts left-to-right, joins text (attaching `:` tightly without extra space), and assigns `confidence = min(token.confidence)`.
- **Space-Tolerant Section Header Detection:** Matches both normalized headers (`"education and career information"`) and compact space-stripped headers (`"educationandcareerinformation"`) so PaddleOCR merged words never break section context.
- **Line Splitting (`_split_label_value_line`):**
  1. Rejects pure `HH:MM(:SS)` timers.
  2. Splits on first `:` or full-width `：`.
  3. Splits on `;` if the left token is a known MPF label.
  4. Missing-colon recovery: matches `_KNOWN_LABELS_LONGEST_FIRST` prefix when OCR omits the colon.
- **Wrapped Value Merging:** Continuation lines without a label separator append to the immediately preceding field, updating confidence to `min(prev_conf, line_conf)`.

---

## 4. Consolidation, Normalization & Status Assignment

`consolidate_observations()` maps every parsed row onto the **38-field MPF v7.3 schema** (`MPF_FIELD_SPECS`: `29` required, `9` optional):
- **Verbatim + Normalized Dual Storage:** Always retains raw `original_value` alongside `normalized_value` (`normalize_source_value`):
  - Collapses whitespace; strips lone trailing `.` unless an initial (`M.A.`).
  - Standardizes `/` spacing (`" / "`) for `rashi`, `nakshatra`, `emp_status`, `height`.
  - Strips non-digits from 6-digit `pincode`.
  - Repairs 3rd-character OCR `I`/`1`/`L`/`|` confusion and suffix `O→0`/`I/L→1` in section codes (`MBI`/`RAI`/`PHI`/`FAI`/`ECI`) **only** when the first two characters already match the expected prefix, length `>= 11`, and the suffix becomes all digits.
- **Overlap vs. Duplicate Conflict Resolution:** Identical `(canonical_key, normalized_value.lower())` across adjacent scrolled viewports are cleanly deduplicated; differing non-empty values for the same field are flagged `SourceFieldStatus.DUPLICATE` with all conflicting `duplicate_values` preserved.
- **Ambiguous Generic Labels:** Generic labels (`"code"`, `"status"`, `"children"`) resolve only if `current_section` narrows them to a single field; otherwise flagged `SourceFieldStatus.AMBIGUOUS`.
- **Unreadable & N/A Detection:** Optional values matching `{"n/a", "na", "not applicable", "--", "---"}` become `NOT_APPLICABLE`; garbled symbols, `confidence < 0.45`, or `len >= 3` with zero alphanumerics become `UNREADABLE` (upgradeable if a later viewport reads cleanly).

---

## 5. Generic Source Pairing (`pair_source_pairs` in `atlas/mapping/uia_map.py`)

For non-MPF or legacy desktop runs:
1. Colon-delimited `Label: value` lines from OCR.
2. Colon-delimited lines from UIA `name`/`value` (marking multiline `RichTextBox` consumed).
3. Geometric same-row sibling pairing (`y_tolerance=8 px`, `gap <= 170 px`, `left.width <= 120 px`, matching parent group) — skipped if a multiline RichTextBox already produced `>= 5` colon pairs.
4. Remaining UIA labels matched as prefixes of OCR lines.

---

## 6. Related Documents

- [OCR Preprocessing & Inference](./ocr-preprocessing-and-inference.md)
- [Validation Rules](../05-DATABASE-AND-APIS/validation-rules.md)
- [Performance & Scalability](../09-TESTING-AND-QUALITY/performance-and-scalability.md)
