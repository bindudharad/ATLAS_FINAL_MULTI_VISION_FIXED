"""Floating status overlay (optional).

A tiny always-on-top tkinter window that mirrors the agent's current state so
the operator can see progress without watching logs. Purely cosmetic: the agent
runs identically with or without it. Disabled by default for automation work
that must not cover the target window (see ``OverlayConfig.enabled`` in
``atlas/config.py``).

Reliability note: a real run showed this overlay parked directly on top of
the MPF source panel for an entire session, which silently starved any
field whose source value needed an OCR read (rather than a pure UIA-tree
read) in that region - those fields came back NO_SOURCE even though the
value was plainly visible underneath the overlay. Two independent
safeguards now exist on top of defaulting to disabled: (1) the window is
positioned in a screen corner chosen to avoid the attached target's client
rect when one is available, and (2) on Windows it is marked excluded from
screen capture (``SetWindowDisplayAffinity``/``WDA_EXCLUDEFROMCAPTURE``) on
a best-effort basis, so even a stale position can never corrupt an
OCR/vision read of the target window.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from atlas.config import OverlayConfig
from atlas.core.logging import logger

StateProvider = Callable[[], str]

# WDA_EXCLUDEFROMCAPTURE - excludes a window from any screen capture (screen
# recording, PrintWindow, BitBlt-based grabbers) while it remains visible to
# the user. Available on Windows 10 version 2004+ (build 19041+); a no-op on
# older Windows and simply unavailable elsewhere.
_WDA_EXCLUDEFROMCAPTURE = 0x11


def _exclude_from_capture(hwnd: int) -> None:
    """Best-effort: hide this window from screen-capture-based OCR/vision.

    Silently does nothing on non-Windows platforms or older Windows builds -
    the position-based avoidance in ``_place`` is the primary safeguard;
    this is defense in depth so an overlay can never corrupt a field read
    even if it ends up over the target window for any reason.
    """
    try:
        import ctypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), _WDA_EXCLUDEFROMCAPTURE)
    except Exception as exc:
        logger.debug("overlay capture-exclusion unavailable: {}", exc)


class Overlay:
    """Always-on-top status label driven by a state provider."""

    def __init__(self, config: OverlayConfig | None = None) -> None:
        self._config = config or OverlayConfig()
        self._provider: StateProvider = lambda: "idle"
        self._target_rect_provider: Callable[[], tuple[int, int, int, int] | None] | None = None
        self._root: Any = None
        self._label: Any = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    @property
    def enabled(self) -> bool:
        return self._config.enabled

    def start(
        self,
        provider: StateProvider,
        target_rect_provider: Callable[[], tuple[int, int, int, int] | None] | None = None,
    ) -> None:
        """Start the overlay.

        ``target_rect_provider``, if given, returns the attached target
        window's (left, top, right, bottom) client rect so the overlay can
        be positioned clear of it - this is what keeps the HUD from ever
        sitting on top of the source panel it must not obscure.
        """
        if not self._config.enabled:
            return
        try:
            import tkinter as tk
        except ImportError:
            logger.warning("tkinter unavailable - overlay disabled")
            return
        self._provider = provider
        self._target_rect_provider = target_rect_provider
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            args=(tk,),
            name="atlas-overlay",
            daemon=True,
        )
        self._thread.start()

    def _place(self, tk: Any) -> None:
        """Position the overlay in a screen corner clear of the target window."""
        try:
            self._root.update_idletasks()
            width = max(self._root.winfo_reqwidth(), 220)
            height = max(self._root.winfo_reqheight(), 40)
            screen_w = self._root.winfo_screenwidth()
            screen_h = self._root.winfo_screenheight()
            margin = 12
            candidates = [
                (screen_w - width - margin, margin),  # top-right
                (margin, margin),  # top-left
                (screen_w - width - margin, screen_h - height - margin),  # bottom-right
                (margin, screen_h - height - margin),  # bottom-left
            ]
            rect = self._target_rect_provider() if self._target_rect_provider else None
            x, y = candidates[0]
            if rect is not None:
                left, top, right, bottom = rect
                for cand_x, cand_y in candidates:
                    overlaps = (
                        cand_x < right and cand_x + width > left
                        and cand_y < bottom and cand_y + height > top
                    )
                    if not overlaps:
                        x, y = cand_x, cand_y
                        break
                else:
                    # Every corner overlaps (target fills the screen) - pin to
                    # a thin strip along the very top edge, above row 0, which
                    # is the least likely to be treated as part of any panel.
                    x, y = margin, 0
            self._root.geometry(f"{width}x{height}+{x}+{y}")
        except Exception as exc:
            logger.debug("overlay placement failed: {}", exc)

    def _run(self, tk: Any) -> None:
        try:
            self._root = tk.Tk()
            self._root.overrideredirect(True)
            self._root.attributes("-topmost", True)
            self._root.configure(bg="#101418")
            self._label = tk.Label(
                self._root,
                text="ATLAS AI",
                fg="#7dd3fc",
                bg="#101418",
                font=("Consolas", 11, "bold"),
                padx=10,
                pady=4,
            )
            self._label.pack()
            self._place(tk)
            try:
                self._root.update_idletasks()
                _exclude_from_capture(self._root.winfo_id())
            except Exception as exc:
                logger.debug("overlay winfo_id/exclude failed: {}", exc)
            self._poll()
            self._root.mainloop()
        except Exception as exc:
            logger.debug("overlay stopped: {}", exc)

    def _poll(self) -> None:
        if self._stop.is_set():
            try:
                self._root.after(50, self._root.destroy)
            except Exception:
                pass
            return
        try:
            self._label.configure(text=f"ATLAS AI  [{self._provider()}]")
        except Exception:
            pass
        try:
            # Re-check placement periodically: the target window can move,
            # resize, or only become attached after the overlay has already
            # started (attach happens interactively, after the overlay is
            # already up).
            self._place(None)
        except Exception:
            pass
        try:
            self._root.after(200, self._poll)
        except Exception:
            pass

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


__all__ = ["Overlay"]
