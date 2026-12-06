# Frontend UI, Dashboard, Overlay and Test Web Apps

**Document Purpose:** Documents ATLAS AI's user-facing graphical interfaces — the Tkinter `Dashboard`, the minimal `Overlay`, `hud_placement.py` geometry avoidance, and the bundled HTML/JS test web apps under `tests/web_apps/universal_form/`.  
**Implementation Status:** `VERIFIED` (Note: ATLAS AI has **no SPA/React/Next.js production frontend**; its operator UI consists of native Python Tkinter windows plus CLI output.)

---

## 1. Live Debug Dashboard (`atlas/dashboard.py`)

- **Class:** `Dashboard` (`atlas/dashboard.py:87-580`), running inside daemon thread `"atlas-dashboard"`.
- **Dimensions & Placement:** Fixed `520 × 560 px`, placed dynamically via `compute_overlay_position()` (`atlas/hud_placement.py:13-46`) into the first monitor corner (priority: top-right → top-left → bottom-right → bottom-left) that does not intersect `target_rect_provider()`. Falls back to `(12, 0)` if all 4 corners intersect a maximized window.
- **Screen-Capture Exclusion:** Calls Win32 `user32.SetWindowDisplayAffinity(hwnd, 0x11)` (`_WDA_EXCLUDEFROMCAPTURE = 0x11`) in `_exclude_from_capture()` (`L43-L50`) so `mss`/`PrintWindow` OCR & VLM captures never see the HUD.
- **Event Consumption & State Management:**
  - Subscribes to the singleton `EventBus` (`subscribe_all`), buffering events into a thread-safe `queue.Queue(maxsize=2000)`.
  - Tkinter UI thread polls `_poll()` every `150 ms`, draining up to `200` events per tick, updating state labels (`_STATE_LABELS`, 30 display strings), field telemetry, error history (capped at last `20`), and a `40`-line rolling log widget.
  - Headless-safe `snapshot()` (`L147`) returns current telemetry even when `enabled=False` (used in `tests/test_metrics_logging_dashboard.py`).
- **Interactive Controls:** `START`, `PAUSE`, `RESUME`, and `STOP` buttons wired via `set_controls(on_start, on_pause, on_resume, on_stop)` to `Assistant` (`trigger_start/pause/resume/stop`).
- **Default Activation Difference (`VERIFIED`):**
  - `run_mpf_test.py`: Dashboard is **ON by default** (`--no-dashboard` disables it); starts without `target_rect_provider`.
  - `main.py run`: Dashboard is **OFF by default** (`--overlay` enables it with `target_rect_provider`).

---

## 2. Minimal Floating Overlay (`atlas/overlay.py`)

- **Class:** `Overlay` (`atlas/overlay.py:57-195`), running inside daemon thread `"atlas-overlay"`.
- **UI:** Borderless (`overrideredirect(True)`), always-on-top (`-topmost`), dark pill (`>= 220 × 40 px`) displaying `ATLAS AI  [<state>]`, polled every `200 ms` from a `StateProvider` callable (`() -> str`).
- **Capture Exclusion:** Also invokes `SetWindowDisplayAffinity(hwnd, 0x11)`.
- **Config Caveat (`VERIFIED`):** `OVERLAY_COMMAND_PORT=19765` and `OVERLAY_ANIMATION_FPS=30` exist in `atlas/config.py:252-253`, but `atlas/overlay.py` hardcodes a `200 ms` Tkinter timer and opens **no TCP/HTTP socket**.

---

## 3. Non-Overlapping Corner Placement (`atlas/hud_placement.py`)

```mermaid
flowchart LR
    IN["Inputs: HUD (w,h), Screen (sw,sh), target_rect, margin=12"] --> CHK{"target_rect is None?"}
    CHK -->|Yes| TR["Return Top-Right (sw-w-12, 12)"]
    CHK -->|No| LOOP["Check 4 corners in order:<br/>1. Top-Right  2. Top-Left<br/>3. Bottom-Right  4. Bottom-Left"]
    LOOP -->|First non-intersecting AABB| RET["Return corner (x, y)"]
    LOOP -->|All 4 intersect maximized target| FB["Fallback (12, 0)"]
```

---

## 4. Bundled Web Test Frontend (`tests/web_apps/universal_form/`)

Used exclusively by `run_universal_web.py` and `tests/test_universal_form_engine.py` (served by `server.py` on `127.0.0.1:8765` or ephemeral port):
1. **`index.html` ("Universal Form - Generic"):** Standard HTML5 form `#app-form` testing text/email/tel/number/date inputs (`#f-name` required, `#f-email`, `#f-phone`, `#f-age`, `#f-dob`), `<select>` (`#f-gender`), 3-level cascading selects (`#f-country → #f-state → #f-city`), conditional reveal checkbox (`#f-decl → #extra-row/#f-extra`), radio group (`preferred_contact`), nested `.scrollable` (`max-height: 130px`) textareas (`#f-address`, `#f-notes`), file input (`#f-file`), and `#f-submit` (`"Submit"` → `"Submitted"`).
2. **`react_page.html` ("Universal Form - React Style"):** Exercises custom ARIA combobox (`#f-dept` `role="combobox"` + `#f-dept-list` `role="listbox"` with live filter, `mousedown` selection, `ArrowDown`, and `blur` hide), 3-level cascading selects, conditional textarea reveal, nested scrollable textareas, and `#f-submit` (`"Save Record"` → `"Saved"`).

---

## 5. Related Documents

- [Application Initialization](../04-WORKING-AND-WORKFLOWS/application-initialization.md)
- [Web & Universal Implementation](./web-and-universal-implementation.md)
- [Testing Strategy & Simulators](../09-TESTING-AND-QUALITY/testing-strategy-and-simulators.md)
