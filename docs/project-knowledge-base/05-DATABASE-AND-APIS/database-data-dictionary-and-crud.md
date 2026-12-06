# Database Data Dictionary and CRUD Operations

**Document Purpose:** Column-level data dictionary for `memory.db` and exact SQL CRUD operations implemented in `atlas/memory/store.py`.  
**Implementation Status:** `VERIFIED` (source: `atlas/memory/store.py:1-123`)

---

## 1. Data Dictionary

### Table: `aliases`
Stores runtime-learned mappings from variant source labels (e.g., `"DOB"`, `"Genlder"`) to canonical destination labels (e.g., `"Date Of Birth"`, `"Gender"`).

| Column | SQLite Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| **`variant`** | `TEXT` | `PRIMARY KEY` | — | Trimmed variant label string learned from user/controller/verified fuzzy match |
| **`canonical`** | `TEXT` | `NOT NULL` | — | Trimmed canonical label name that `variant` resolves to |
| **`created_at`** | `TEXT` | `NOT NULL` | `datetime('now')` | UTC creation timestamp (`YYYY-MM-DD HH:MM:SS`) |
| **`updated_at`** | `TEXT` | `NOT NULL` | `datetime('now')` | UTC timestamp updated on every `ON CONFLICT(variant) DO UPDATE` |
| **`hits`** | `INTEGER` | `NOT NULL` | `0` | Incremented by `1` each time `resolve_alias(variant)` matches this row |

### Table: `meta`
Stores arbitrary application key-value metadata strings.

| Column | SQLite Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| **`key`** | `TEXT` | `PRIMARY KEY` | — | Unique string key |
| **`value`** | `TEXT` | Nullable | `NULL` | String value associated with `key` |

---

## 2. Exact CRUD Operations (`MemoryStore`)

All SQL queries use parameterized `?` placeholders (zero SQL string interpolation / SQL injection risk).

| Operation | Method (`atlas/memory/store.py`) | SQL Executed | Locking & Behaviour |
| :--- | :--- | :--- | :--- |
| **Create / Update Alias** | `learn_alias(variant, canonical)` (`L66-L83`) | `INSERT INTO aliases (variant, canonical) VALUES (?, ?) ON CONFLICT(variant) DO UPDATE SET canonical = excluded.canonical, updated_at = datetime('now')` | Strips whitespace; no-ops if empty or `MEMORY_ALIAS_LEARNING=false`; commits under `self._lock`. |
| **Read Single Alias (+ Hit Increment)** | `resolve_alias(variant) -> str \| None` (`L52-L64`) | `SELECT canonical FROM aliases WHERE variant = ?` followed by `UPDATE aliases SET hits = hits + 1 WHERE variant = ?` | Note: initial `SELECT` runs outside `self._lock`; subsequent `UPDATE` + `commit()` run inside `self._lock`. |
| **Read All Aliases** | `all_aliases() -> dict[str, str]` (`L85-L88`) | `SELECT variant, canonical FROM aliases` | Runs under `self._lock`; called at `Assistant.__init__` to seed `SemanticMapper` and by `Controller.cmd_aliases`. |
| **Delete Alias** | `forget_alias(variant)` (`L90-L93`) | `DELETE FROM aliases WHERE variant = ?` | Runs under `self._lock` and commits immediately. |
| **Upsert Metadata** | `set_meta(key, value)` (`L95-L102`) | `INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value` | Runs under `self._lock` and commits. |
| **Read Metadata** | `get_meta(key, default=None)` (`L104-L106`) | `SELECT value FROM meta WHERE key = ?` | Returns `str(row["value"])` or `default`. |
| **Close Connection** | `close()` / `__exit__()` (`L108-L120`) | `commit()` + `close()` | Under `self._lock`; swallows `sqlite3.Error` safely during teardown. |

---

## 3. Lifecycle & Callers in the Codebase

- **Startup Read:** `Assistant.__init__` (`atlas/assistant/assistant.py:98`) loads `self._memory.all_aliases()` into `SemanticMapper`.
- **Runtime Write:** Triggered via `Controller.cmd_learn_alias` (`POST /command` with `command="learn_alias"`) and verified fuzzy alias persistence hooks.
- **Tests:** Verified by `tests/test_memory.py` (`7` unit tests using `":memory:"` and temporary files).

---

## 4. Related Documents

- [Database Architecture & Schema](./database-architecture-and-schema.md)
- [Complete API Reference](./complete-api-reference.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
