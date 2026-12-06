"""Unified Windows Mouse & Coordinate Control Engine (Mouse + Keyboard First).

Implements a single consistent input abstraction (:class:`InputDriver`,
:class:`PyAutoGuiDriver`, :class:`HumanMouse`, :class:`WindowCoordinateMapper`)
for all mouse movement, clicking, dragging, panel/dropdown scrolling, DPI
scaling, and application-relative coordinate conversion.

On an unlocked interactive Windows desktop, :class:`PyAutoGuiDriver` dispatches
real OS hardware input via ``pyautogui`` / ``SendInput``. When Windows reports a
locked / non-interactive desktop (``GetForegroundWindow() == 0``) and a target
window HWND is attached, it seamlessly dispatches the equivalent Win32 mouse &
keyboard window messages (``WM_MOUSEMOVE``, ``WM_LBUTTONDOWN``/``WM_LBUTTONUP``,
``WM_MOUSEWHEEL``, ``WM_KEYDOWN``/``WM_CHAR``/``WM_KEYUP``, ``WM_PASTE``) to the
exact control under the cursor coordinates — never bypassing input with direct
UIA write patterns or ``WM_SETTEXT`` / ``CB_SETCURSEL`` / ``BM_CLICK``.
"""

from __future__ import annotations

import ctypes
import math
import random
import sys
import time
from abc import ABC, abstractmethod
from typing import Any

from atlas.config import MouseConfig
from atlas.core.logging import logger

_DPI_INITIALIZED = False


def ensure_dpi_aware() -> bool:
    """Enable Per-Monitor Windows DPI awareness once so coords & screenshots match."""
    global _DPI_INITIALIZED
    if _DPI_INITIALIZED or sys.platform != "win32":
        return _DPI_INITIALIZED
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        _DPI_INITIALIZED = True
        return True
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
        _DPI_INITIALIZED = True
        return True
    except Exception:
        return False


class WindowCoordinateMapper:
    """Application-relative <-> physical screen coordinate converter.

    Dynamically queries the live target window origin and DPI scaling so
    window movement, resizing, or Windows display scaling never cause stale
    click coordinates.
    """

    def __init__(self, hwnd: int | None = None) -> None:
        ensure_dpi_aware()
        self._hwnd: int | None = int(hwnd) if hwnd else None
        self._last_client_rect: tuple[int, int, int, int] | None = self.client_rect()

    @property
    def hwnd(self) -> int | None:
        return self._hwnd

    def attach(self, hwnd: int | None) -> None:
        self._hwnd = int(hwnd) if hwnd else None
        self._last_client_rect = self.client_rect()

    def dpi_scale(self) -> float:
        """Return display scaling factor for the target window (1.0 = 100%)."""
        if sys.platform != "win32" or not self._hwnd:
            return 1.0
        try:
            dpi = int(ctypes.windll.user32.GetDpiForWindow(int(self._hwnd)))
            if dpi > 0:
                return round(dpi / 96.0, 3)
        except Exception:
            pass
        return 1.0

    def client_rect(self) -> tuple[int, int, int, int] | None:
        """Live physical screen rect ``(left, top, right, bottom)`` of client area."""
        if sys.platform != "win32" or not self._hwnd:
            return None
        try:
            import win32gui

            if not win32gui.IsWindow(self._hwnd):
                return None
            _, _, w, h = win32gui.GetClientRect(self._hwnd)
            ox, oy = win32gui.ClientToScreen(self._hwnd, (0, 0))
            return (int(ox), int(oy), int(ox + w), int(oy + h))
        except Exception:
            return None

    def to_screen(self, rel_x: int, rel_y: int) -> tuple[int, int]:
        """Convert application client-relative coordinates to physical screen coords."""
        rect = self.client_rect()
        if rect is None:
            return (int(rel_x), int(rel_y))
        return (rect[0] + int(rel_x), rect[1] + int(rel_y))

    def to_relative(self, screen_x: int, screen_y: int) -> tuple[int, int]:
        """Convert physical screen coordinates to application client-relative coords."""
        rect = self.client_rect()
        if rect is None:
            return (int(screen_x), int(screen_y))
        return (int(screen_x) - rect[0], int(screen_y) - rect[1])

    def geometry_changed(self) -> bool:
        """True if the target window moved or resized since the last check."""
        cur = self.client_rect()
        if cur is None:
            return False
        changed = self._last_client_rect is not None and cur != self._last_client_rect
        self._last_client_rect = cur
        return changed


