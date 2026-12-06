# Data Flow

**Document Purpose:** Traces how data enters ATLAS AI, how it is cleaned, structured, validated, transformed, persisted, and emitted across every pipeline stage.  
**Implementation Status:** `VERIFIED`

---

## 1. Complete Data Flow Diagram

```mermaid
flowchart TB
    subgraph SRC["Data Sources"]
        S1["Win32 WM_GETTEXT / Child Labels / COM UIA"]
        S2["Screen Capture RGB (mss / ImageGrab / PrintWindow)"]
        S3["Playwright DOM (_DISCOVER_JS / _INSPECT_JS)"]
        S4["Config (.env) & Plugin JSON (field_mapping.json)"]
        S5["SQLite memory.db (aliases, meta)"]
    end

    subgraph PROC["Cleaning, Extraction & Mapping"]
        P1["Noise Filter (is_noise_label: 42 exact + 10 headers + 14 fragments + timer regex)"]
        P2["OCR / VLM Perception (PaddleOCR / Tesseract / OpenAI / Gemini / RuleVision)"]
        P3["Source Consolidation (MpfSourceReader / RecordBuilder / SourceReader)<br/>-> SourceRecord + ExtractedField[38]"]
        P4["SemanticMapper (Pass 1 Exact/Alias + Pass 2 rapidfuzz)<br/>+ AliasResolver + value_shape.value_ok"]
        P5["Value Repair (repair_value: pincode, phone, ISO->DD/MM/YYYY, numeric)<br/>+ normalize_source_value (OCR code-prefix repair)"]
    end

    subgraph ACT["Execution & Verification"]
        A1["FillPlan / PendingFieldQueue (ordered top->bottom, left->right)"]
        A2["ControlEngine (Mouse/Keyboard/Clipboard/WM_*) or DomControlEngine"]
        A3["Read-Back Verification (UIA / DOM / Clipboard / OCR)<br/>-> VerificationResult (MATCH / MISMATCH / UNKNOWN)"]
    end

    subgraph OUT["Outputs & Persistence"]
        O1["Target Form Submission (MPF Upload Details / Web Submit)"]
        O2["SQLite memory.db (learn_alias on verified fuzzy matches)"]
        O3["JSON Artifacts (record_N.json, validation_N.json, field_map.json, diag-*, run_metrics.json)"]
        O4["Rotating Logs (logs/atlas_*.log + 7 category logs + errors.log, sanitized)"]
        O5["Optional Excel Export (WORKFLOW_EXCEL_PATH .xlsx)"]
        O6["In-Process EventBus -> Dashboard / Overlay / MpfWorkflow"]
    end

    S1 --> P1
    S2 --> P2 --> P1
    S3 --> P4
    S4 --> P4
    S5 --> P4
    P1 --> P3 --> P4 --> P5 --> A1 --> A2 --> A3
    A3 -->|Verified| O1
    A3 -->|Verified fuzzy alias| O2
    P3 --> O3
    A3 --> O3
    A3 --> O4
    O1 --> O5
    A3 --> O6
```

---

## 2. Stage-by-Stage Data Transformations

### Stage 1: Raw Capture & Normalization
- **Image Capture (`atlas/vision/capture.py`):** `mss` returns BGRA buffers converted to `np.ndarray` RGB `(H, W, 3)` wrapped in `ClientArea(image, left, top, width, height)`. Mixed-DPI `PrintWindow` captures are scaled via `PIL.Image.BILINEAR` using `GetDpiForWindow / GetDpiForMonitor` and composited with visible same-PID `ComboLBox` popups.
- **Win32 Text (`atlas/understanding/mpf_source_reader.py`):** `_win32_full_text(hwnd)` queries `WM_GETTEXTLENGTH` and allocates an exact UTF-16 buffer (capped at 256 KB) for `WM_GETTEXT`, avoiding the 256-char truncation of single-line `_win32_dtp_text`.
- **OCR Line Reconstruction (`reconstruct_ocr_lines`):** Groups `OcrText` tokens within `max(10, height // 2)` px vertically, sorts left-to-right, glues adjacent `:`, and computes line confidence as `min(token.confidence)`.

