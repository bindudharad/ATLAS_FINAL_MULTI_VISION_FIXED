# Background Processes, State Machine and Error Flow

**Document Purpose:** Documents every background thread, timer, watchdog, hotkey listener, state-machine transition, and error/recovery escalation path in ATLAS AI.  
**Implementation Status:** `VERIFIED`

---

## 1. Background Threads & Concurrent Loops

| Thread / Worker | Module & Class | Thread Name / Daemon | Loop Interval / Trigger | Responsibilities | Shutdown Mechanism |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Low-Level Mouse Hook** | `atlas/observe/click_hook.py` (`MouseClickListener`) | `atlas-click-hook` (`daemon=True`) | Win32 `GetMessageW` event loop | Captures `WH_MOUSE_LL` left-button down/up `(x, y)` into `queue.Queue`; zero COM calls on hook thread | `stop()` sets `_keep=False`, posts quit, joins `3 s`, unhooks in `finally` |
| **Sandbox Focus Watchdog (Level 1)** | `atlas/act/sandbox.py` (`ExecutionSandbox`) | Unnamed (`daemon=True`) | `0.25 s` (`RUNNING`), `1.0 s` (`PAUSED`), `recovery_interval` (`REATTACHING`) | Verifies target HWND alive; detects focus loss; auto-refocuses after 3 lost ticks (5 s cooldown) or auto-pauses at 10 ticks; auto-resumes when focus returns | `detach()` sets `_stop` event, joins `2 s` |
| **Global Hotkey Listener** | `atlas/act/hotkeys.py` (`HotkeyManager`) | Unnamed (`daemon=True`) | `PeekMessage(..., PM_REMOVE)` every `50 ms` | Listens for Win32 `WM_HOTKEY`: `ESC` (pause), `Ctrl+S` (stop), `Ctrl+Shift+R` (resume), `Ctrl+Shift+Q` (quit) | `stop()` sets `_stop`, joins `1 s`, calls `UnregisterHotKey` for IDs 1–4 |
| **Tkinter Debug Dashboard** | `atlas/dashboard.py` (`Dashboard`) | `atlas-dashboard` (`daemon=True`) | Tkinter `after(150ms)` polling `queue.Queue(maxsize=2000)` | Drains up to 200 `EventBus` events per tick, updates telemetry labels & 40-line rolling log, updates non-overlapping corner placement | `stop()` flags quit, unsubscribes bus, destroys Tk root |
| **Tkinter Floating Overlay** | `atlas/overlay.py` (`Overlay`) | `atlas-overlay` (`daemon=True`) | Tkinter `after(200ms)` | Polls `state_provider()` and renders borderless `ATLAS AI [<state>]` pill excluded from capture | `stop()` closes Tk root |
| **HTTP Command Server** | `atlas/assistant/controller.py` (`CommandServer`) | `atlas-controller` (`daemon=True`) | Blocking `ThreadingHTTPServer.serve_forever()` | Serves `GET`/`POST` JSON commands on `127.0.0.1:19768` | `stop()` calls `server.shutdown()` + `server_close()` |
| **Scene Observer (Optional)** | `atlas/observe/watcher.py` (`Observer`) | `atlas-observer` (`daemon=True`) | `OBSERVE_POLL_INTERVAL` (`0.8 s`) | Polls `WindowSceneSource.observe()` and invokes callback on layout changes | `stop()` sets `_stop`, joins `5 s` |
| **State-Budget Watchdog (Level 2)** | `atlas/workflow/loop.py` (`_check_state_budget`) | Synchronous (Main loop thread) | Checked on loop ticks | Checks elapsed time in current `AgentState` against budgets (`10 s` default, `WATCHING/WAITING=60 s`, `OBSERVING=45 s`, `THINKING=30 s`, `WAITING_FOR_START_FIELD=0 s`); publishes `EventType.RECOVERY` every `30 s` while stuck | Ends when `AgentLoop.run()` exits |

*(Note: No external message broker, Celery worker, cron scheduler, or webhook consumer exists in the codebase.)*

---

## 2. Agent State Machine (`atlas/core/states.py`)