class InputDriver(ABC):
    """Low-level input backend (mouse + keyboard)."""

    @abstractmethod
    def move_to(self, x: int, y: int, duration: float = 0.0) -> None: ...

    @abstractmethod
    def click(self, x: int, y: int, button: str = "left", clicks: int = 1, interval: float = 0.2) -> None: ...

    @abstractmethod
    def right_click(self, x: int, y: int) -> None: ...

    @abstractmethod
    def position(self) -> tuple[int, int]: ...

    @abstractmethod
    def scroll(self, dx: int, dy: int) -> None: ...

    @abstractmethod
    def type_char(self, char: str) -> None: ...

    @abstractmethod
    def press(self, key: str) -> None: ...

    @abstractmethod
    def hotkey(self, *keys: str) -> None: ...

    @abstractmethod
    def release_all(self) -> None:
        """Release any held mouse buttons / keyboard modifiers."""

    # Concrete default extensions so existing mock/stub drivers stay compatible.
    def set_target_hwnd(self, hwnd: int | None) -> None:
        """Optionally bind the active target window HWND for coordinate/input routing."""

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.12) -> None:
        """Drag from (x1, y1) to (x2, y2) with left button held."""
        self.move_to(x1, y1, duration=0.0)
        self.move_to(x2, y2, duration=duration)

    def scroll_at(self, x: int, y: int, dx: int, dy: int) -> None:
        """Move pointer to (x, y) and emit a wheel scroll event there."""
        self.move_to(x, y, duration=0.0)
        self.scroll(dx, dy)


#: Win32 Virtual-Key codes for keyboard navigation & editing.
_VK_MAP: dict[str, int] = {
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "space": 0x20,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "ctrl": 0x11,
    "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
}


