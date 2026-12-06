# Complete API Reference

**Document Purpose:** Full, source-verified reference for all inbound HTTP endpoints (`CommandServer`), outbound CDP/VLM/LLM REST APIs, test server endpoints, and CLI subcommands.  
**Implementation Status:** `VERIFIED`

---

## 1. Local Controller HTTP API (`atlas/assistant/controller.py`)

**Start Server:** `python main.py serve [--port 19768]`  
**Base URL:** `http://127.0.0.1:19768`  
**Authentication:** None (bound to `127.0.0.1` loopback only).

### 1.1 `GET /*` (Health Check)
- **Source:** `atlas/assistant/controller.py:125-131`
- **Response (`200 OK`):**
```json
{"ok": true, "endpoint": "/command"}
```

### 1.2 `POST /*` (JSON Command Dispatch)
- **Source:** `atlas/assistant/controller.py:42-123`
- **Request Header:** `Content-Type: application/json`
- **Command Key:** `command` (or fallback `action`).
- **Error Response (`200 OK`):** `{"ok": false, "error": "<reason>"}` (for invalid JSON, unknown command, missing parameters, or runtime exceptions).

| Command | Request Payload Example | Validation | Success Response (`200 OK`) | Handler |
| :--- | :--- | :--- | :--- | :--- |
| **`status`** | `{"command": "status"}` | None | `{"ok": true, "command": "status", "attached": bool, "target": dict\|null, "state": str}` | `cmd_status` |
| **`attach`** (desktop) | `{"command": "attach", "title": "MPF"}` | Optional `title` | `{"ok": true, "command": "attach", "target": {...}}` | `cmd_attach` |
| **`attach`** (web) | `{"command": "attach", "mode": "web", "url": "http://localhost:5173", "browser": "chromium", "headless": false}` | `mode`/`target` ∈ `{"web","browser","page"}` | `{"ok": true, "command": "attach", "target": {...}}` | `cmd_attach` |
| **`detach`** | `{"command": "detach"}` | None | `{"ok": true, "command": "detach"}` | `cmd_detach` |
| **`run`** | `{"command": "run", "max_records": 3}` | Must be attached (`int(max_records)`, default `0`) | `{"ok": true, "command": "run", "summary": {...}}` | `cmd_run` |
| **`stop`** | `{"command": "stop"}` | None | `{"ok": true, "command": "stop"}` | `cmd_stop` |
| **`pause`** | `{"command": "pause"}` | None | `{"ok": true, "command": "pause"}` | `cmd_pause` |
| **`resume`** | `{"command": "resume"}` | None | `{"ok": true, "command": "resume"}` | `cmd_resume` |
| **`aliases`** | `{"command": "aliases"}` | None | `{"ok": true, "command": "aliases", "aliases": {"DOB": "Date Of Birth"}}` | `cmd_aliases` |
| **`learn_alias`** | `{"command": "learn_alias", "variant": "Genlder", "canonical": "Gender"}` | Both `variant` & `canonical` required (non-empty) | `{"ok": true, "command": "learn_alias", "variant": "...", "canonical": "..."}` | `cmd_learn_alias` |
| **`config`** | `{"command": "config"}` | None | `{"ok": true, "command": "config", "config": {...}}` | `cmd_config` |
| **`close`** | `{"command": "close"}` | None | `{"ok": true, "command": "close"}` | `cmd_close` |

---

## 2. Outbound Chrome DevTools Protocol (CDP) HTTP Endpoints

- **Source:** `atlas/web/cdp.py`, `atlas/web/tabs.py`
- **Default Ports:** `CDP_PORTS` = `[9222, 9229, 9230]` (`atlas/config.py:312`); timeout `1.5 s`.

| Method & Endpoint | Purpose | Expected Response Fields |
| :--- | :--- | :--- |
| `GET http://127.0.0.1:<port>/json/version` | Confirm browser CDP availability (`cdp_available`) | JSON object with truthy `"Browser"` and `"webSocketDebuggerUrl"` |
| `GET http://127.0.0.1:<port>/json/list` | Enumerate open tabs (`discover_tabs`) | JSON array; filtered to `entry["type"] == "page"`, extracting `title`, `url` |

---

## 3. Outbound VLM & LLM REST APIs (Optional)

