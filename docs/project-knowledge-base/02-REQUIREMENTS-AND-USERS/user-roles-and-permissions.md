# User Roles and Permissions

**Document Purpose:** Documents the actual user types supported by ATLAS AI, what each role can do, and the exact permission boundaries implemented in code.  
**Implementation Status:** `VERIFIED` (Note: ATLAS AI is a single-workstation local agent with **no built-in user account system or RBAC middleware**; roles below represent operational personas interacting with the local CLI, HUD, hotkeys, localhost controller, and plugin/code files.)

---

## 1. Access Control Model Overview

| Aspect | Verified Implementation | Source Reference |
| :--- | :--- | :--- |
| **User Accounts / Login / Registration** | `NOT APPLICABLE` — No user table, login endpoint, password hash, or session cookie exists in the repository. | `atlas/memory/store.py` (only `aliases` & `meta` tables), `atlas/assistant/controller.py` |
| **Role-Based Access Control (RBAC)** | `NOT APPLICABLE` — All local process users share identical access to CLI commands, hotkeys, Dashboard buttons, and `127.0.0.1:19768` HTTP endpoints. | `main.py`, `atlas/assistant/controller.py` |
| **Execution Privilege Boundary** | Inherits the Windows user session privilege level (must match or exceed the target desktop application's Windows UIPI integrity level to send `SendInput`/`WM_*` events). | `atlas/act/mouse.py`, `atlas/observe/window.py` |
| **Human Approval Gate** | Optional interactive approval before clicking **Upload Details** (`WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true` / `--approve-upload`). | `atlas/workflow/loop.py` (`_request_upload_approval`), `run_mpf_test.py:71` |

---

## 2. Operational User Roles

1. **Data Entry Operator (Primary End User):** Runs `run_mpf_test.py` or `main.py run` / `main.py mpf-read` on a Windows workstation, anchors the start field by clicking it, monitors the Tkinter `Dashboard`/`Overlay`, approves uploads when `--approve-upload` is enabled, and pauses/stops via global hotkeys (`ESC`, `Ctrl+S`, `Ctrl+Shift+R`, `Ctrl+Shift+Q`).
2. **Local Automation Integrator / Controller Client:** Interacts programmatically with `python main.py serve` over `http://127.0.0.1:19768` using JSON `POST` commands (`status`, `attach`, `detach`, `run`, `stop`, `pause`, `resume`, `aliases`, `learn_alias`, `config`, `close`).
3. **QA / Automation Engineer:** Runs `python main.py doctor`, `python main.py diagnose`, `diagnose_mpf_attach.py`, `scripts/validate_all.ps1`, `tools/mpf_simulator/` benchmarks, and `pytest -p no:asyncio tests/`.
4. **Plugin / Core Developer:** Extends `plugins/mpf/field_mapping.json`, creates new plugins under `plugins/`, tunes `.env` configuration, or implements new `TargetAdapter`/`VisionProvider` subclasses.

---

## 3. Permissions & Capabilities Matrix

| Capability / Action | Data Entry Operator | Local Controller Client (`127.0.0.1:19768`) | QA / Automation Engineer | Plugin / Core Developer | Enforcement Mechanism |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Attach to desktop window / web tab | Yes (CLI / click) | Yes (`POST attach`) | Yes (CLI / simulator) | Yes | Local OS session + `AttachFirstManager` |
| Read-only left-panel extraction (`mpf-read`) | Yes | No *(not exposed on `Controller`)* | Yes | Yes | `main.py` (`cmd_mpf_read`) |
| Start / Pause / Resume / Stop automation | Yes (Dashboard + Hotkeys) | Yes (`run`, `pause`, `resume`, `stop`) | Yes | Yes | `EventBus`, `HotkeyManager`, `Controller` |
| Approve or reject pre-upload submission | Yes (`--approve-upload`) | No *(blocking interactive callback)* | Yes | Yes | `WORKFLOW_REQUIRE_UPLOAD_APPROVAL` |
| View & teach field label aliases (`memory.db`) | Implicit (runtime learning) | Yes (`aliases`, `learn_alias`) | Yes (inspect SQLite) | Yes | `MemoryStore` (`MEMORY_ALIAS_LEARNING`) |
| Inspect live config (`config.to_dict()`) | Via `.env` | Yes (`POST config`) | Yes | Yes | `Controller.cmd_config` *(note: check secret exposure risk in Security docs)* |
| Run read-only diagnostics (`diagnose`, `doctor`) | Yes | No | Yes | Yes | `atlas/diagnostics.py`, `main.py` |
| Modify `plugins/mpf/field_mapping.json` or `.env` | File-system dependent | No | File-system dependent | Yes | Local Windows NTFS permissions |
| Run full WinForms simulator validation suite | Optional | No | Yes (`scripts/validate_all.ps1`) | Yes | Local PowerShell + Python |
| Package release ZIP (`package_zip.py`) | No (not needed) | No | Yes | Yes | Local CLI |

---

## 4. Security Note on Local Controller Permissions

Because `CommandServer` (`atlas/assistant/controller.py:137`) binds to `127.0.0.1:19768` with **no authentication token**, any local process running on the same Windows host can send commands (including `attach`, `run`, `learn_alias`, and `config`) while `main.py serve` is active. See [Security Limitations & Hardening](../08-SECURITY-AND-PRIVACY/security-limitations-and-hardening.md) for documented mitigation recommendations.

---

## 5. Related Documents

- [User Personas](./user-personas.md)
- [User Data & Profiles](./user-data-and-profiles.md)
- [Authentication & Authorization](../05-DATABASE-AND-APIS/authentication-and-authorization.md)
- [Security Architecture & Execution Sandbox](../08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md)
