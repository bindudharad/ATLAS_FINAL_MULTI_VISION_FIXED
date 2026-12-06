# Environment and Database Configuration

**Document Purpose:** Explains how to configure `.env` for offline, MPF desktop, cloud VLM/LLM, and universal web workflows, plus how SQLite (`memory.db`) and `plugins/mpf/field_mapping.json` initialize.  
**Implementation Status:** `VERIFIED`

---

## 1. Environment File Setup (`.env`)

`atlas/config.py:19` executes `load_dotenv()` automatically. Copy `.env.example` to `.env` (never commit `.env` — it is excluded in `.gitignore`).

### Recommended Offline MPF Desktop Profile (Zero Cloud Calls)
```dotenv
# Offline perception & deterministic recovery (no API keys required)
VISION_PROVIDER=auto
VISION_API_KEY=
REASONING_PROVIDER=auto
REASONING_API_KEY=

# Mouse+Keyboard-First high-speed mode
ATLAS_INPUT_MODE=mouse_keyboard
ATLAS_FAST_MODE=true
WORKFLOW_FIELD_DRIVEN=true
WORKFLOW_VERIFY_AFTER_ACTION=true
WORKFLOW_MAPPING_COVERAGE_THRESHOLD=0.95

# Safety: prompt before production upload
WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true

# Universal attach-first: never launch duplicate apps/browsers
AUTO_LAUNCH_TARGET=false
ALLOW_BROWSER_LAUNCH=false
CDP_PORTS=9222,9229,9230

# Local OCR fallback
OCR_ENGINE=paddle
OCR_LANG=en
OCR_PREPROCESS=true

# Persistence & Logging
MEMORY_DB_PATH=memory.db
MEMORY_ALIAS_LEARNING=true
LOG_LEVEL=INFO
LOG_FOLDER=logs
```

### Optional Cloud VLM / LLM Profile (Placeholder Keys Only)
```dotenv
VISION_PROVIDER=openai
VISION_MODEL=gpt-4o-mini
VISION_API_KEY=<YOUR_VISION_API_KEY>
VISION_API_BASE=https://api.openai.com/v1

REASONING_PROVIDER=openai
REASONING_MODEL=gpt-4o-mini
REASONING_API_KEY=<YOUR_REASONING_API_KEY>
REASONING_API_BASE=https://api.openai.com/v1
```
For Google Gemini, set `VISION_PROVIDER=gemini` (`VISION_MODEL=gemini-2.0-flash`) and `REASONING_PROVIDER=gemini` with `<YOUR_GEMINI_API_KEY>`.

---

## 2. Database Setup (`memory.db`)

- **Zero manual setup required:** On first run, `MemoryStore(db_path=config.memory.db_path)` (`atlas/memory/store.py:40-48`) automatically creates `memory.db` (if missing) and executes `CREATE TABLE IF NOT EXISTS aliases (...)` and `CREATE TABLE IF NOT EXISTS meta (...)`.
- **Inspecting `memory.db` safely (read-only):**
```powershell
python -c "import sqlite3; c=sqlite3.connect('file:memory.db?mode=ro', uri=True); print(c.execute('SELECT * FROM aliases').fetchall())"
```
- **Resetting learned aliases:** Stop ATLAS and delete `memory.db` (or call `POST http://127.0.0.1:19768/command` / `MemoryStore.forget_alias(variant)`).

---

## 3. Domain Plugin Configuration (`plugins/mpf/field_mapping.json`)

Loaded automatically by `MpfPlugin` when `PLUGINS_ENABLED=true` and `PLUGINS_DIR=plugins`. Operators or developers can extend:
- `window_keywords` (`6` title patterns)
- `upload_button_labels` (`5` submit labels)
- `fields` (`56` field type/required/readonly/options definitions)
- `aliases` (`125` source-to-canonical label mappings)
- `automation_ids` (`44` UIA AutomationId mappings)

No Python code changes are required to add new label typos or field aliases.

---

## 4. Related Documents

- [Configuration Reference](../12-REFERENCE-AND-APPENDICES/configuration-reference.md)
- [Database Architecture & Schema](../05-DATABASE-AND-APIS/database-architecture-and-schema.md)
- [Secrets & Environment Security](../08-SECURITY-AND-PRIVACY/secrets-and-environment-security.md)