`StateMachine` defines **39 states** (`AgentState`), normalizing 4 legacy aliases (`BUILDING_TREE → BUILD_UI_TREE`, `READING_RECORD → RECORD_EXTRACTION`, `MAPPING_FIELDS → FIELD_MAPPING`, `WAITING_NEXT_RECORD → WAITING`). Any state may transition directly to interrupt states `{PAUSED, STOPPED}`; `resume()` restores `_resume_state or WATCHING`; `STOPPED` is terminal until `reset()`/`force()`.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> WAITING_ATTACH
    WAITING_ATTACH --> ATTACHING
    ATTACHING --> WAITING_FOR_START_FIELD : Anchored Desktop
    ATTACHING --> BUILD_UI_TREE : Direct Desktop
    ATTACHING --> WATCHING : Web / Direct
    WAITING_FOR_START_FIELD --> FIELD_MAPPING
    BUILD_UI_TREE --> SCREEN_MODEL --> RECORD_EXTRACTION --> FIELD_MAPPING
    FIELD_MAPPING --> WATCHING
    FIELD_MAPPING --> MAPPING_RECOVERY : Coverage < 0.95
    MAPPING_RECOVERY --> FIELD_MAPPING
    WATCHING --> OBSERVING --> UNDERSTANDING --> PLANNING --> THINKING
    THINKING --> TYPING
    THINKING --> CLICKING
    THINKING --> SCROLLING
    THINKING --> UPLOADING
    TYPING --> VERIFYING
    CLICKING --> VERIFYING
    SCROLLING --> VERIFYING
    UPLOADING --> READY_TO_SUBMIT
    VERIFYING --> WATCHING : Next field
    VERIFYING --> READY_TO_SUBMIT : Queue complete
    READY_TO_SUBMIT --> SUBMITTING --> SUBMIT_VERIFICATION --> WAITING_FOR_RESET --> RESET_DETECTED --> REOBSERVE --> NEXT_RECORD --> WATCHING
    VERIFYING --> ERROR : Unrecoverable failure
    ERROR --> RECOVERY
    RECOVERY --> WATCHING
    WATCHING --> PAUSED : ESC / Focus lost
    PAUSED --> WATCHING : Resume
    WATCHING --> STOPPED : Ctrl+S / Complete
    STOPPED --> [*]
```

---

## 3. Error & Exception Escalation Flow

```mermaid
flowchart TD
    ERR["Action Failure or Verification Mismatch"] --> CLS{"Classification"}
    CLS -->|Sandbox Blocked| SBX["Log violation / wait focus resume / abort action"]
    CLS -->|Verification UNKNOWN| RREC["VerificationEngine.verify_with_read_recovery()<br/>1. Optional refocus (TYPE/CLEAR/PASTE only)<br/>2. Sleep 0.15s * level<br/>3. Padded bbox (-8,-4,+16,+8) on last try<br/>NEVER retry write"]
    CLS -->|Action Failed or MISMATCH| ADV{"LLMAdvisor available?"}
    ADV -->|Yes| LLM["LLMAdvisor.consult(context)<br/>Maps click/scroll/wait/analyze/verify"]
    ADV -->|No / None| DET["Deterministic RecoveryPlanner Ladder"]
    DET --> L1["failures <= 3: ActionType.WAIT (retry=True)"]
    L1 -->|Exhausted| L2["refocuses < 2: ActionType.CLICK refocus (retry=True)"]
    L2 -->|Exhausted| L3["analyzes < 2: ActionType.ANALYZE re-observe (retry=True)"]
    L3 -->|Exhausted| L4{"skip_after_exhaust?"}
    L4 -->|True| SKIP["ActionType.STOP (skip_field=True) -> Mark FAILED"]
    L4 -->|False| STOP["ActionType.STOP (stop_record=True)"]
    LLM --> APPLY["_apply_correction() + sleep(retry_delay) -> Retry"]
    L1 --> APPLY
    L2 --> APPLY
    L3 --> APPLY
```

### Key Exception Classes Verified in Source
- `ConfigError` (`atlas/config.py:22`) — invalid env var format or out-of-bounds value.
- `InvalidTransitionError` (`atlas/core/states.py:100`) — illegal FSM state transition.
- `AttachError` (`atlas/observe/window.py`) — desktop window attach or focus verification failure.
- `AttachFirstError` (`atlas/universal/attach.py`) — no attachable candidate and launch forbidden by `RestartPolicy`.
- `ExistingTabNotFound` (`atlas/target/web.py`) — CDP browser reached but no matching tab open.
- `WaitTimeout` (`atlas/universal/smart_wait.py`) — `SmartWait.wait_or_raise()` deadline exceeded.

---

## 4. Related Documents

- [Core Infrastructure Implementation](../06-IMPLEMENTATION/core-infrastructure-implementation.md)
- [Security Architecture & Execution Sandbox](../08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md)
- [Troubleshooting](../11-MAINTENANCE-AND-OPERATIONS/troubleshooting.md)
