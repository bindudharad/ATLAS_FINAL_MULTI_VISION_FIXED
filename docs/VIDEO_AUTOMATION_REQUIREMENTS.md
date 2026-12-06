# Video-Driven Automation Requirements — ATLAS AI (MPF v7.3)

Derived strictly from observable UI elements and workflows in `Screen Recording 2026-12-05 213235.mp4`.

---

## 1. Attachment & Window Identification
- Must attach to an already-running `MPF Form Filling Software (7.3)` / `MPF (Form Filling Page)` desktop window (never relaunch the app).
- Must recognize modal transitions within the same app process (`MPF (Downloading Form)`, `MPF (Form Filling Page)`, `Upload Member Profile Confirmation`, `MPF (Uploading Form)`).

## 2. Left-Panel Source Extraction
- Extract all 38 fields across all 5 sections from the upper-left white source panel.
- Exclude the lower-left `Shift Details` box (`Pro No`, `Shift`, `From`, `To`, timer) and far-left sidebar (`Project Details`, `Shift Details`, `Start MPF`, `View Pro`).
- Parse `Label:Value` lines without requiring a space after `:` (e.g. `App No:31850251`, `Height:6.00 / 72 in / 182.9 cm / 1.83 m`, `Annual Income:1 Lakh to 2 Lakh Annually`).
- If the left panel only exposes visible lines or requires OCR, scroll the left panel independently until all sections are read, deduplicate/merge lines, and cache the structured JSON record (`member_basic`, `religious_astro`, `physical_habits`, `family_information`, `education_career`) for the entire record.

## 3. Intelligent Field Mapping (Zero Positional Guessing)
- Map strictly by canonical label/alias + semantic validation — never by row index.
- Support real MPF v7.3 label spelling quirks:
  - `Genlder` → `Gender`
  - `Cast` ↔ `Caste`
  - `SubCast` ↔ `Sub Cast` ↔ `Sub Caste`
  - `DOB` ↔ `Date Of Birth`
- Add all missing/retyped MPF v7.3 fields to `plugins/mpf/field_mapping.json`:
  - Add `Health Info` (combobox), `Any Disability` (combobox), `Diet` (combobox), `FAI Code` (textbox).
  - Correct `Taluk` (`textbox`), `Sister` (`combobox`), `Brother` (`combobox`), `Children Boy` (`combobox`), `Children Girl` (`combobox`).
  - Mark `App No` as pre-filled/read-only (verify match; skip write when already matching/disabled).
- Flag ambiguous mappings for manual review rather than guessing; preserve missing values.

## 4. High-Speed Text Entry (10 Editable Textboxes + 1 Read-Only)
- Hierarchy: UIA `ValuePattern.SetValue` → direct control write → clipboard paste (when long) → fast keyboard typing (zero artificial human delays in high-speed mode).
- Skip fields already holding the expected value (case-insensitive check where app auto-uppercases, e.g., `Kallur` ↔ `KALLUR`).
- Avoid redundant focus clicks and unnecessary `clear_field()` calls when ValuePattern succeeds or field is empty.

## 5. Advanced 4-Tier Dropdown Automation (26 ComboBoxes, No Search Box)
- **Method 1:** Direct UIA (`SelectionItemPattern` / `ExpandCollapsePattern` / native list item lookup).
- **Method 2:** Session option-list caching (harvest options when opened, reuse without reopening; invalidate on cascading parent change).
- **Method 3:** Verified keyboard navigation (`Home` / `End` / arrow / prefix jump with live read-back verification before `Enter` — never blind `Down × N`).
- **Method 4:** Visual scrolling fallback (open popup, detect popup bounds above or below control, local OCR visible items, bounded scroll down with stall detection, click exact normalized match, verify).
- **Strict Safety Rule:** Exact normalized match required for sensitive domain dropdowns (`Cast`, `Sub Cast`, `Religion`, `Mother Tongue`, `Nakshatra`, `Rashi`, `Pada`, `Health Info`, `Any Disability`, `Education`, `Height`, `Weight`, `District`, `State`). Unfound options must be marked for manual review, never substituted with a similar option.

## 6. Independent Panel Scrolling
- Maintain independent scroll states for LEFT (source) and RIGHT (destination).
- Never scroll LEFT after source extraction is complete.
- Scroll RIGHT adaptively to keep each target control comfortably inside the visible viewport, re-sync UIA bboxes after scrolling, detect bottom/stall, and recover cleanly from transient focus loss.

## 7. Date & Special Fields (`DateTimePicker` for DOB)
- Support **both**:
  1. Single WinForms `DateTimePicker` (`Date Of Birth`, format `DD Month YYYY`, e.g., `23 December 1988`) via ValuePattern / segment keyboard entry / MonthCalendar navigation, AND
  2. Legacy 3-ComboBox `DateGroupTarget` (backward compatibility with existing tests/mock forms).
- Verify the complete date semantically (`date_tokens` / `dates_match`) regardless of display format.

## 8. Complete Record Workflow, Human Approval Gate & Post-Upload Transition
- Hard completion gate before upload: every required/source-backed field must be `VERIFIED` or `ALREADY_CORRECT` (`UNKNOWN` never counts as verified).
- Generate structured pre-upload validation report (matched, unverified, failed, missing fields).
- **Explicit human approval gate** (`require_upload_approval`) before clicking `Upload Details` and confirming `Upload Member Profile Confirmation` → `Yes`.
- After upload: wait through `MPF (Uploading Form)` until `upload has been completed successfully.`, click **`Load Another Form`** (when running multi-record batch), wait through `MPF (Downloading Form)` until the new `App No` appears in `MPF (Form Filling Page)`, invalidate per-record caches, and repeat.

## 9. Reliability, Performance & Dashboard
- Target dramatic speedup over the 300 s manual baseline (goal: <15–30 s per record on active filling, excluding server upload/download waits).
- Dashboard must expose `START`, `PAUSE`, `RESUME`, `STOP` controls, rich per-subsystem status (source extraction, mapping confidence, text/dropdown/scroll status, verified/failed/missing counts, timing, error history), and never overlap/occlude OCR reads (`WDA_EXCLUDEFROMCAPTURE` + corner placement).
