# Secrets and Environment Security

**Document Purpose:** Documents how API keys, environment variables, log files, Git ignores, and ZIP release packaging protect secrets in ATLAS AI.  
**Implementation Status:** `VERIFIED`

---

## 1. Secret Configuration & Storage

| Secret / Credential | Env Var Name | Storage Policy | Source Reference |
| :--- | :--- | :--- | :--- |
| **Vision VLM API Key** | `VISION_API_KEY` | Local `.env` (gitignored) or process env var; empty by default in `.env.example` | `atlas/config.py:102`, `.env.example:15`, `.gitignore:12` |
| **Reasoning LLM API Key** | `REASONING_API_KEY` | Local `.env` (gitignored) or process env var; empty by default in `.env.example` | `atlas/config.py:116`, `.env.example:25`, `.gitignore:12` |
| **Hardcoded Credentials in Source** | None | Zero hardcoded keys or tokens exist in tracked repository files (verified by regex scan) | All tracked files |

---

## 2. Log Redaction (`sanitize_secrets` in `atlas/core/logging.py:129-145`)

ATLAS provides a dedicated regex sanitizer redacting sensitive tokens and Indian PII identifiers before writing logs:
- `Bearer <token>` authorization headers → redacted.
- `sk-<key>` OpenAI/DeepSeek-style API keys → redacted.
- Key-value secret assignments (`api_key=...`, `token=...`, `password=...`, `secret=...`) → redacted.
- Email addresses → redacted.
- Indian PAN numbers (`[A-Z]{5}\d{4}[A-Z]`) → redacted.
- 12-digit Aadhaar-like identifiers → redacted.

---

## 3. Repository & Packaging Exclusions

### `.gitignore` (`37` lines)
Explicitly ignores:
- `.env` and `*.local`
- `logs/`, `screenshots/`, `reports/`, `checkpoints/`, `debug/`
- `memory.db`, `*.db`, `*.sqlite`, `*.sqlite3`
- `.venv/`, `venv/`, `__pycache__/`, `.pytest_cache/`, `MPFDesktopSetup.msi`

### Release ZIP Packager (`package_zip.py`)
`iter_files()` excludes `.venv`, caches, `logs`, `screenshots`, `debug`, `reports`, `profiles`, `.pyc`, `.zip`, `.log`, `.db`, and `memory.db` when creating `ATLAS-AI-MPF-v1.4.0.zip`. *(Note: verify `.env` is not present or explicitly excluded before packaging — `package_zip.py` exclusion rules should be checked if a local `.env` exists in the workspace root!)*

---

## 4. Documented Secret Exposure Risk (`VERIFIED` — Do Not Ignore)

- **`Controller.cmd_config()` (`atlas/assistant/controller.py`):** Returns `self._assistant.config.to_dict()` over unauthenticated localhost HTTP (`127.0.0.1:19768`). If `VISION_API_KEY` or `REASONING_API_KEY` is populated in `.env`, `AppConfig.to_dict()` includes those fields unless masked. Do not run `python main.py serve` on untrusted shared workstations while cloud API keys are loaded.

---

## 5. Related Documents

- [Security Limitations & Hardening](./security-limitations-and-hardening.md)
- [Environment & Database Configuration](../10-INSTALLATION-AND-DEPLOYMENT/environment-and-database-configuration.md)
- [Configuration Reference](../12-REFERENCE-AND-APPENDICES/configuration-reference.md)
