# Security Limitations and Hardening Recommendations

**Document Purpose:** Transparently documents every verified security weakness or operational risk observed in the current codebase (without modifying application code, per documentation-only scope) and lists prioritized hardening recommendations.  
**Implementation Status:** `VERIFIED` (findings directly confirmed in source code)

---

## 1. Verified Security Limitations

| ID | Finding | Severity | Source Evidence | Impact |
| :---: | :--- | :---: | :--- | :--- |
| **SEC-01** | **Unauthenticated Localhost HTTP Command Server** | **Medium** | `atlas/assistant/controller.py:107-171` | Any local process on the workstation can send `POST http://127.0.0.1:19768` commands (`attach`, `run`, `learn_alias`, `config`, `close`) while `main.py serve` is running. |
| **SEC-02** | **Potential API Key Exposure via `POST config`** | **Medium** | `atlas/assistant/controller.py` (`cmd_config`), `atlas/config.py` (`to_dict`) | `cmd_config` returns `config.to_dict()` without redacting `vision.api_key` or `reasoning.api_key`. |
| **SEC-03** | **Path-Agnostic HTTP Routing on `CommandServer`** | **Low** | `atlas/assistant/controller.py:110-131` | `_Handler` ignores `self.path` and always returns HTTP `200`, making reverse-proxy or strict endpoint filtering harder. |
| **SEC-04** | **Plaintext PII in Debug Bundles, Screenshots & `DEBUG` Logs** | **Medium** | `atlas/diagnostics.py`, `atlas/workflow/loop.py`, `atlas/config.py:274` (`LOG_LEVEL=DEBUG` default) | Screenshots, `record_N.json`, `session/record.json`, and `DEBUG` logs store unencrypted subject profile data on local disk with no automatic purge for `debug/` or `screenshots/`. |
| **SEC-05** | **Global `ESC` Hotkey Contention (`HotkeyManager`)** | **Low** | `atlas/act/hotkeys.py:76` | Registering bare `ESC` (`modifiers=0`) globally can cause programmatic `HumanKeyboard.escape()` calls (used to dismiss dropdowns) to inadvertently pause the agent during interactive runs. |
| **SEC-06** | **Unchecked `Sandbox._blocked_actions` Counter & Lock Gap** | **Low** | `atlas/act/sandbox.py:118, 504` | `detach()` writes `_state = STOPPED` outside `self._lock`; `_blocked_actions` is not incremented when click/keyboard rejections occur, under-reporting blocked-action metrics. |
| **SEC-07** | **Permissive CORS on Bundled Test Web Server** | **Low (Test Only)** | `tests/web_apps/universal_form/server.py` | Sets `Access-Control-Allow-Origin: *` on `127.0.0.1:8765`; strictly intended for local test forms, never production deployment. |
| **SEC-08** | **`package_zip.py` Does Not Explicitly Exclude `.env`** | **Medium** | `package_zip.py` (`iter_files`) | Excludes `.venv`, `logs`, `debug`, `reports`, `*.db`, etc., so operators must verify no `.env` with live API keys sits in the root before running `package_zip.py`. |

---

## 2. Recommended Hardening Steps (`PLANNED` — Not Yet Implemented)

1. Add a shared-secret bearer header (`X-Atlas-Token`) and secret masking in `AppConfig.to_dict()` before exposing `main.py serve` on multi-user workstations.
2. Default `LOG_LEVEL=INFO` and `WORKFLOW_LOG_SCREENSHOTS=false` for production operator profiles, and add an optional TTL cleanup routine for `debug/` and `screenshots/`.
3. Change global pause hotkey from bare `ESC` to a chord (e.g., `Ctrl+Shift+P` or `Pause/Break`) so programmatic `Escape` dropdown dismissal cannot collide with pause.
4. Add `.env` and `*.local` to `package_zip.py`'s explicit exclusion list.
5. Keep `VISION_API_KEY` and `REASONING_API_KEY` blank in production MPF environments so screenshots never leave the local machine.

---

## 3. Related Documents

- [Security Architecture & Execution Sandbox](./security-architecture-and-execution-sandbox.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
- [Authentication & Authorization](../05-DATABASE-AND-APIS/authentication-and-authorization.md)
