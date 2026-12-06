# Application Initialization

**Document Purpose:** Traces the exact startup, configuration loading, dependency wiring, and teardown sequences for every executable entry point in ATLAS AI.  
**Implementation Status:** `VERIFIED` (traced line-by-line in `main.py`, `run_mpf_test.py`, `run_universal_web.py`, `atlas/assistant/assistant.py`, `atlas/config.py`, `atlas/core/logging.py`)

---

## 1. Entry Point 1: `python main.py run` (`main.py:112-184`)

```mermaid
sequenceDiagram
    participant CLI as main.py (cmd_run)
    participant CFG as atlas/config.py
    participant LOG as atlas/core/logging.py
    participant AST as Assistant.__init__
    participant TGT as Target Adapter + Sandbox
    participant HUD as Dashboard (Tkinter)
    participant LOOP as AgentLoop

    CLI->>CFG: load_config() -> AppConfig() (reads .env + os.environ, mkdir screenshots/logs)
    CLI->>LOG: setup_logging(level, config.log.folder) (UTF-8 stdout + 9 rotating log files)
    CLI->>HUD: Dashboard(enabled=args.overlay and not args.no_overlay)
    CLI->>AST: Assistant(config)
    Note over AST: 1. MemoryStore(memory.db)<br/>2. get_event_bus()<br/>3. PluginManager(self)<br/>4. OcrReader -> VisionProvider -> SceneAnalyzer(ttl=2s)<br/>5. SourceReader & SemanticMapper(memory.all_aliases)<br/>6. PyAutoGuiDriver -> HumanMouse & HumanKeyboard<br/>7. ScreenGrabber & ExecutionSandbox<br/>8. HotkeyManager (stop/pause/resume/quit) -> start()<br/>9. LLMProvider -> LLMAdvisor -> RecoveryPlanner -> ActionPlanner<br/>10. PluginManager.load_from("plugins") + subscribe_all
    CLI->>TGT: attach_auto / attach_web / attach_desktop / attach_desktop_by_click
    TGT->>AST: _bind_target_hwnd + _attach_sandbox + _build_executor + WINDOW_ATTACHED
    CLI->>HUD: set_controls(...) & start(target_rect_provider)
    alt WebTarget (auto/web)
        CLI->>LOOP: assistant.run(max_records, out_dir)
    else DesktopTarget
        CLI->>LOOP: assistant.run_anchored(max_records, out_dir)
    end
    CLI->>HUD: dashboard.stop()
    CLI->>AST: close() -> hotkeys.stop, detach, plugins.close, providers.close, grabber.close, memory.close
```

### Mode Resolution Logic (`main.py:133-138`)
```python
mode = args.mode or ("auto" if args.auto else "web" if args.web else "desktop" if args.title else "click")
```
- `auto` → `assistant.attach_auto(title=args.title, url=args.url, app_name=args.app_name)`
- `web` → `assistant.attach_web(url=args.url, browser=args.browser, headless=args.headless)` (fixed `1280×900` viewport)
- `desktop` → `assistant.attach_desktop(title=args.title)`
- `click` → `assistant.attach_desktop_by_click()`

---

## 2. Entry Point 2: `python run_mpf_test.py` (`run_mpf_test.py:86-239`)

1. Registers `SIGINT` and `SIGTERM` signal handlers (`signal_handler` raises `KeyboardInterrupt`).
2. Parses CLI flags (`--title`, `--records`, `--diagnose`, `--out`, `--no-dashboard`, `--json`, `--field-driven`, `--attach`, `--auto`, `--excel`, `--approve-upload`, `--mapping-threshold`, `--log-level`).
3. Calls `setup_logging(args.log_level, Path("logs"))`.
4. Injects CLI overrides into `os.environ` **before** `load_config()`:
   - `--field-driven` → `WORKFLOW_FIELD_DRIVEN=1`
   - `--excel` → `WORKFLOW_EXCEL_PATH=<path>`
   - `--approve-upload` → `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=1`
   - `--mapping-threshold` → `WORKFLOW_MAPPING_COVERAGE_THRESHOLD=<float>`
