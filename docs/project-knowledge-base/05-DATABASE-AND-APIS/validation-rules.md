# Validation Rules

**Document Purpose:** Catalogs every configuration, input, mapping, source-extraction, verification, and submission validation rule enforced in ATLAS AI.  
**Implementation Status:** `VERIFIED`

---

## 1. Configuration Validation Rules (`atlas/config.py`)

Evaluated when `load_config()` instantiates `AppConfig`; violations raise `ConfigError`:
- Integer parsers (`_fi`) reject non-integer strings; CSV integer list (`CDP_PORTS` via `_fi_list`) rejects invalid tokens.
- Clamped float parsers (`_fclamp`) enforce hard bounds:
  - `VISION_TIMEOUT`, `REASONING_TIMEOUT`: `[1.0, 600.0]` seconds
  - `VISION_CONFIDENCE_THRESHOLD`, `REASONING_CONFIDENCE_THRESHOLD`, `OCR_CONFIDENCE_THRESHOLD`, `TYPING_TYPO_RATE`: `[0.0, 1.0]`
  - `OBSERVE_POLL_INTERVAL`: `[0.05, 60.0]` seconds
- Booleans (`_env_bool`) accept `{"1", "true", "yes", "on"}` (case-insensitive) as `True`, all other strings as `False`.

---

## 2. Value-Shape Validation & Repair Rules (`atlas/understanding/value_shape.py`)

### Label Kind Precedence (`label_kind(label)`)
`date` > `pincode` > `phone` > `numeric` > `name` > `text`

### Value Kind Precedence (`value_kind(value)`)
`email` (`^[^@\s]+@[^@\s]+\.[^@\s]+$`) > `date` (`^\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}(\s\d{1,2}:\d{2}(:\d{2})?)?$`) > `phone` (`^\+?\d[\d\s\-()]{7,}$`) > `numeric` (`^\d{1,2}([.,]\d+)?%?$`) > `text`

### Compatibility Rules (`value_ok(target_label, value)`)
- `text` values are always accepted.
- `date` values are accepted **only** when `label_kind == "date"`.
- `email`, `phone`, `pincode`, and `numeric` values are **rejected** when `label_kind in ("date", "name")`.

### Deterministic Repair Rules (`repair_value(target_label, value)`)
- `pincode`: removes spaces and hyphens (`"560 001"` → `"560001"`).
- `phone`: strips all non-digits (`"+91 98765-43210"` → `"919876543210"`).
- `date`: converts ISO `YYYY[-/.]M[-/.]D` → `DD/MM/YYYY`.
- `numeric`: collapses internal whitespace.

---

## 3. Semantic Mapping Validation Gates (`atlas/mapping/mapper.py`)

1. **Element-Type Gate (`_type_ok`):** Boolean labels (`declaration`, `i agree`, `terms and conditions`, `agree`, `consent`) require `{CHECKBOX, RADIO, UNKNOWN}`; non-boolean labels reject `CHECKBOX` and `RADIO` when `type_strict=True`.
2. **Value-Shape Gate:** Calls `value_ok(target.label, value)`; mismatches logged in `MappingResult.blocked` with `"value-type"`.
3. **Known-Concept Collision Guard:** Two unequal labels that both resolve into `aliases.known()` score `0.0` (`"incompatible"`) in fuzzy Pass 2 — preventing cross-field confusion (e.g., `MBI Code` vs. `RAI Code` or `Father Name` vs. `Mother Name`).
4. **Fuzzy Confidence Floor:** `threshold = 0.55` (`ActionPlanner` enforces an even stricter `min_confidence = 0.85` for viewport-driven planning).
5. **Ambiguity Guards (`_SCORE_GAP = 0.05`):** Rejects with `"ambiguous-source"` if another target scores `> score + 0.05` for the same source, and `"ambiguous-target"` if the runner-up source is within `0.05` of the winner.

---

## 4. Phase 1 Left-Panel 10-Point Validator (`MpfSourceValidator` in `atlas/understanding/mpf_source_reader.py`)

| # | Validation Rule | Failure Status / Effect |
| :---: | :--- | :--- |
| **1** | All **38** canonical MPF v7.3 field specs populated | Missing slots created as `MISSING` |
| **2** | Required (`29`) vs. optional (`9`) separation | Missing required fields populate `missing_required` and invalidate report |
| **3** | Unreadable / gibberish / low-confidence check (`conf < 0.45`, symbol-only regex, `len >= 3` with 0 alnum) | Marked `UNREADABLE` |
| **4** | Non-overlap duplicate conflict detection | Conflicting values across lines/viewports marked `DUPLICATE` with `duplicate_values` |
| **5** | Section-code prefix verification (`MBI`, `RAI`, `PHI`, `FAI`, `ECI`) | Wrong prefix (e.g., `RAI...` in `mbi_code`) marked `AMBIGUOUS` |
| **6** | `app_no` code-contamination check | Section code placed in `app_no` marked `AMBIGUOUS` |
| **7** | Date-of-birth parseability (`date_tokens(dob)`) | Unparseable `dob` marked `UNREADABLE` |
| **8** | Chrome / UI noise leak check (`is_noise_label(val)`) | Chrome text leaked into a value marked `UNREADABLE` |
| **9** | Right-panel exclusion flag (`right_panel_excluded`) | Must be `True` for `valid=True` |
| **10** | Bottom-of-panel completion (`bottom_reached`) | Must be `True` for `valid=True` |

**Overall Validity Formula:** `valid = (len(missing_required) == 0 and unreadable_count == 0 and ambiguous_count == 0 and duplicate_count == 0 and bottom_reached and right_panel_excluded)`.

---

## 5. Pre-Submission & Verification Gates (`atlas/workflow/loop.py`, `atlas/act/controls.py`)

- **Mapping Coverage Gate:** `source_coverage_from_queue(record, queue) >= WORKFLOW_MAPPING_COVERAGE_THRESHOLD` (default `0.95`); triggers up to `2` recovery attempts, then blocks submit.
- **Zero Blockers Gate:** Every source-backed target in `PendingFieldQueue` must be in `_SUBMIT_OK = {VERIFIED, ALREADY_CORRECT}` and `queue.failed == 0`.
- **Sensitive Dropdown Exactness Gate:** For any field matching the 22 `SENSITIVE_DROPDOWN_TOKENS`, fuzzy/substring dropdown selection is forbidden (`exact_option_match` only).
- **Operator Approval Gate:** When `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true`, `_request_upload_approval(validation_report)` must return `True` before clicking **Upload Details**.
- **HTTP Controller Parameter Validation:** `Controller.cmd_learn_alias` requires both non-empty `variant` and `canonical`; `Controller.cmd_run` requires an attached target.

---

## 6. Related Documents

- [Data Processing & Source Extraction Pipeline](../07-ALGORITHMS-AND-AI/data-processing-and-source-extraction-pipeline.md)
- [Algorithms & Business Logic](../07-ALGORITHMS-AND-AI/algorithms-and-business-logic.md)
- [End-to-End Workflow](../04-WORKING-AND-WORKFLOWS/end-to-end-workflow.md)