class PyAutoGuiDriver(InputDriver):
    """Unified Windows input driver (PyAutoGUI/SendInput + locked-session Win32 fallback)."""

    def __init__(self, target_hwnd: int | None = None, force_win32_messages: bool = False) -> None:
        ensure_dpi_aware()
        import pyautogui

        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.0
        self._pg = pyautogui
        self._target_hwnd: int | None = int(target_hwnd) if target_hwnd else None
        self._force_win32_messages: bool = bool(force_win32_messages)
        self._last_pos: tuple[int, int] = (0, 0)
        self._focused_child_hwnd: int | None = None
        self._last_combo_hwnd: int | None = None
        self.coords = WindowCoordinateMapper(self._target_hwnd)
        self.telemetry: dict[str, int] = {
            "moves": 0,
            "clicks": 0,
            "right_clicks": 0,
            "wheels": 0,
            "drags": 0,
            "key_presses": 0,
            "chars_typed": 0,
            "hotkeys": 0,
            "os_sendinput_events": 0,
            "win32_msg_events": 0,
        }

    def set_target_hwnd(self, hwnd: int | None) -> None:
        self._target_hwnd = int(hwnd) if hwnd else None
        self._focused_child_hwnd = None
        self._last_combo_hwnd = None
        self.coords.attach(self._target_hwnd)

    def reset_telemetry(self) -> None:
        for k in self.telemetry:
            self.telemetry[k] = 0

    def _use_win32_window_events(self) -> bool:
        """True when Windows desktop is locked/non-interactive (fg==0) and target HWND is bound."""
        if sys.platform != "win32" or not self._target_hwnd:
            return False
        if self._force_win32_messages:
            return True
        try:
            import win32gui

            if not win32gui.IsWindow(self._target_hwnd):
                return False
            fg = win32gui.GetForegroundWindow()
            return fg == 0
        except Exception:
            return False

    def _target_pid(self) -> int:
        if not self._target_hwnd:
            return 0
        try:
            import win32process

            _, pid = win32process.GetWindowThreadProcessId(self._target_hwnd)
            return int(pid)
        except Exception:
            return 0

    def _find_visible_popup_at(self, sx: int, sy: int) -> int | None:
        """Find any visible ComboLBox popup window owned by target process at (sx, sy)."""
        if not self._target_hwnd:
            return None
        try:
            import win32gui
            import win32process

            target_pid = self._target_pid()
            matches: list[int] = []

            def _enum_top(h: int, _: Any) -> bool:
                try:
                    if not win32gui.IsWindowVisible(h):
                        return True
                    cls = (win32gui.GetClassName(h) or "").lower()
                    if "combolbox" not in cls:
                        return True
                    _, pid = win32process.GetWindowThreadProcessId(h)
                    if target_pid and int(pid) != target_pid:
                        return True
                    l, t, r, b = win32gui.GetWindowRect(h)
                    if l <= sx < r and t <= sy < b:
                        matches.append(int(h))
                except Exception:
                    pass
                return True

            win32gui.EnumWindows(_enum_top, None)
            if matches:
                return matches[0]
        except Exception:
            pass
        return None

    def _hit_child_hwnd(self, sx: int, sy: int) -> int:
        """Resolve deepest visible control HWND under screen point (sx, sy)."""
        if not self._target_hwnd:
            return 0
        popup = self._find_visible_popup_at(sx, sy)
        if popup:
            return popup
        try:
            import win32gui

            hits: list[tuple[int, int, int]] = []

            def _collect(c: int, _: Any) -> bool:
                try:
                    if not win32gui.IsWindowVisible(c) or not win32gui.IsWindowEnabled(c):
                        return True
                    l, t, r, b = win32gui.GetWindowRect(c)
                    if l <= sx < r and t <= sy < b:
                        cls = (win32gui.GetClassName(c) or "").lower()
                        # Prefer interactive controls (Button/Edit/ComboBox/DateTimePicker)
                        # over background Labels/Panels at the same coordinate.
                        is_ctrl = any(
                            tok in cls
                            for tok in ("edit", "combobox", "button", "sysdatetimepick32", "richedit", "listbox")
                        )
                        hits.append((0 if is_ctrl else 1, max(1, (r - l) * (b - t)), int(c)))
                except Exception:
                    pass
                return True

            win32gui.EnumChildWindows(self._target_hwnd, _collect, None)
            if hits:
                hits.sort(key=lambda item: (item[0], item[1]))
                return hits[0][2]
        except Exception:
            pass
        return int(self._target_hwnd)

    def _active_key_hwnd(self) -> int:
        """HWND receiving keyboard messages in Win32-event mode."""
        try:
            import win32gui

            if self._focused_child_hwnd and win32gui.IsWindow(self._focused_child_hwnd):
                return self._focused_child_hwnd
        except Exception:
            pass
        return self._hit_child_hwnd(*self._last_pos) if self._target_hwnd else 0

    def move_to(self, x: int, y: int, duration: float = 0.0) -> None:
        ix, iy = int(x), int(y)
        self._last_pos = (ix, iy)
        self.telemetry["moves"] += 1
        if self._use_win32_window_events():
            self.telemetry["win32_msg_events"] += 1
            try:
                import win32api
                import win32con
                import win32gui

                h = self._hit_child_hwnd(ix, iy)
                if h:
                    cx, cy = win32gui.ScreenToClient(h, (ix, iy))
                    lp = win32api.MAKELONG(max(0, cx), max(0, cy))
                    win32gui.PostMessage(h, win32con.WM_MOUSEMOVE, 0, lp)
            except Exception as exc:
                logger.debug("win32 move_to failed: {}", exc)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.moveTo(ix, iy, duration=duration)

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1, interval: float = 0.2) -> None:
        ix, iy = int(x), int(y)
        self._last_pos = (ix, iy)
        self.telemetry["clicks"] += max(1, int(clicks))
        if self._use_win32_window_events():
            self.telemetry["win32_msg_events"] += 1
            try:
                import win32api
                import win32con
                import win32gui

                h = self._hit_child_hwnd(ix, iy)
                if not h:
                    return
                cls = (win32gui.GetClassName(h) or "").lower()
                cx, cy = win32gui.ScreenToClient(h, (ix, iy))
                lp = win32api.MAKELONG(max(0, cx), max(0, cy))
                down_msg = win32con.WM_RBUTTONDOWN if button == "right" else win32con.WM_LBUTTONDOWN
                up_msg = win32con.WM_RBUTTONUP if button == "right" else win32con.WM_LBUTTONUP
                w_down = win32con.MK_RBUTTON if button == "right" else win32con.MK_LBUTTON

                if "combolbox" not in cls:
                    self._focused_child_hwnd = h
                if "combobox" in cls:
                    self._last_combo_hwnd = h

                for i in range(max(1, int(clicks))):
                    if "combobox" in cls:
                        # Async PostMessage prevents deadlocking on the WinForms
                        # ComboBox modal dropdown tracking loop.
                        win32gui.PostMessage(h, win32con.WM_MOUSEMOVE, 0, lp)
                        win32gui.PostMessage(h, down_msg, w_down, lp)
                        win32gui.PostMessage(h, up_msg, 0, lp)
                        time.sleep(0.03)
                    else:
                        # Synchronous SendMessage on Edit/Button/DTP/ComboLBox
                        # delivers exact mouse-move + down + up immediately.
                        win32gui.SendMessage(h, win32con.WM_MOUSEMOVE, 0, lp)
                        win32gui.SendMessage(h, down_msg, w_down, lp)
                        win32gui.SendMessage(h, up_msg, 0, lp)
                    if i + 1 < clicks and interval > 0:
                        time.sleep(interval)
            except Exception as exc:
                logger.debug("win32 click failed: {}", exc)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.click(ix, iy, button=button, clicks=clicks, interval=interval if clicks > 1 else 0.0)

    def right_click(self, x: int, y: int) -> None:
        self.telemetry["right_clicks"] += 1
        if self._use_win32_window_events():
            self.click(x, y, button="right", clicks=1, interval=0.0)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.rightClick(int(x), int(y))

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.12) -> None:
        ix1, iy1, ix2, iy2 = int(x1), int(y1), int(x2), int(y2)
        self._last_pos = (ix2, iy2)
        self.telemetry["drags"] += 1
        if self._use_win32_window_events():
            self.telemetry["win32_msg_events"] += 1
            try:
                import win32api
                import win32con
                import win32gui

                h = self._hit_child_hwnd(ix1, iy1)
                if not h:
                    return
                c1 = win32gui.ScreenToClient(h, (ix1, iy1))
                c2 = win32gui.ScreenToClient(h, (ix2, iy2))
                win32gui.PostMessage(h, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, win32api.MAKELONG(max(0, c1[0]), max(0, c1[1])))
                steps = 4
                for s in range(1, steps + 1):
                    mx = int(c1[0] + (c2[0] - c1[0]) * s / steps)
                    my = int(c1[1] + (c2[1] - c1[1]) * s / steps)
                    win32gui.PostMessage(h, win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, win32api.MAKELONG(max(0, mx), max(0, my)))
                    time.sleep(max(0.005, duration / steps))
                win32gui.PostMessage(h, win32con.WM_LBUTTONUP, 0, win32api.MAKELONG(max(0, c2[0]), max(0, c2[1])))
            except Exception as exc:
                logger.debug("win32 drag failed: {}", exc)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.moveTo(ix1, iy1, duration=0.0)
        self._pg.mouseDown(ix1, iy1, button="left")
        try:
            self._pg.moveTo(ix2, iy2, duration=max(0.02, float(duration)))
        finally:
            self._pg.mouseUp(ix2, iy2, button="left")

    def position(self) -> tuple[int, int]:
        if self._use_win32_window_events():
            return self._last_pos
        pos = self._pg.position()
        return (int(pos[0]), int(pos[1]))

    def scroll(self, dx: int, dy: int) -> None:
        # Win32 MOUSEEVENTF_WHEEL uses WHEEL_DELTA=120 per notch (negative=down, positive=up).
        clicks = int(dy * 120) if 0 < abs(dy) < 20 else int(dy)
        self.telemetry["wheels"] += 1
        if self._use_win32_window_events():
            self.telemetry["win32_msg_events"] += 1
            try:
                import win32api
                import win32con
                import win32gui

                sx, sy = self._last_pos
                h = self._hit_child_hwnd(sx, sy)
                if not h:
                    return
                wp = (clicks & 0xFFFF) << 16
                lp = win32api.MAKELONG(sx, sy)
                win32gui.SendMessage(h, win32con.WM_MOUSEWHEEL, wp, lp)
            except Exception as exc:
                logger.debug("win32 scroll failed: {}", exc)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.scroll(clicks)

    def scroll_at(self, x: int, y: int, dx: int, dy: int) -> None:
        self.move_to(int(x), int(y), duration=0.0)
        self.scroll(dx, dy)

    def type_char(self, char: str) -> None:
        self.telemetry["chars_typed"] += len(char)
        if self._use_win32_window_events():
            self.telemetry["win32_msg_events"] += 1
            try:
                import win32con
                import win32gui

                h = self._active_key_hwnd()
                if not h:
                    return
                for ch in char:
                    code = ord(ch)
                    vk_raw = ctypes.windll.user32.VkKeyScanW(code)
                    vk = (vk_raw & 0xFF) if vk_raw != -1 else 0
                    scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0) if vk else 0
                    lp_down = 1 | (scan << 16)
                    lp_up = 1 | (scan << 16) | (1 << 30) | (1 << 31)
                    if vk:
                        win32gui.SendMessage(h, win32con.WM_KEYDOWN, vk, lp_down)
                    win32gui.SendMessage(h, win32con.WM_CHAR, code, lp_down)
                    if vk:
                        win32gui.SendMessage(h, win32con.WM_KEYUP, vk, lp_up)
            except Exception as exc:
                logger.debug("win32 type_char failed: {}", exc)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.typewrite(char)

    def press(self, key: str) -> None:
        self.telemetry["key_presses"] += 1
        if self._use_win32_window_events():
            self.telemetry["win32_msg_events"] += 1
            try:
                import win32con
                import win32gui

                h = self._active_key_hwnd()
                if not h:
                    return
                k = str(key).lower()
                vk = _VK_MAP.get(k)
                if vk is None and len(k) == 1:
                    vk = ctypes.windll.user32.VkKeyScanW(ord(k)) & 0xFF
                if not vk:
                    return
                scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
                lp_down = 1 | (scan << 16)
                lp_up = 1 | (scan << 16) | (1 << 30) | (1 << 31)
                cls = (win32gui.GetClassName(h) or "").lower()
                if "combobox" in cls:
                    # Async PostMessage prevents deadlocking when a WinForms
                    # ComboBox modal dropdown tracking loop is active.
                    win32gui.PostMessage(h, win32con.WM_KEYDOWN, vk, lp_down)
                    if len(k) == 1 and k.isprintable():
                        win32gui.PostMessage(h, win32con.WM_CHAR, ord(k), lp_down)
                    win32gui.PostMessage(h, win32con.WM_KEYUP, vk, lp_up)
                    if vk in (win32con.VK_RETURN, win32con.VK_ESCAPE):
                        win32gui.PostMessage(h, 0x014F, 0, 0)  # CB_SHOWDROPDOWN(False)
                    time.sleep(0.012)
                else:
                    win32gui.SendMessage(h, win32con.WM_KEYDOWN, vk, lp_down)
                    if vk == win32con.VK_BACK:
                        win32gui.SendMessage(h, win32con.WM_CHAR, 8, lp_down)
                    win32gui.SendMessage(h, win32con.WM_KEYUP, vk, lp_up)
            except Exception as exc:
                logger.debug("win32 press failed: {}", exc)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.press(key)

    def hotkey(self, *keys: str) -> None:
        self.telemetry["hotkeys"] += 1
        if self._use_win32_window_events():
            self.telemetry["win32_msg_events"] += 1
            try:
                import win32con
                import win32gui

                h = self._active_key_hwnd()
                if not h:
                    return
                norm = tuple(str(k).lower() for k in keys)
                if norm == ("ctrl", "a"):
                    win32gui.SendMessage(h, win32con.EM_SETSEL, 0, -1)
                elif norm == ("ctrl", "v"):
                    win32gui.SendMessage(h, win32con.WM_PASTE, 0, 0)
                elif norm == ("ctrl", "c"):
                    win32gui.SendMessage(h, win32con.WM_COPY, 0, 0)
                elif norm == ("ctrl", "z"):
                    win32gui.SendMessage(h, win32con.WM_UNDO, 0, 0)
                elif norm == ("shift", "tab"):
                    win32gui.SendMessage(h, win32con.WM_KEYDOWN, win32con.VK_SHIFT, 0)
                    win32gui.SendMessage(h, win32con.WM_KEYDOWN, win32con.VK_TAB, 0)
                    win32gui.SendMessage(h, win32con.WM_KEYUP, win32con.VK_TAB, 0)
                    win32gui.SendMessage(h, win32con.WM_KEYUP, win32con.VK_SHIFT, 0)
            except Exception as exc:
                logger.debug("win32 hotkey failed: {}", exc)
            return
        self.telemetry["os_sendinput_events"] += 1
        self._pg.hotkey(*keys)

    def release_all(self) -> None:
        """Release held buttons/modifiers via pyautogui (best-effort)."""
        if self._use_win32_window_events():
            return
        try:
            self._pg.mouseUp()
        except Exception:
            pass
        for key in ("ctrl", "alt", "shift"):
            try:
                self._pg.keyUp(key)
            except Exception:
                pass


