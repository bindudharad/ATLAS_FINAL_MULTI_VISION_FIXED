# Authentication and Authorization

**Document Purpose:** Documents how inbound and outbound authentication and authorization operate across ATLAS AI (and explicitly states where no auth mechanism exists).  
**Implementation Status:** `VERIFIED`

---

## 1. Summary Matrix

| Boundary | Authentication Mechanism | Authorization Mechanism | Status | Source Reference |
| :--- | :--- | :--- | :---: | :--- |
| **CLI Execution (`main.py`, `run_mpf_test.py`)** | Local Windows OS user login | Local OS user permissions & Windows UIPI integrity level | `VERIFIED` | `main.py`, `run_mpf_test.py` |
| **Inbound HTTP `CommandServer` (`127.0.0.1:19768`)** | **None** (unauthenticated loopback HTTP) | **None** — any local process can invoke all 11 commands | `VERIFIED` (security limitation) | `atlas/assistant/controller.py:107-171` |
| **Outbound OpenAI / DeepSeek VLM & LLM** | HTTP header `Authorization: Bearer <API_KEY>` (omitted if key empty, e.g., local Ollama/vLLM server) | Governed by external API key scopes | `VERIFIED` | `atlas/vision/providers.py:242`, `atlas/reason/provider.py:49` |
| **Outbound Google Gemini VLM & LLM** | HTTP header `x-goog-api-key: <API_KEY>` (required to instantiate Gemini provider) | Governed by Google AI Studio / GCP key scopes | `VERIFIED` | `atlas/vision/providers.py:326`, `atlas/reason/provider.py:82` |
| **Outbound Local Browser CDP (`127.0.0.1:9222/9229/9230`)** | None (standard localhost Chromium remote debugging protocol) | Local process boundary on loopback | `VERIFIED` | `atlas/web/cdp.py`, `atlas/target/web.py` |
| **User Accounts / Sessions / JWT / OAuth** | `NOT APPLICABLE` | `NOT APPLICABLE` | `NOT APPLICABLE` | No user/auth subsystem exists |

---

## 2. Outbound Credential Loading Flow

```mermaid
flowchart LR
    ENV[".env / OS Environment<br/>VISION_API_KEY, REASONING_API_KEY"] --> CFG["atlas/config.py<br/>load_dotenv() -> load_config()"]
    CFG --> VP["create_vision_provider(config.vision)"]
    CFG --> LP["create_llm_provider(config.reasoning)"]
    VP -->|openai + key| H1["Authorization: Bearer <key>"]
    VP -->|gemini + key| H2["x-goog-api-key: <key>"]
    VP -->|auto + no key| OFF1["RuleVisionProvider (offline)"]
    LP -->|openai/gemini + key| H3["Bearer / x-goog-api-key"]
    LP -->|auto + no key| OFF2["None (deterministic recovery only)"]
```

---

## 3. Windows UIPI (User Interface Privilege Isolation) Requirement

On Windows 10/11, a standard-privilege process cannot send `SendInput` or `WM_*` messages to an elevated ("Run as Administrator") target application. Therefore:
- If the target MPF desktop app runs as a standard user, run ATLAS as a standard user.
- If the target MPF desktop app runs elevated, ATLAS must run with matching elevation to interact via `PyAutoGuiDriver` (`atlas/act/mouse.py`) and `WindowAttacher` (`atlas/observe/window.py`).

---

## 4. Related Documents

- [User Roles & Permissions](../02-REQUIREMENTS-AND-USERS/user-roles-and-permissions.md)
- [Secrets & Environment Security](../08-SECURITY-AND-PRIVACY/secrets-and-environment-security.md)
- [Security Limitations & Hardening](../08-SECURITY-AND-PRIVACY/security-limitations-and-hardening.md)