### Stage 2: Noise Filtering & Label-Value Splitting
- `is_noise_label()` (`atlas/mapping/uia_map.py`) discards:
  - 42 exact chrome labels (`Project Details`, `Shift Details`, `Shift Time Left`, `Start MPF`, `Upload Details`, etc.).
  - 10 section/page headers (`Member Basic Information`, `MPF (Form Filling Page)`, etc.).
  - 14 phrase fragments and `HH:MM(:SS)` countdown timers.
  - Run-on instruction sentences (`>= 6` words ending in `.`/`!`/`…` or containing `;`/`—`).
- `_split_label_value_line()` (`mpf_source_reader.py`) splits on first `:`/`：`, semicolon when left side is a known MPF label, or longest-prefix known-label matching when OCR drops the colon. Multi-line wrapped values attach to the preceding field.

### Stage 3: Value Normalization & Dual-Value Provenance
- `MpfSourceReader` **always preserves verbatim `original_value`** alongside `normalized_value`:
  - Trailing period stripped (`"68 Kgs."` → `"68 Kgs"`) unless an initial (`"M.A."` / single letter).
  - Slash spacing normalized (`"Kumbha/Aquarius"` → `"Kumbha / Aquarius"`).
  - 6-digit pincodes stripped of spaces/punctuation.
  - Section codes (`MBI`/`RAI`/`PHI`/`FAI`/`ECI`) repair 3rd-char OCR `I/1/L/|` confusion (`"FAL462..."` → `"FAI462..."`, `"EC1547..."` → `"ECI547..."`) ONLY when the first 2 characters already match the field's expected prefix, length `>= 11`, and suffix normalizes to digits — never masking swapped codes (`"RAI..."` under `mbi_code` stays flagged `AMBIGUOUS`).
- `repair_value()` (`atlas/understanding/value_shape.py`) repairs text inputs before typing:
  - `pincode` → removes `[\s\-]`
  - `phone` → strips `\D`
  - `date` → converts `YYYY-MM-DD` to `DD/MM/YYYY`
  - `numeric` → removes internal spaces

### Stage 4: Verification Comparison Normalization
`normalize_for_compare()` (`atlas/act/verify.py`) normalizes read-back values without mutating stored data:
- Boolean synonyms (`yes/true/on/checked/1` → `"1"`, `no/false/off/unchecked/0` → `"0"`).
- Currency symbol removal and thousand-comma collapsing.
- `dates_match()` parses multi-format dates (`18 October 1994`, `18/10/1994`, `1994-10-18`, etc.) into `(day, month, year)` tuples via `date_tokens()`.
- `_file_match()` handles browser `C:\fakepath\file.pdf` read-backs by comparing basenames.

### Stage 5: Data Retention & Deletion
- **In-memory data:** Cleared on `_invalidate_stale_state()` between records and on process exit.
- **Logs (`logs/`):** Automatically rotated at `10 MB` and purged after `30 days` by Loguru (`atlas/core/logging.py`).
- **Debug/screenshots/exports (`debug/`, `screenshots/`, `.xlsx`):** No automatic deletion daemon exists (`VERIFIED`); operators manage cleanup manually.
- **SQLite aliases (`memory.db`):** Retained indefinitely unless deleted via `MemoryStore.forget_alias(variant)` or removing `memory.db`.

---

## 3. Related Documents

- [Data Processing & Source Extraction Pipeline](../07-ALGORITHMS-AND-AI/data-processing-and-source-extraction-pipeline.md)
- [Database Architecture & Schema](../05-DATABASE-AND-APIS/database-architecture-and-schema.md)
- [Privacy & Data Handling](../08-SECURITY-AND-PRIVACY/privacy-and-data-handling.md)
