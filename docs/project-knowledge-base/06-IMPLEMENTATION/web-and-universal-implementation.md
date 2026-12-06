# Web and Universal Attach-First Implementation

**Document Purpose:** Technical reference for ATLAS AI's browser discovery, CDP integration, Playwright DOM form engine (`atlas/web/`, `atlas/target/web.py`), and universal target detection/attachment/learning layer (`atlas/universal/`).  
**Implementation Status:** `VERIFIED`

---

## 1. Browser Discovery & CDP Layer (`atlas/web/`)

1. **`browser_discovery.py` (`BrowserDiscovery`):** Scans running OS processes via `psutil.process_iter(["pid", "name", "exe", "cmdline"])` (injectable for tests), filtering for `chrome`, `msedge`, `brave`, `opera`, `chromium`, `firefox`, `electron` (with/without `.exe`), and parses `--remote-debugging-port` (default `9222`) into `BrowserProcess` objects.
2. **`cdp.py`:** Pure stdlib `urllib.request` client probing `GET http://127.0.0.1:<port>/json/version` (`timeout=1.5 s`). `cdp_available()` returns `True` iff both `"Browser"` and `"webSocketDebuggerUrl"` are present.
3. **`tabs.py` (`discover_tabs`):** Queries `GET http://127.0.0.1:<port>/json/list` across `CDP_PORTS` (`[9222, 9229, 9230]`), filters `entry["type"] == "page"`, correlates each port to `BrowserProcess` PID/name, and returns `BrowserTab` dicts.
4. **`fields.py`:**
   - `build_locator(entry)`: builds deterministic CSS selectors in priority order `id` (`#...`) > `name` > `aria-label` > `placeholder` (+ optional `[type="..."]`).
   - `field_fingerprint_js()`: returns JS producing `{fields, labels (<=20), options (first 5 selects)}` to detect DOM mutations cheaply.
   - `rank_methods_for(element_type)`: returns ordered strategy lists (e.g., `COMBOBOX → ["select_option", "dom", "keyboard", "uia", "vision"]`, `TEXTBOX → ["dom", "uia", "keyboard", "vision", "ocr"]`).

---

## 2. Playwright Web Target & DOM Form Engine (`atlas/target/web.py`, `atlas/web/form_engine.py`)

### `WebTarget` & `DomControlEngine` (`atlas/target/web.py`)
- **Dual Attach Paths:**
  - `attach_existing(endpoint_url, url)`: calls `chromium.connect_over_cdp(endpoint_url)`, searches open contexts/pages for a matching tab, and raises `ExistingTabNotFound` instead of spawning new tabs or closing the user's browser on teardown.
  - `attach(url, browser, headless)`: launches a new Playwright browser (`1280×900` viewport), waits for `"load"` (`30 s`) and `"networkidle"` (`15 s`).
- **Vision-First + DOM Sync:** `observe()` captures `page.screenshot()`, runs `SceneAnalyzer.analyze()`, runs `_INSPECT_JS` to index live DOM controls, and maps scene elements to CSS selectors (`_sync_scene_to_dom`). `read_field_value(field_id)` reads authoritative DOM values (`checked`/`unchecked` for booleans).

### `WebFormEngine` (`atlas/web/form_engine.py`)
- **`discover()`:** Runs `_DISCOVER_JS` (capped at `_MAX_FIELDS = 120`), computes `fingerprint()`, and locates submit button via `_find_submit_selector()` (`button[type="submit"]`, `input[type="submit"]`, or button matching `/^(submit|save|create|add record|next|finish)$/i`).
- **`map_record(record)`:** Wraps each `WebFieldDescriptor` into `EditableField` and runs `SemanticMapper.map()`.
- **`fill_record(record)`:** For each mapped field: waits visibility (`SmartWait.visible`), scrolls hidden elements (`scroll_into_view_if_needed`), queries `MethodLearner.preferred()` for fastest learned method, dispatches (`select_option` → `label`/`value`/keyboard; `click` → `check`/`uncheck`; `radio` → value/label match; `upload` → `set_input_files`; `dom` → `locator.fill`), verifies via `_read_value()` + `_value_matches()`, and records per-field `FieldTiming` into `MethodLearner` and `FillResult`.

---

## 3. Universal Target Detection, Classification & Attach-First (`atlas/universal/`)

```mermaid
flowchart LR
    W["Win32 Visible Windows"] --> DET["UniversalTargetDetector<br/>discover() + _dedupe() + _rank()"]
    P["psutil Browser Processes"] --> DET
    T["CDP Tabs (9222/9229/9230)"] --> DET
    DET --> CLS["ApplicationClassifier<br/>TargetEnvironment + Capabilities"]
    CLS --> AFM["AttachFirstManager.plan()<br/>Cases A-H"]
    RP["RestartPolicy<br/>(AUTO_LAUNCH_TARGET=false)"] --> AFM
    AFM -->|Case A/B/G| EX["ATTACH_EXISTING"]
    AFM -->|Case E| BU["BROWSER_UIA"]
    AFM -->|Case F + permit_launch| LA["LAUNCH (opt-in only)"]
    AFM -->|Case F + denied| WT["WAIT / AttachFirstError"]
```

- **Weighted Scoring (`detector.py`):** Exact title (`+35`), active foreground (`+30`), URL domain (`+20`), app name (`+20`), expected form (`+15`), field labels (`+15`), browser compat (`+10`), UIA controls (`+10`), DOM fields (`+10`), recent interaction (`+5`); penalties: hidden (`-50`), minimized (`-40`), unrelated (`-100`). Candidates with `score <= 0` are rejected.
- **`RestartPolicy` (`restart_policy.py`):** `permit_launch()` returns `True` **only** when `target_missing=True`, `auto_launch_target=True`, `mode != NEVER`, and (for `ON_CRASH_ONLY`) `crash_detected=True`. Never relaunches on `_NON_CRASH_REASONS` (`cdp_unavailable`, `tab_not_found`, `focus_lost`, `timeout`, etc.).
- **`MethodLearner` (`learning.py`):** In-memory per-`(application, field)` method tracker (`history` capped at 50). `best_method()` requires `attempts >= 2` and `success_rate >= 0.6`, breaking ties by lowest `avg_ms` then highest `attempts`.
- **`SmartWait` (`smart_wait.py`):** Exponential backoff polling `(0.05, 0.1, 0.2, 0.4, 0.8)` s with predicate factories (`visible`, `enabled`, `value_equals`, `page_url_contains`, `count_at_least`, `value_changed`, and `dom_change` — *note verified broken import defect documented in Known Issues*).
- **`UniversalPerformanceReport` (`performance.py`):** Enforces `ok = (launch_count == 0)` for any `EXISTING*` attach mode and persists to JSON via `.save()` / `.from_file()`.

---

## 4. Related Documents

- [API Overview](../05-DATABASE-AND-APIS/api-overview.md)
- [Known Issues & Technical Debt](../11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md)
- [End-to-End & Simulator Test Cases](../09-TESTING-AND-QUALITY/end-to-end-and-simulator-test-cases.md)
