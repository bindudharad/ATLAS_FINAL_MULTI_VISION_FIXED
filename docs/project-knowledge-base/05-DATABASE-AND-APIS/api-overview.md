# API Overview

**Document Purpose:** Summarizes every inbound and outbound HTTP/JSON API surface, local port, CDP protocol interface, and CLI command interface in ATLAS AI.  
**Implementation Status:** `VERIFIED`

---

## 1. Network & API Surfaces Inventory

| Surface | Direction | Protocol & Address | Purpose | Status | Source Reference |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **Controller Command Server** | **Inbound** | HTTP/1.1 JSON on `127.0.0.1:19768` (`CONTROLLER_COMMAND_PORT`) | Remote local control of `Assistant` (`status`, `attach`, `detach`, `run`, `pause`, `resume`, `stop`, `aliases`, `learn_alias`, `config`, `close`) | `VERIFIED` | `atlas/assistant/controller.py:107-171`, `main.py:187` |
| **Overlay Command Port** | Declared only | `OVERLAY_COMMAND_PORT=19765` | Reserved in `OverlayConfig`, **never bound or opened** in `atlas/overlay.py` | `PARTIALLY VERIFIED` (config only, no listener) | `atlas/config.py:253`, `atlas/overlay.py` |
| **Chrome DevTools Protocol (CDP)** | **Outbound** | HTTP GET `http://127.0.0.1:{9222,9229,9230}/json/version` & `/json/list` + Playwright WebSocket `connect_over_cdp` | Discover & attach to running Chromium/Edge/Electron tabs without launching new browsers | `VERIFIED` | `atlas/web/cdp.py`, `atlas/web/tabs.py`, `atlas/target/web.py` |
| **OpenAI-Compatible Vision / LLM API** | **Outbound (Optional)** | HTTPS `POST {api_base}/chat/completions` (`Bearer` token) | Optional VLM scene analysis (`OpenAIVisionProvider`) and LLM recovery advisor (`OpenAILLMProvider`) | `VERIFIED` | `atlas/vision/providers.py:205`, `atlas/reason/provider.py:35` |
| **Google Gemini Vision / LLM API** | **Outbound (Optional)** | HTTPS `POST {api_base}/v1beta/models/{model}:generateContent` (`x-goog-api-key`) | Optional Gemini VLM (`GeminiVisionProvider`) and LLM advisor (`GeminiLLMProvider`) | `VERIFIED` | `atlas/vision/providers.py:303`, `atlas/reason/provider.py:66` |
| **Bundled Universal Form Test Server** | **Local Test Only** | HTTP `127.0.0.1:8765` (or ephemeral port in `run_universal_web.py`) | Serves `index.html`, `react_page.html`, and `POST /submit` echo for web automation tests | `VERIFIED` | `tests/web_apps/universal_form/server.py` |

---

## 2. Inbound Request Lifecycle (`CommandServer`)

```mermaid
sequenceDiagram
    participant Client as Local Client (curl / script)
    participant Srv as CommandServer (ThreadingHTTPServer 127.0.0.1:19768)
    participant Ctrl as Controller.handle()
    participant Ast as Assistant / MemoryStore

    alt Health / Discovery
        Client->>Srv: GET / (or any path)
        Srv-->>Client: 200 OK {"ok": true, "endpoint": "/command"}
    else Command Dispatch
        Client->>Srv: POST /command {"command": "status"}
        Srv->>Srv: Parse JSON body (invalid JSON -> {"ok": false, "error": ...})
        Srv->>Ctrl: handle(payload) -> dispatch cmd_<name>
        Ctrl->>Ast: Execute Assistant / MemoryStore method
        Ast-->>Ctrl: Result dict
        Ctrl-->>Srv: {"ok": true, "command": "...", ...}
        Srv-->>Client: 200 OK application/json
    end
```

---

## 3. Key Behavioural Details (`VERIFIED`)

1. **Path-Agnostic Routing:** `_Handler.do_GET()` and `_Handler.do_POST()` in `atlas/assistant/controller.py:110-131` do not inspect `self.path` — any URL path on `127.0.0.1:19768` returns the same health/command handler.
2. **Always HTTP 200:** Both successful and error responses from `POST` return HTTP status `200` with `"ok": true | false` inside the JSON body.
3. **No Outbound Network Calls by Default:** When `VISION_API_KEY` / `VISION_API_BASE` and `REASONING_API_KEY` / `REASONING_API_BASE` are empty (default), ATLAS makes **zero external internet requests**.

---

## 4. Related Documents

- [Complete API Reference](./complete-api-reference.md)
- [Authentication & Authorization](./authentication-and-authorization.md)
- [AI/ML Vision & Reasoning Architecture](../07-ALGORITHMS-AND-AI/ai-ml-vision-and-reasoning-architecture.md)
