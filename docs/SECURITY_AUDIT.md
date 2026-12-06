# ATLAS AI — Security, Privacy & Operational Safety Audit

**Version:** `1.4.0`
**Branch:** `prod/mpf-v73-readiness`
**Audit Date:** 2026-12-06
**Verification Suite:** `tests/test_security_hardening.py` (10 / 10 passed), `tests/test_sandbox.py`, `tests/test_controller.py`, `tests/test_config.py`, `tests/test_memory.py`

---

## 1. Executive Summary

ATLAS AI automates sensitive Indian matrimonial / demographic member profile records (**MRJ Associates — MPF Form Filling Software 7.3**) on Windows desktops. Because the agent exercises real mouse and keyboard input, accesses local screenshots, maintains a SQLite state ledger, and exposes an optional localhost HTTP command bridge (`atlas serve`), a full security, privacy, and operational safety audit was conducted and hardened before release.

All P0/P1 security vulnerabilities discovered during the production readiness audit have been remediated and covered by automated regression tests.

---

## 2. Threat Model & Hardening Matrix

| # | Control Area | Pre-Audit Gap | Remediation Implemented | Code Reference | Test Verification |
|---|---|---|---|---|---|
| 1 | **HTTP Command Bridge Auth (`atlas serve`)** | Unauthenticated localhost HTTP endpoints accepted any `POST` body without token or strict path check | Added `ControllerConfig.api_token` (`CONTROLLER_API_TOKEN`); auto-generates cryptographically random 32-char ephemeral token (`secrets.token_urlsafe(24)`) when unset; validates `X-Atlas-Token` or `Authorization: Bearer` via constant-time `hmac.compare_digest` (`401` on mismatch) | `atlas/config.py`, `atlas/assistant/controller.py`, `main.py` (`cmd_serve`) | `test_command_server_enforces_token_auth_strict_paths_and_body_limits` |
| 2 | **HTTP Path Routing, Payload Size & Allowlist** | Accepted arbitrary paths and unbounded request bodies | Enforced strict route allowlist (`GET /`, `GET /health`, `GET /command`, `POST /command`; `404` otherwise), `64 KB` max body size (`413`), malformed JSON rejection (`400`), `ALLOWED_COMMANDS` allowlist, and `max_records >= 0` integer validation | `atlas/assistant/controller.py` | `test_command_server_enforces_token_auth_strict_paths_and_body_limits`, `tests/test_controller.py` |
| 3 | **Secret Redaction in Config Serialization** | `AppConfig.to_dict()` exported raw `vision.api_key`, `reasoning.api_key`, and `controller.api_token` in plaintext | Added `redact_secrets=True` default to `AppConfig.to_dict()`, replacing non-empty secrets with `"***REDACTED***"` | `atlas/config.py` | `test_config_to_dict_redacts_api_keys_and_controller_token` |
| 4 | **Log & Trace PII/Secret Sanitization** | Need to guarantee Bearer tokens, OpenAI/API keys, emails, Indian PAN, and Aadhaar numbers never leak into logs | Verified `sanitize_secrets()` redacts Bearer tokens, `sk-...` API keys, email addresses, PAN (`[A-Z]{5}\d{4}[A-Z]`), and 12-digit Aadhaar patterns | `atlas/core/logging.py` | `test_sanitize_secrets_redacts_tokens_and_indian_pii` |
| 5 | **Target Window & Modal PID Isolation** | `_click_mpf_dialog_button()` previously checked arbitrary foreground windows without PID verification | Restricted modal dialog scanning strictly to visible top-level windows whose `GetWindowThreadProcessId` equals the attached target MPF process PID — ATLAS can **never** click `Yes` on an unrelated Windows dialog | `atlas/assistant/assistant.py` (`_click_mpf_dialog_button`) | `tests/test_mpf_simulator_e2e.py`, code audit |
| 6 | **Execution Sandbox Boundary & Metrics** | `ExecutionSandbox.detach()` lacked thread lock protection and blocked clicks did not increment `_blocked_actions` | Wrapped `detach()` in `self._lock` and incremented `self._blocked_actions` on every blocked click/action outside the attached client rectangle or wrong foreground PID | `atlas/act/sandbox.py` | `test_sandbox_increments_blocked_actions_counter`, `tests/test_sandbox.py` |
| 7 | **Persistent Duplicate-Submission Prevention** | In-memory tracking could not stop double-uploading a record if ATLAS crashed or restarted after clicking `Upload Details` / `Yes` | Added persistent SQLite `record_lifecycle` table (`APPROVED` → `SUBMITTED` → `CONFIRMED`/`NEXT_RECORD_READY` or `UNCERTAIN`). Persists `SUBMITTED` **before** clicking `Yes`; blocks re-submission of any locked state across restarts | `atlas/memory/store.py`, `atlas/workflow/loop.py` (`_submit_field_driven`) | `test_persistent_duplicate_submission_ledger_blocks_resubmit_across_restarts` |
| 8 | **Sensitive Dropdown Zero-Guessing Policy** | Incorrect caste/religion/education/height/weight selection causes severe data corruption | Early O(1) read-only check verifies exact normalized option presence before mutating `SelectedIndex`; missing sensitive options immediately press `Escape`, mark field for manual review, and block `Upload Details` | `atlas/act/controls.py`, `atlas/act/executor.py`, `atlas/workflow/loop.py` | `test_unavailable_sensitive_option_never_guesses_and_blocks_upload` |
| 9 | **Emergency Stop / Pause Hotkey Integrity** | Programmatic `Escape` (used to close dropdown popups) risked self-triggering the global `ESC` pause hotkey | Added thread-safe `suppress_escape_hotkey(0.25)` window called exclusively by `HumanKeyboard.escape()`; real human `ESC` / `CTRL+SHIFT+Q` still immediately pauses/stops execution | `atlas/act/hotkeys.py`, `atlas/act/keyboard.py` | `test_escape_hotkey_suppressed_during_programmatic_escape` |
| 10 | **Bounded Screenshot Disk Retention** | Debug screenshots could accumulate indefinitely on disk containing member PII | Added `ObserveConfig.max_screenshots` (`OBSERVE_MAX_SCREENSHOTS=200`) and `prune_old_screenshots()` invoked from `AgentLoop._snapshot()` to remove oldest PNGs beyond quota | `atlas/config.py`, `atlas/vision/capture.py`, `atlas/workflow/loop.py`, `atlas/assistant/assistant.py` | `test_prune_old_screenshots_enforces_retention_limit` |
| 11 | **Safe Release Packaging (`package_zip.py`)** | Release bundles must never ship `.env`, secrets, databases, logs, recordings, or local `.git` history | Explicitly excluded `.git`, `venv`, `.venv`, `checkpoints`, `build`, `dist`, `.env`, `.env.*` (except `.env.example`), `*.local`, `*.db`, `*.sqlite*`, `*.xlsx`, `*.log`, `*.mp4`, `*.msi`, `*.key`, `*.pem` | `package_zip.py` | `test_package_zip_excludes_secrets_git_db_and_excel` + live ZIP build audit (`bad_files=[]`) |
| 12 | **Strict Local-First Execution & Zero Secret Commits** | Cloud vision APIs could be inadvertently invoked or `.env` committed | `.env` is gitignored; MPF v7.3 workflow runs 100% locally (`0` cloud VLM calls, `0` OCR calls in standard WinForms UIA read path); `.env.example` contains placeholders only | `.gitignore`, `.env.example`, `atlas/understanding/mpf_source_reader.py` | `test_mpf_source_reader_uia_mode_never_triggers_ocr`, `git status` audit |

