# Database Architecture and Schema

**Document Purpose:** Documents ATLAS AI's persistent database architecture (`memory.db`), its exact SQLite schema, concurrency control, and all non-SQLite persistence layers (JSON files and in-memory caches).  
**Implementation Status:** `VERIFIED` (verified directly against `atlas/memory/store.py` and read-only inspection of `memory.db`)

---

## 1. Database Technology & Design

- **Engine:** Embedded **SQLite 3** via Python standard library `sqlite3` (`atlas/memory/store.py:12`).
- **Database File:** `memory.db` in the working directory by default, configurable via `MEMORY_DB_PATH` (`MemoryConfig.db_path` in `atlas/config.py:265`). Tests pass `":memory:"`.
- **Concurrency & Thread Safety:** Opens one connection per `MemoryStore` instance with `check_same_thread=False`, `sqlite3.Row` row factory, and guards schema creation, writes, reads, and close operations with a `threading.RLock()` (`atlas/memory/store.py:43-48`).
- **Schema Initialization:** Automatically executes `_SCHEMA` (`CREATE TABLE IF NOT EXISTS ...`) on instantiation — no external migration tool (`Alembic`/`Flyway`) is used or needed.
- **Scope:** Intentionally lightweight — stores **only** learned label aliases (`aliases`) and generic key-value metadata (`meta`). Subject form records are **never** persisted inside `memory.db`.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    ALIASES {
        TEXT variant PK "Normalized or displayed source label variant"
        TEXT canonical "Canonical destination field label"
        TEXT created_at "UTC ISO timestamp default datetime('now')"
        TEXT updated_at "UTC ISO timestamp updated on conflict"
        INTEGER hits "Resolution hit counter default 0"
    }

    META {
        TEXT key PK "Arbitrary metadata key"
        TEXT value "String metadata value (nullable)"
    }
```

*(Note: `aliases` and `meta` are independent tables with **no foreign-key relationships**.)*

---

## 3. Exact DDL Schema (`atlas/memory/store.py:18-30`)

Verified identically against both source code and `SELECT sql FROM sqlite_master` on the live `memory.db` file (which contained `0` rows in `aliases` and `0` rows in `meta` at baseline):

```sql
CREATE TABLE IF NOT EXISTS aliases (
    variant      TEXT PRIMARY KEY,
    canonical    TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now')),
    hits         INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
```

---

## 4. Non-SQLite Persistence & In-Memory Stores

| Store | Format / Backing | Location | Purpose | Persistence Scope | Source Reference |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`plugins/mpf/field_mapping.json`** | Static JSON | Tracked in Git | MPF window keywords, 56 fields, 125 aliases, 44 AutomationIds | Permanent (read-only at runtime) | `plugins/mpf/field_mapping.json` |
| **`UiaFieldMap` (`field_map.json`)** | JSON | `debug/mpf/field_map.json` | Serialized left labels, right fields, upload button, mappings | Per-run debug artifact | `atlas/mapping/uia_map.py` |
| **Phase 1 Extraction Outputs** | JSON | `debug/mpf_read/record_N.json`, `validation_N.json` | Complete 38-field record + 10-point validation report | Per-run output | `main.py` (`cmd_mpf_read`) |
| **`UniversalPerformanceReport`** | JSON | User-specified path (`debug/performance/universal_run.json`) | Web/universal run metrics & launch counts | Explicit `.save()` / `.from_file()` | `atlas/universal/performance.py` |
| **`MethodLearner` Profiles** | Python `dict` | In-memory only | Per-`(application, field)` method speed & success history (max 50 entries) | Process/engine lifetime (`snapshot()` available, no disk auto-save) | `atlas/universal/learning.py` |
| **`UiaBackend` Caches** | Python `dict` | In-memory singleton | Scroll containers (`3 s` TTL), dropdown options (`600 s` TTL), Win32 snapshots | Process lifetime | `atlas/observe/uia.py` |
| **`SceneAnalyzer` Cache** | Python `dict` | In-memory | Perceptual 8×-strided MD5 image hash → `SceneDescription` (`2.0 s` TTL) | Process lifetime | `atlas/vision/scene.py` |

---

## 5. Related Documents

- [Database Data Dictionary & CRUD](./database-data-dictionary-and-crud.md)
- [Environment & Database Configuration](../10-INSTALLATION-AND-DEPLOYMENT/environment-and-database-configuration.md)
- [Maintenance, Logging & Monitoring](../11-MAINTENANCE-AND-OPERATIONS/maintenance-logging-and-monitoring.md)
