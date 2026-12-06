"""Live debug dashboard (optional).

A small always-on-top tkinter window that renders the agent's live state while
it operates the MPF form: current agent state, the source record being
processed, the field currently being filled (expected vs observed value and
verification confidence), completed vs missing fields, upload progress and a
log tail.

It consumes the event bus - the agent runs identically without it. Driven by a
thread-safe queue so the tkinter loop never blocks the agent.

Reliability note: a real run's screen recording showed this window parked
directly on top of the MPF source panel for an entire session (the window
only ever set a fixed size, never a position, so the window manager placed
it wherever it defaulted to - which happened to overlap the source panel).
Any field whose source value needed an OCR read in that region came back
empty and was silently skipped as NO_SOURCE, even though the value was
plainly visible in the source panel underneath the dashboard. The window
now (1) defaults to disabled (see main.py's --overlay flag), (2) positions
itself in a screen corner chosen to avoid the attached target's client
rect when a rect provider is supplied, and (3) is marked excluded from
screen capture on Windows on a best-effort basis, so it can never corrupt
an OCR/vision read of the target even if placement ever fails.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from typing import Any

from atlas.core.events import Event, EventType, get_event_bus
from atlas.core.logging import logger
from atlas.hud_placement import compute_overlay_position

# WDA_EXCLUDEFROMCAPTURE - excludes a window from screen capture (screen
# recording, PrintWindow, BitBlt-based grabbers) while it stays visible to
# the user. Windows 10 2004+ only; a harmless no-op everywhere else.
_WDA_EXCLUDEFROMCAPTURE = 0x11


def _exclude_from_capture(hwnd: int) -> None:
    try:
        import ctypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), _WDA_EXCLUDEFROMCAPTURE)
    except Exception as exc:
        logger.debug("dashboard capture-exclusion unavailable: {}", exc)

_STATE_LABELS = {
    "idle": "IDLE",
    "waiting_attach": "WAITING FOR WINDOW",
    "attaching": "ATTACHING",
    "inspecting_ui": "INSPECTING UI",
    "waiting_for_start_field": "CLICK THE FIRST FORM FIELD",
    "build_ui_tree": "BUILDING UI TREE",
    "building_tree": "BUILDING TREE",
    "screen_model": "SCREEN MODEL",
    "record_extraction": "READING",
    "reading_record": "READING",
    "field_mapping": "MAPPING FIELDS",
    "mapping_fields": "MAPPING FIELDS",
    "watching": "WATCHING FOR RECORD",
    "observing": "OBSERVING",
    "observe_viewport": "SCANNING VIEWPORT",
    "understanding": "UNDERSTANDING",
    "analyzing": "ANALYZING SCREEN",
    "planning": "PLANNING",
    "thinking": "THINKING",
    "typing": "WRITING",
    "clicking": "CLICKING",
    "scrolling": "SCROLLING",
    "uploading": "UPLOADING",
    "waiting": "NEXT RECORD",
    "waiting_next_record": "NEXT RECORD",
    "verifying": "VERIFYING",
    "completed": "COMPLETED",
    "paused": "PAUSED",
    "stopped": "STOPPED",
    "error": "ERROR",
    "recovery": "RECOVERING",
}


class Dashboard:
    """Live state window driven by event-bus events with START/PAUSE/RESUME/STOP controls."""

    def __init__(
        self,
        enabled: bool = True,
        title: str = "ATLAS AI - MPF Data Entry",
        on_start: Callable[[], None] | None = None,
        on_pause: Callable[[], None] | None = None,
        on_resume: Callable[[], None] | None = None,
        on_stop: Callable[[], None] | None = None,
        total_records: int = 0,
    ) -> None:
        self._enabled = enabled
        self._title = title
        self._on_start = on_start
        self._on_pause = on_pause
        self._on_resume = on_resume
        self._on_stop = on_stop
        self._total_records = max(0, int(total_records))
        self._queue: queue.Queue[Event] = queue.Queue(maxsize=2000)
        self._root: Any = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._unsub: Any = None
        self._target_rect_provider: Callable[[], tuple[int, int, int, int] | None] | None = None
        # Structured telemetry state (always maintained, even headless for testing)
        self._state_text = "idle"
        self._source_status = "waiting"
        self._mapping_confidence = "-"
        self._text_status = "idle"
        self._dropdown_status = "idle"
        self._scroll_status = "idle"
        self._verified_count = 0
        self._failed_fields_count = 0
        self._completed = 0
        self._failed = 0
        self._error_history: list[str] = []

    def set_controls(
        self,
        *,
        on_start: Callable[[], None] | None = None,
        on_pause: Callable[[], None] | None = None,
        on_resume: Callable[[], None] | None = None,
        on_stop: Callable[[], None] | None = None,
        total_records: int | None = None,
    ) -> None:
        """Bind or update interactive control callbacks after construction."""
        if on_start is not None:
            self._on_start = on_start
        if on_pause is not None:
            self._on_pause = on_pause
        if on_resume is not None:
            self._on_resume = on_resume
        if on_stop is not None:
            self._on_stop = on_stop
        if total_records is not None:
            self._total_records = max(0, int(total_records))

    def snapshot(self) -> dict[str, Any]:
        """Thread-safe telemetry snapshot of the dashboard's current view."""
        remaining = max(0, self._total_records - (self._completed + self._failed)) if self._total_records else None
        return {
            "state": self._state_text,
            "source_status": self._source_status,
            "mapping_confidence": self._mapping_confidence,
            "text_status": self._text_status,
            "dropdown_status": self._dropdown_status,
            "scroll_status": self._scroll_status,
            "verified_fields": self._verified_count,
            "failed_fields": self._failed_fields_count,
            "completed_records": self._completed,
            "failed_records": self._failed,
            "remaining_records": remaining,
            "error_history": list(self._error_history),
        }

    def trigger_start(self) -> None:
        if self._on_start is not None:
            self._on_start()

    def trigger_pause(self) -> None:
        if self._on_pause is not None:
            self._on_pause()

    def trigger_resume(self) -> None:
        if self._on_resume is not None:
            self._on_resume()

    def trigger_stop(self) -> None:
        if self._on_stop is not None:
            self._on_stop()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def start(
        self,
        target_rect_provider: Callable[[], tuple[int, int, int, int] | None] | None = None,
    ) -> None:
        """Start the dashboard.

        ``target_rect_provider``, if given, returns the attached target
        window's (left, top, right, bottom) client rect so the dashboard can
        be placed clear of it - this is what keeps the HUD from ever sitting
        on top of the source/target panel it must not obscure.
        """
        if not self._enabled:
            return
        try:
            import tkinter as tk  # noqa: F401
        except ImportError:
            logger.warning("tkinter unavailable - dashboard disabled")
            return
        self._target_rect_provider = target_rect_provider
        self._stop.clear()
        self._unsub = get_event_bus().subscribe_all(self._enqueue)
        self._thread = threading.Thread(target=self._run, name="atlas-dashboard", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._unsub is not None:
            try:
                self._unsub()
            except Exception:
                pass
            self._unsub = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    # -- event plumbing -------------------------------------------------------

    def _enqueue(self, event: Event) -> None:
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            pass

    # -- tkinter --------------------------------------------------------------

    def _place(self) -> None:
        """Position the dashboard in a screen corner clear of the target."""
        if self._root is None:
            return
        try:
            self._root.update_idletasks()
            width, height = 520, 560
            screen_w = self._root.winfo_screenwidth()
            screen_h = self._root.winfo_screenheight()
            rect = self._target_rect_provider() if self._target_rect_provider else None
            x, y = compute_overlay_position(width, height, screen_w, screen_h, rect)
            self._root.geometry(f"{width}x{height}+{x}+{y}")
        except Exception as exc:
            logger.debug("dashboard placement failed: {}", exc)

    def _run(self) -> None:
        try:
            import tkinter as tk
        except ImportError:
            return
        try:
            root = tk.Tk()
            root.title(self._title)
            root.configure(bg="#0d1117")
            root.attributes("-topmost", True)
            self._root = root
            self._build_ui(tk)
            self._place()
            try:
                root.update_idletasks()
                _exclude_from_capture(root.winfo_id())
            except Exception as exc:
                logger.debug("dashboard winfo_id/exclude failed: {}", exc)
            self._poll()
            root.mainloop()
        except Exception as exc:
            logger.debug("dashboard stopped: {}", exc)
        finally:
            # Release every tkinter object on the thread that created it so the
            # Tcl interpreter is not touched from the main thread at GC/shutdown.
            self._root = None
            for name in list(vars(self)):
                if name.startswith(
                    ("state_var", "record_var", "field_var", "expected_var", "observed_var",
                     "confidence_var", "verify_var", "upload_var", "completed_var", "missing_var",
                     "progress_var", "elapsed_var", "process_var", "controls_var", "mapped_var")
                ) or name == "log":
                    try:
                        setattr(self, name, None)
                    except Exception:
                        pass

    def _build_ui(self, tk: Any) -> None:
        fg, bg, accent = "#c9d1d9", "#0d1117", "#7dd3fc"
        root = self._root

        header = tk.Label(root, text=self._title, fg=accent, bg=bg, font=("Consolas", 13, "bold"), anchor="w")
        header.pack(fill="x", padx=10, pady=(10, 2))

        self.state_var = tk.StringVar(value="idle")
        state = tk.Label(root, textvariable=self.state_var, fg="#e6edf3", bg=bg, font=("Consolas", 11, "bold"), anchor="w")
        state.pack(fill="x", padx=10)

        self.process_var = tk.StringVar(value="process: -")
        tk.Label(root, textvariable=self.process_var, fg=fg, bg=bg, font=("Consolas", 9), anchor="w").pack(fill="x", padx=10)

        self.controls_var = tk.StringVar(value="controls: -")
        tk.Label(root, textvariable=self.controls_var, fg=fg, bg=bg, font=("Consolas", 9), anchor="w").pack(fill="x", padx=10)

        self.mapped_var = tk.StringVar(value="mapped: -")
        tk.Label(root, textvariable=self.mapped_var, fg=fg, bg=bg, font=("Consolas", 9), anchor="w").pack(fill="x", padx=10)

        self.record_var = tk.StringVar(value="record: -")
        tk.Label(root, textvariable=self.record_var, fg=fg, bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.field_var = tk.StringVar(value="field: -")
        tk.Label(root, textvariable=self.field_var, fg=fg, bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.expected_var = tk.StringVar(value="expected: -")
        tk.Label(root, textvariable=self.expected_var, fg="#58a6ff", bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.observed_var = tk.StringVar(value="observed: -")
        tk.Label(root, textvariable=self.observed_var, fg="#3fb950", bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.confidence_var = tk.StringVar(value="confidence: -")
        tk.Label(root, textvariable=self.confidence_var, fg="#d2a8ff", bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.verify_var = tk.StringVar(value="verify: -")
        tk.Label(root, textvariable=self.verify_var, fg=fg, bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.upload_var = tk.StringVar(value="upload: waiting")
        tk.Label(root, textvariable=self.upload_var, fg=fg, bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.progress_var = tk.StringVar(value="progress: 0 records / 0 failed")
        tk.Label(root, textvariable=self.progress_var, fg="#3fb950", bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.elapsed_var = tk.StringVar(value="elapsed: 0.0s")
        tk.Label(root, textvariable=self.elapsed_var, fg="#d2a8ff", bg=bg, font=("Consolas", 10), anchor="w").pack(fill="x", padx=10)

        self.subsystems_var = tk.StringVar(value="source: waiting | text: idle | dropdown: idle | scroll: idle")
        tk.Label(root, textvariable=self.subsystems_var, fg=fg, bg=bg, font=("Consolas", 8), anchor="w").pack(fill="x", padx=10)

        # Interactive START / PAUSE / RESUME / STOP operator bar
        btn_row = tk.Frame(root, bg=bg)
        btn_row.pack(fill="x", padx=10, pady=(4, 2))
        for text, cmd, color in (
            ("START", self.trigger_start, "#238636"),
            ("PAUSE", self.trigger_pause, "#9e6a03"),
            ("RESUME", self.trigger_resume, "#1f6feb"),
            ("STOP", self.trigger_stop, "#da3633"),
        ):
            tk.Button(
                btn_row,
                text=text,
                command=cmd,
                bg=color,
                fg="#ffffff",
                font=("Consolas", 9, "bold"),
                relief="flat",
                padx=8,
                pady=2,
            ).pack(side="left", padx=(0, 6))

        sep = tk.Frame(root, bg="#21262d", height=1)
        sep.pack(fill="x", padx=10, pady=6)

        tk.Label(root, text="completed fields", fg=accent, bg=bg, font=("Consolas", 9, "bold"), anchor="w").pack(fill="x", padx=10)
        self.completed_var = tk.StringVar(value="-")
        tk.Label(root, textvariable=self.completed_var, fg=fg, bg=bg, font=("Consolas", 9), justify="left", anchor="nw").pack(
            fill="x", padx=10
        )

        tk.Label(root, text="missing fields", fg="#f85149", bg=bg, font=("Consolas", 9, "bold"), anchor="w").pack(fill="x", padx=10)
        self.missing_var = tk.StringVar(value="-")
        tk.Label(root, textvariable=self.missing_var, fg=fg, bg=bg, font=("Consolas", 9), justify="left", anchor="nw").pack(
            fill="x", padx=10
        )

        tk.Label(root, text="log", fg=accent, bg=bg, font=("Consolas", 9, "bold"), anchor="w").pack(fill="x", padx=10, pady=(6, 0))
        self.log = tk.Text(root, bg="#161b22", fg="#8b949e", font=("Consolas", 9), height=10, relief="flat", state="disabled")
        self.log.pack(fill="both", expand=True, padx=10, pady=(2, 10))

    # -- update loop ----------------------------------------------------------

    def _poll(self) -> None:
        if self._stop.is_set():
            try:
                self._root.after(50, self._root.destroy)
            except Exception:
                pass
            return
        drained = 0
        while drained < 200:
            try:
                event = self._queue.get_nowait()
            except queue.Empty:
                break
            self._handle(event)
            drained += 1
        self._refresh_elapsed()
        # Re-check placement periodically: attach happens after the
        # dashboard starts, and the target window can move/resize while the
        # agent runs - a one-time placement at startup wouldn't track that.
        self._place()
        try:
            self._root.after(150, self._poll)
        except Exception:
            pass

    def _set_var(self, attr: str, value: str) -> None:
        var = getattr(self, attr, None)
        if var is not None:
            try:
                var.set(value)
            except Exception:
                pass

    def _refresh_subsystems(self) -> None:
        self._set_var(
            "subsystems_var",
            f"source: {self._source_status} | text: {self._text_status} | "
            f"dropdown: {self._dropdown_status} | scroll: {self._scroll_status}",
        )

    def _handle(self, event: Event) -> None:
        if event.type == EventType.AGENT_STARTED:
            self._started = event.data.get("started") or __import__("time").time()
            self._completed = 0
            self._failed = 0
            self._verified_count = 0
            self._failed_fields_count = 0
            self._error_history.clear()
            self._refresh_progress()
        elif event.type == EventType.WINDOW_ATTACHED:
            data = event.data or {}
            title = data.get("title", "?")
            pid = data.get("process_id", "?")
            exe = (data.get("executable") or data.get("exe_path") or "?")
            exe_name = exe.split("\\")[-1] if isinstance(exe, str) else "?"
            self._set_var("process_var", f"process: {exe_name} (pid={pid})  {title}")
        elif event.type == EventType.STATE_CHANGED:
            state = event.data.get("state", "")
            detail = event.data.get("detail")
            label = _STATE_LABELS.get(state, state)
            self._state_text = str(detail or label)
            if state == "scrolling":
                self._scroll_status = str(detail or "scrolling")
                self._refresh_subsystems()
            self._set_var("state_var", f"state: {self._state_text}")
        elif event.type == EventType.SOURCE_READ:
            pairs = (event.data or {}).get("pairs") or {}
            self._source_status = f"{len(pairs)} fields"
            self._refresh_subsystems()
        elif event.type == EventType.FIELD_DISCOVERED:
            count = (event.data or {}).get("count", 0)
            self._set_var("controls_var", f"controls: {count} editable")
        elif event.type == EventType.MAPPING:
            data = event.data or {}
            mappings = data.get("mappings") or []
            blocked = data.get("blocked") or []
            unmapped = data.get("unmapped_source") or []
            score = data.get("score")
            if score is not None:
                self._mapping_confidence = f"{float(score):.0%}"
            low_conf = [m for m in mappings if (m.get("confidence") or 1.0) < 0.85]
            detail = f"mapped: {len(mappings)} fields"
            if score is not None:
                detail += f"  conf: {float(score):.0%}"
            if blocked:
                detail += f"  blocked: {len(blocked)}"
            if unmapped:
                detail += f"  unmapped: {len(unmapped)}"
            if low_conf:
                detail += f"  low-conf: {len(low_conf)}"
            self._set_var("mapped_var", detail)
            if blocked:
                self._log(f"mapping blocked: {blocked}")
        elif event.type == EventType.RECORD_STARTED:
            index = event.data.get("index", "?")
            key = (event.data.get("record") or {}).get("record_key", "")
            self._verified_count = 0
            self._failed_fields_count = 0
            self._set_var("record_var", f"record {index}  key={key or '?'}")
            self._set_var("field_var", "field: -")
            self._set_var("verify_var", "verify: -")
        elif event.type == EventType.ACTION_STARTED:
            a = event.data
            action_type = str(a.get("type", ""))
            reason = a.get("reason", "")
            confidence = a.get("confidence", 1.0)
            if action_type.lower() in {"type", "paste"}:
                self._text_status = str(reason or "typing")
            elif action_type.lower() == "select":
                self._dropdown_status = str(reason or "selecting")
            elif action_type.lower() == "scroll":
                self._scroll_status = str(reason or "scrolling")
            self._refresh_subsystems()
            self._set_var("field_var", f"field: [{action_type}] {reason}")
            self._set_var("confidence_var", f"confidence: {confidence:.0%}")
        elif event.type == EventType.VERIFICATION:
            data = event.data
            ok = data.get("ok")
            status = data.get("status") or ("MATCH" if ok else "MISMATCH")
            if ok:
                self._verified_count += 1
            elif status == "MISMATCH":
                self._failed_fields_count += 1
            expected = data.get("expected") or ""
            observed = data.get("observed") or ""
            attempt = data.get("attempt", 0)
            marker = "OK " if ok else status
            self._set_var("expected_var", f"expected: {expected!r}")
            self._set_var("observed_var", f"observed: {observed!r}")
            self._set_var(
                "verify_var",
                f"verify: {marker}  attempt {attempt} (ok={self._verified_count} err={self._failed_fields_count})",
            )
        elif event.type == EventType.SCREEN_STATE:
            data = event.data
            completed = data.get("completed_fields") or []
            missing = data.get("missing_fields") or []
            self._set_var("completed_var", ", ".join(completed) if completed else "-")
            missing_text = ", ".join(m.get("field", "") for m in missing) if missing else "none"
            self._set_var("missing_var", missing_text)
        elif event.type == EventType.UPLOADING:
            self._set_var("upload_var", "upload: clicking Upload Details ...")
        elif event.type == EventType.UPLOAD_COMPLETED:
            self._set_var("upload_var", "upload: completed")
            self._log("upload completed")
        elif event.type == EventType.NEXT_RECORD_WAITING:
            self._set_var("upload_var", "upload: waiting for next record ...")
        elif event.type == EventType.RECORD_COMPLETED:
            self._completed = getattr(self, "_completed", 0) + 1
            self._refresh_progress()
            data = event.data
            incomplete = data.get("incomplete_fields") or []
            mapping = data.get("mapping") or {}
            blocked = mapping.get("blocked") or []
            detail = f"record finished OK (index {data.get('index', '?')})"
            if incomplete:
                detail += f"  incomplete: {incomplete}"
            if blocked:
                detail += f"  blocked: {len(blocked)}"
            self._log(detail)
        elif event.type == EventType.RECORD_FAILED:
            self._failed = getattr(self, "_failed", 0) + 1
            self._refresh_progress()
            data = event.data
            msg = data.get("message") or "unknown"
            self._error_history = (self._error_history + [f"record {data.get('index', '?')}: {msg}"])[-20:]
            detail = f"record FAILED (index {data.get('index', '?')})  {msg}"
            self._log(detail)
        elif event.type == EventType.NO_RECORD:
            self._log(f"no record detected: {event.data.get('reason', '')}")
        elif event.type == EventType.WORKFLOW_COMPLETE:
            self._log(f"workflow complete: {event.data.get('stopped_reason', '')}")
        elif event.type == EventType.LOG:
            self._log(str(event.data.get("message", "")))
        elif event.type == EventType.ERROR:
            err_msg = str(event.data.get("message", ""))
            self._error_history = (self._error_history + [err_msg])[-20:]
            self._log(f"ERROR: {err_msg}")

    def _refresh_progress(self) -> None:
        done = getattr(self, "_completed", 0)
        failed = getattr(self, "_failed", 0)
        rem = f" / {max(0, self._total_records - done - failed)} remaining" if self._total_records else ""
        self._set_var("progress_var", f"progress: {done} done / {failed} failed{rem}")

    def _refresh_elapsed(self) -> None:
        import time

        started = getattr(self, "_started", None)
        if started is None:
            return
        elapsed = time.time() - started
        self.elapsed_var.set(f"elapsed: {elapsed:.1f}s")

    def _log(self, message: str) -> None:
        try:
            self.log.configure(state="normal")
            self.log.insert("end", message + "\n")
            self.log.see("end")
            lines = int(self.log.index("end-1c").split(".")[0])
            if lines > 40:
                self.log.delete("1.0", f"{lines - 40}.0")
            self.log.configure(state="disabled")
        except Exception:
            pass


__all__ = ["Dashboard"]