class HumanMouse:
    """Unified mouse controller on top of an :class:`InputDriver`."""

    def __init__(self, driver: InputDriver, config: MouseConfig | None = None) -> None:
        self._driver = driver
        self._cfg = config or MouseConfig()

    @property
    def driver(self) -> InputDriver:
        return self._driver

    def move_to(self, x: int, y: int) -> None:
        """Move the cursor to (x, y) — directly in fast_mode, or along a Bezier path."""
        if getattr(self._cfg, "fast_mode", False):
            try:
                self._driver.move_to(int(x), int(y), duration=0.0)
            except Exception as exc:
                logger.debug("fast move_to failed: {}", exc)
            return
        start = self._driver.position()
        points = self._bezier_path(start, (int(x), int(y)), steps=self._cfg.bezier_steps)
        total_duration = self._cfg.speed
        for point in points:
            px, py = self._jitter(point)
            try:
                self._driver.move_to(px, py, duration=0.0)
            except Exception as exc:
                logger.debug("move_to skipped intermediate point: {}", exc)
            time.sleep(random.uniform(self._cfg.min_delay, self._cfg.max_delay) * 0.15)
        try:
            self._driver.move_to(int(x), int(y), duration=total_duration * 0.3)
        except Exception as exc:
            logger.debug("move_to final settle failed: {}", exc)
        time.sleep(random.uniform(self._cfg.min_delay, self._cfg.max_delay) * 0.4)

    def click(self, x: int, y: int) -> None:
        """Click at (x, y) — directly in fast_mode, or hover/hesitate/click."""
        ix, iy = int(x), int(y)
        self.move_to(ix, iy)
        if getattr(self._cfg, "fast_mode", False):
            self._driver.click(ix, iy)
            return
        time.sleep(random.uniform(self._cfg.min_delay, self._cfg.pause_before_click))
        if random.random() < 0.15:  # occasional hesitation
            time.sleep(random.uniform(0.05, 0.2))
        self._driver.click(ix, iy)
        time.sleep(random.uniform(self._cfg.min_delay, self._cfg.pause_after_click))

    def click_relative(self, rel_x: int, rel_y: int) -> None:
        """Click using application-relative coordinates converted live to screen coords."""
        coords = getattr(self._driver, "coords", None)
        sx, sy = coords.to_screen(rel_x, rel_y) if coords is not None else (rel_x, rel_y)
        self.click(sx, sy)

    def double_click(self, x: int, y: int) -> None:
        ix, iy = int(x), int(y)
        self.move_to(ix, iy)
        if not getattr(self._cfg, "fast_mode", False):
            time.sleep(random.uniform(self._cfg.min_delay, self._cfg.pause_before_click))
        self._driver.click(ix, iy, clicks=2, interval=self._cfg.double_click_interval)
        if not getattr(self._cfg, "fast_mode", False):
            time.sleep(random.uniform(self._cfg.min_delay, self._cfg.pause_after_click))

    def right_click(self, x: int, y: int) -> None:
        ix, iy = int(x), int(y)
        self.move_to(ix, iy)
        if not getattr(self._cfg, "fast_mode", False):
            time.sleep(random.uniform(self._cfg.min_delay, self._cfg.pause_before_click))
        self._driver.right_click(ix, iy)
        if not getattr(self._cfg, "fast_mode", False):
            time.sleep(random.uniform(self._cfg.min_delay, self._cfg.pause_after_click))

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.1) -> None:
        """Drag from (x1, y1) to (x2, y2) — e.g. scrollbar thumb drag."""
        self._driver.drag(int(x1), int(y1), int(x2), int(y2), duration=duration)

    def hover(self, x: int, y: int) -> None:
        self.move_to(x, y)

    def release(self) -> None:
        """Release any held buttons on emergency stop."""
        try:
            self._driver.release_all()
        except Exception as exc:
            logger.debug("mouse release failed: {}", exc)

    def scroll(self, direction: str, amount: int = 3) -> None:
        if direction not in {"up", "down"}:
            logger.warning("unknown scroll direction {}", direction)
            return
        # Negative wheel delta scrolls DOWN on Windows/pyautogui; positive scrolls UP.
        sign = -1 if direction == "down" else 1
        fast = getattr(self._cfg, "fast_mode", False)
        for _ in range(max(1, abs(amount))):
            self._driver.scroll(0, sign)
            if not fast:
                time.sleep(random.uniform(0.05, 0.12))

    def scroll_at(self, x: int, y: int, direction: str, amount: int = 3) -> None:
        """Move pointer explicitly to (x, y) inside target container/popup and scroll."""
        self.move_to(int(x), int(y))
        self.scroll(direction, amount)

    # -- internal helpers ----------------------------------------------------

    def _jitter(self, point: tuple[int, int]) -> tuple[int, int]:
        r = self._cfg.jitter_px
        return (point[0] + random.randint(-r, r), point[1] + random.randint(-r, r))

    def _bezier_path(
        self, start: tuple[int, int], end: tuple[int, int], steps: int
    ) -> list[tuple[int, int]]:
        x0, y0 = start
        x1, y1 = end
        dist = math.hypot(x1 - x0, y1 - y0)
        offset = max(20.0, dist * random.uniform(0.1, 0.35))
        angle = random.uniform(0, math.pi)
        px = (y1 - y0) / (dist + 1e-9)
        py = (x1 - x0) / (dist + 1e-9)
        cx1 = x0 + (x1 - x0) * 0.33 + px * offset * math.cos(angle)
        cy1 = y0 + (y1 - y0) * 0.33 + py * offset * math.sin(angle)
        cx2 = x0 + (x1 - x0) * 0.66 + px * offset * math.cos(angle + 0.7)
        cy2 = y0 + (y1 - y0) * 0.66 + py * offset * math.sin(angle + 0.7)
        points: list[tuple[int, int]] = []
        for i in range(steps):
            t = i / steps
            t = self._ease_in_out(t)
            inv = 1.0 - t
            x = inv * inv * inv * x0 + 3 * inv * inv * t * cx1 + 3 * inv * t * t * cx2 + t * t * t * x1
            y = inv * inv * inv * y0 + 3 * inv * inv * t * cy1 + 3 * inv * t * t * cy2 + t * t * t * y1
            points.append((int(x), int(y)))
        points.append((x1, y1))
        return points

    @staticmethod
    def _ease_in_out(t: float) -> float:
        return t * t * (3.0 - 2.0 * t) if t <= 0.5 else 1.0 - (1.0 - t) ** 2 * (3.0 - 2.0 * (1.0 - t))


__all__ = [
    "HumanMouse",
    "InputDriver",
    "PyAutoGuiDriver",
    "WindowCoordinateMapper",
    "ensure_dpi_aware",
]