---

## 3. Data Privacy & Local Processing Posture

1. **Zero Cloud Transmission in Standard MPF Execution:**
   - All MPF left-panel reading (`MpfSourceReader`), right-panel field mapping (`UiaFieldMap`), mouse/keyboard actuation (`PyAutoGuiDriver`, `HumanMouse`, `HumanKeyboard`), and verification run **100% locally on Windows**.
   - Even when visual fallback is needed on owner-drawn panels, PaddleOCR executes strictly on local CPU with zero external API calls.
2. **Local Data Artifacts & Operator Hygiene:**
   - `memory.db` (SQLite alias cache and `record_lifecycle` ledger) stays local and is excluded from Git and release ZIP packages.
   - Debug screenshots in `debug/screenshots/` are automatically pruned to `OBSERVE_MAX_SCREENSHOTS` (default `200`). Operators handling regulated PII should periodically purge `debug/` and `logs/` after shift completion or set `OBSERVE_MAX_SCREENSHOTS=20`.
3. **Human-in-the-Loop Upload Gate:**
   - Operators can enable `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true` in `.env` to require explicit human confirmation before clicking `Upload Details` on every record.

---

## 4. Static & Packaging Verification Evidence

- **Unit & Security Test Suite (`tests/test_security_hardening.py`):** `10 / 10 PASSED`
- **ZIP Bundle Audit (`python package_zip.py`):** `ATLAS-AI-MPF-v1.4.0.zip` built cleanly (`291 files`, `854 KB`), verified `0` forbidden files (`.env`, `.git`, `*.db`, `*.sqlite*`, `*.xlsx`, `*.log`, `*.mp4`, `*.key`, `*.pem`).
- **Repository Hygiene Check:** Verified no plaintext API keys, bearer tokens, `.env` files, or production member data are staged or committed on `prod/mpf-v73-readiness`.

---

## 5. Residual Operational Recommendations

1. **Live Production MPF Binary Verification (`PRODUCTION PENDING`):** On first run against the real `MRJ Associates — MPF Form Filling Software (7.3)` binary, run with `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true` and `--max-records 1` to visually verify PID matching, `#32770` confirmation dialog detection, and `record_lifecycle` locking before unattended multi-record batches.
2. **Firewall & Loopback Binding:** Keep `atlas serve` bound strictly to `127.0.0.1` (default) and supply a strong `CONTROLLER_API_TOKEN` whenever remote/IDE bridge orchestration is used.