### 3.1 OpenAI-Compatible Vision (`atlas/vision/providers.py:205`)
- **Endpoint:** `POST {VISION_API_BASE or https://api.openai.com/v1}/chat/completions`
- **Headers:** `Content-Type: application/json`, optional `Authorization: Bearer <VISION_API_KEY>`
- **Body:** `{"model": "<VISION_MODEL or gpt-4o-mini>", "messages": [{"role": "user", "content": [{"type": "text", "text": "<prompt>"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,<b64>"}}]}], "temperature": 0.0, "max_tokens": 4096}`
- **Parsed Output:** `choices[0].message.content` → JSON with `window_title`, `layout_summary`, `sections[]`, `elements[]`, `confidence` (or `lines[]` for `read_text`).

### 3.2 Google Gemini Vision (`atlas/vision/providers.py:303`)
- **Endpoint:** `POST {VISION_API_BASE or https://generativelanguage.googleapis.com}/v1beta/models/{VISION_MODEL or gemini-2.0-flash}:generateContent`
- **Headers:** `Content-Type: application/json`, `x-goog-api-key: <VISION_API_KEY>`
- **Body:** `{"contents": [{"parts": [{"text": "<prompt>"}, {"inline_data": {"mime_type": "image/png", "data": "<b64>"}}]}], "generationConfig": {"temperature": 0.0, "maxOutputTokens": 8192}}`
- **Parsed Output:** Concatenated `candidates[0].content.parts[*].text` → `_safe_json` → `SceneDescription`.

### 3.3 OpenAI-Compatible & Gemini Reasoning LLM (`atlas/reason/provider.py:35-95`)
- **OpenAI Endpoint:** `POST {REASONING_API_BASE or https://api.openai.com/v1}/chat/completions` (`Authorization: Bearer <REASONING_API_KEY>`, `temperature: 0.0`).
- **Gemini Endpoint:** `POST {REASONING_API_BASE or https://generativelanguage.googleapis.com}/v1beta/models/{REASONING_MODEL or gemini-2.0-flash}:generateContent` (`x-goog-api-key: <REASONING_API_KEY>`, `temperature: 0.0`).
- **Expected JSON Response (`LLMAdvisor`):** `{"assessment": str, "next_action": {"type": "click|type|select|scroll|wait|verify|submit|analyze|stop|retry", "field_id": str|null, "value": str|null, "reason": str}, "submit": bool, "confidence": float}`.

---

## 4. Bundled Test Web Server (`tests/web_apps/universal_form/server.py`)

- `GET /` → serves `index.html` (generic HTML form)
- `GET /react_page.html` → serves `react_page.html` (ARIA combobox + dependent selects)
- `POST /submit` (any path) → echoes `{"received": <parsed JSON or raw>}` with `Access-Control-Allow-Origin: *`
- `OPTIONS /*` → `204 No Content`

---

## 5. Primary CLI Subcommand Reference (`main.py`)

| Subcommand | Key Flags | Purpose |
| :--- | :--- | :--- |
| `python main.py run` | `--web \| --title \| --attach`, `--mode auto\|web\|desktop\|click`, `--auto`, `--app-name`, `--url`, `--browser`, `--headless`, `--max-records`, `--overlay`, `--no-overlay`, `--json`, `--out` | Run desktop or web automation loop |
| `python main.py serve` | `--port` (default `19768`) | Start localhost JSON `CommandServer` |
| `python main.py mpf-read` | `--records`, `--title`, `--mode auto\|uia\|ocr`, `--out`, `--json`, `--simulator`, `--sim-render uia_richtext\|visual_ocr_only\|uia_labels` | Read-only Phase 1 left-panel extraction & validation |
| `python main.py diagnose` | `--title` (default `"MPF"`), `--out` (default `"debug/mpf"`) | Capture read-only diagnostic bundle |
| `python main.py doctor` | *(none)* | Verify Python 3.10+, required/optional imports, screen geometry |
| `python main.py version` | *(none)* | Print `ATLAS AI 1.4.0` |

---

## 6. Related Documents

- [API Overview](./api-overview.md)
- [Authentication & Authorization](./authentication-and-authorization.md)
- [Running & Packaging Guide](../10-INSTALLATION-AND-DEPLOYMENT/running-and-packaging-guide.md)