5. Calls `load_config()`.
6. If `--diagnose`: runs `Diagnostics(config).run(out_dir=args.out, title=args.title)` and exits cleanly.
7. Creates `Dashboard(enabled=not args.no_dashboard)` — **enabled by default** (unlike `main.py run`, where `--overlay` defaults off).
8. Enters `with Assistant(config) as assistant:`:
   - Attaches via `attach_auto` (`--auto`), `attach_desktop` (`--attach`), or `attach_desktop_by_click` (default).
   - Starts `dashboard.start()` (note: without `target_rect_provider`, so it defaults to top-right corner).
   - Calls `assistant.run(...)` if `--auto`, else `assistant.run_anchored(...)`.
9. Stops `Dashboard`, prints structured summary (or JSON via `--json`) and artifact locations.

---

## 3. Entry Point 3: `python main.py serve` (`main.py:187-206`)

1. Calls `_setup(args)` (`load_config()` + `setup_logging()`).
2. Instantiates `Assistant(config)` → `Controller(assistant)` → `CommandServer(controller, host="127.0.0.1", port=args.port or config.controller.command_port)`.
3. `server.start()` binds `http.server.ThreadingHTTPServer` on `127.0.0.1:<port>` inside daemon thread `"atlas-controller"`.
4. Sleeps in main thread until `KeyboardInterrupt`; shuts down `server.stop()` and `assistant.close()`.

---

## 4. Entry Point 4: `python main.py mpf-read` (`main.py:275-358`)

1. `_setup(args)` loads config and logging (does **not** construct `Assistant`, `HotkeyManager`, `ExecutionSandbox`, or `AgentLoop`).
2. Instantiates `MpfSourceReader()` directly.
3. If `--simulator`: spawns `SourcePanelSimulator(records=generate_phase1_dataset(records, seed=2026), render_mode=args.sim_render)` and loops `sim.load_record(i)` → `reader.read_window(sim.hwnd, mode=args.mode)`.
4. If live desktop: resolves running window HWND via `WindowGeometry.find_window_by_title(args.title)` and reads `--records` times.
5. Writes `record_{i}.json` and `validation_{i}.json` into `--out` (default `debug/mpf_read`), printing summary lines (or full JSON if `--json`).

---

## 5. Entry Point 5: `python run_universal_web.py` (`run_universal_web.py:107-271`)

1. Dynamically loads `tests/web_apps/universal_form/server.py` and starts `ThreadingHTTPServer` on an ephemeral port (`127.0.0.1:<app_port>`).
2. Spawns headless Chromium with `--remote-debugging-port=<cdp_port>` and polls `GET http://127.0.0.1:<cdp_port>/json/list` up to `30 s`.
3. Attaches via `WebTarget.attach_existing(f"http://127.0.0.1:{cdp_port}", url)`.
4. Runs `WebFormEngine.discover()` and `fill_record()` across `--records` (reloading page between records), saves `UniversalPerformanceReport` to `{out}/universal_run.json`, and tears down browser + HTTP server.

---

## 6. Teardown Order (`Assistant.close()`, `atlas/assistant/assistant.py:1235-1268`)

1. `self._hotkeys.stop()` (unregisters Win32 hotkeys and joins thread).
2. `self.detach()` (unbinds HWND, detaches target, publishes `WINDOW_DETACHED`, stops sandbox watchdog).
3. Unsubscribes plugins and calls `self._plugins.close()`.
4. Closes `VisionProvider`, `OcrReader`, `LLMProvider`, `ScreenGrabber`, and `MemoryStore` (committing & closing SQLite).

---

## 7. Related Documents

- [Complete Project Working](./complete-project-working.md)
- [End-to-End Workflow](./end-to-end-workflow.md)
- [Configuration Reference](../12-REFERENCE-AND-APPENDICES/configuration-reference.md)
