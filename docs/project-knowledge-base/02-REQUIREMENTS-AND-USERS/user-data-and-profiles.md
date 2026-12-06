# User Data and Profiles

**Document Purpose:** Documents every category of user/subject data handled by ATLAS AI, how data is structured, where it is stored or exported, and what user-profile mechanisms do or do not exist.  
**Privacy Notice:** All example values below are 100% synthetic/fictional (matching `tools/mpf_simulator/synthetic_records.py` and `docs/PHASE1_STRUCTURED_RECORD_EXAMPLE.json`). Zero real personal data is stored or published here.  
**Implementation Status:** `VERIFIED`

---

## 1. Distinction: Operator Accounts vs. Processed Subject Records

ATLAS AI does **not** have operator user accounts, user profiles, login credentials, or account management screens (`NOT APPLICABLE`). Instead, it handles two distinct categories of data:

1. **Transient Subject Form Records (In-Memory + Optional Debug/Export Artifacts):** Member profile data read from the target application's left source panel and typed/selected into the right destination form (or web form).
2. **Persistent Learning & Telemetry Metadata:** Label-alias mappings persisted in local SQLite (`memory.db`), in-memory web method timings (`MethodLearner`), and diagnostic/log files.

---

## 2. MPF v7.3 Subject Record Data Categories (38 Canonical Fields)

Defined in `atlas/understanding/source.py:26-75` (`MPF_SECTION_SCHEMA`) and `atlas/understanding/mpf_source_reader.py:69-113` (`MPF_FIELD_SPECS`):

| Section Key | Fields (Canonical Keys) | Required Count | Fictional Example Values | Sensitivity Level |
| :--- | :--- | :---: | :--- | :--- |
| **`member_basic`** (11 fields) | `app_no`, `mbi_code`, `full_name`, `gender`, `dob`, `marital_status`, `state`, `district`, `taluk` (opt), `pincode` (opt), `house_type` | 9 req / 2 opt | `50001144`, `MBI1344043868`, `SNEHA VARMA`, `Female`, `18 October 1994`, `Married`, `Karnataka`, `Ballari`, `PALAKKAD`, `411194`, `Own` | **High (PII)** — name, DOB, location |
| **`religious_astro`** (8 fields) | `rai_code`, `mother_tongue`, `religion`, `cast`, `sub_cast` (opt), `nakshatra`, `rashi`, `pada` | 7 req / 1 opt | `RAI2540572182`, `Kannada`, `Hindu`, `Palaya`, `Revati`, `Kumbha / Aquarius`, `4th Pada` | **High (Sensitive Cultural/Demographic)** |
| **`physical_habits`** (6 fields) | `phi_code`, `health_info`, `any_disability`, `diet`, `height`, `weight` | 6 req / 0 opt | `PHI3550565454`, `No Health Problems`, `None`, `Veg`, `5.07 / 67 in / 170.2 cm / 1.70 m`, `64 Kgs` | **High (Health / Medical)** |
| **`family_information`** (9 fields) | `fai_code`, `father_status`, `father_name` (opt), `mother_status`, `mother_name` (opt), `sister` (opt), `brother` (opt), `children_boy` (opt), `children_girl` (opt) | 3 req / 6 opt | `FAI4695923749`, `Retired`, `RAMESH RAO`, `Homemaker`, `SITA RAO`, `No Sister`, `1 Brother`, `No Boy`, `No Girl` | **High (Family PII)** |
| **`education_career`** (4 fields) | `eci_code`, `education`, `emp_status`, `annual_income` | 4 req / 0 opt | `ECI5924418596`, `B.E / B.Tech`, `Private Sector`, `4 Lakh to 6 Lakh Annually` | **Medium-High (Financial/Career)** |

Additional generic/web fields supported by `DEFAULT_ALIASES` (`atlas/mapping/mapper.py`) and `plugins/mpf/field_mapping.json`: `email`, `mobile`/`phone`, `address`, `aadhaar`, `pan`, `passport`, `occupation`, `annual_income`, `remarks`, `declaration` (boolean consent).

---

## 3. Where Data Is Stored, Transmitted, or Retained

| Storage / Channel | What Is Stored | Location | Retention / Lifecycle | Source Reference |
| :--- | :--- | :--- | :--- | :--- |
| **SQLite Alias Memory** | Label-to-canonical aliases ONLY (`variant`, `canonical`, `hits`, timestamps) + key/value `meta`. **Does NOT store subject records.** | `memory.db` (`MEMORY_DB_PATH`) | Persistent until deleted or `forget_alias()` called | `atlas/memory/store.py` |
| **Phase 1 Read-Only JSON Output** | Structured 38-field `record_N.json`, `validation_N.json`, and optional cropped screenshots | `debug/mpf_read/` (configurable `--out`) | Persists on disk until operator deletes folder (gitignored) | `main.py` (`cmd_mpf_read`) |
| **Debug & Diagnostic Bundles** | Full/window screenshots (`screen.png`, `window.png`, `left_panel.png`, `right_panel.png`), `ui_tree.json`, `scene.json`, `field_map.json`, `validation_report_N.json`, `session/record.json` | `debug/mpf/` & `screenshots/` | Persists on disk (gitignored; contains visible record text!) | `atlas/diagnostics.py`, `atlas/workflow/loop.py` |
| **Optional Excel Export** | One row per processed record (App No, fields, status, timestamps) | User-configured `WORKFLOW_EXCEL_PATH` (`--excel`) | Persists on disk | `atlas/workflow/loop.py` (`_append_excel_row`) |
| **Rotating Logs** | Action/UIA/OCR/timing/focus/verification/watchdog logs | `logs/` (`LOG_FOLDER`) | `10 MB` rotation, `30 days` retention; `sanitize_secrets()` redacts tokens/emails/PAN/Aadhaar | `atlas/core/logging.py` |
| **Optional External VLM / LLM APIs** | Base64 PNG screenshots (`OpenAIVisionProvider`/`GeminiVisionProvider`) or failure context JSON (`LLMAdvisor`) — **only when `VISION_API_KEY` or `REASONING_API_KEY` is configured** | Remote OpenAI/DeepSeek/Google endpoint | Governed by external API provider policy (zero transmission in offline `auto`/rule mode) | `atlas/vision/providers.py`, `atlas/reason/provider.py` |

---

## 4. Related Documents

- [Privacy & Data Handling](../08-SECURITY-AND-PRIVACY/privacy-and-data-handling.md)
- [Database Architecture & Schema](../05-DATABASE-AND-APIS/database-architecture-and-schema.md)
- [Secrets & Environment Security](../08-SECURITY-AND-PRIVACY/secrets-and-environment-security.md)
