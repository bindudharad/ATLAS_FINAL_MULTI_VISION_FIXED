"""Mouse + Keyboard First Architecture Verification Suite.

Validates the core architecture override:
- Unified mouse & keyboard input abstraction (`PyAutoGuiDriver`, `HumanMouse`,
  `HumanKeyboard`, `WindowCoordinateMapper`)
- Zero direct UIA write/select/invoke shortcuts in `mouse_keyboard_first=True`
- Application-relative <-> screen coordinate tracking across window moves
- Fast clipboard paste (`Ctrl+V`) for long text on live WinForms controls
- Pure visual screenshot + PaddleOCR + mouse-wheel dropdown selection WITHOUT
  search and WITHOUT UIA item reading, covering:
  * downward-opening long dropdowns
  * upward-opening long dropdowns (near bottom of screen, like MPF Weight)
  * strict sensitive dropdown safety (missing option -> Escape, never guesses)
"""

from __future__ import annotations

import base64
import subprocess
import time
from typing import Any

import pytest

from atlas.act.controls import ControlEngine, VisualDropdownNavigator
from atlas.act.keyboard import HumanKeyboard
from atlas.act.mouse import HumanMouse, InputDriver, PyAutoGuiDriver, WindowCoordinateMapper
from atlas.config import MouseConfig, TypingConfig
from atlas.vision.capture import ScreenGrabber
from atlas.vision.models import BBox


class _RecordingDriver(InputDriver):
    def __init__(self) -> None:
        self.events: list[tuple[Any, ...]] = []
        self._pos = (0, 0)

    def move_to(self, x: int, y: int, duration: float = 0.0) -> None:
        self._pos = (x, y)
        self.events.append(("move", x, y))

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1, interval: float = 0.2) -> None:
        self._pos = (x, y)
        self.events.append(("click", x, y, button, clicks))

    def right_click(self, x: int, y: int) -> None:
        self.events.append(("rclick", x, y))

    def position(self) -> tuple[int, int]:
        return self._pos

    def scroll(self, dx: int, dy: int) -> None:
        self.events.append(("scroll", dx, dy))

    def type_char(self, char: str) -> None:
        self.events.append(("char", char))

    def press(self, key: str) -> None:
        self.events.append(("press", key))

    def hotkey(self, *keys: str) -> None:
        self.events.append(("hotkey", keys))

    def release_all(self) -> None:
        self.events.append(("release",))


def test_control_engine_mouse_keyboard_first_blocks_direct_uia_mutations() -> None:
    """Even if UIA setters are passed, mouse_keyboard_first=True MUST disable them."""
    drv = _RecordingDriver()
    mouse = HumanMouse(drv, MouseConfig(fast_mode=True))
    kb = HumanKeyboard(drv, TypingConfig(fast_mode=True))

    uia_called: list[str] = []

    def _forbidden_set(*_a: Any, **_k: Any) -> bool:
        uia_called.append("value_setter")
        return True

    def _forbidden_select(*_a: Any, **_k: Any) -> bool:
        uia_called.append("option_setter")
        return True

    def _forbidden_invoke(*_a: Any, **_k: Any) -> bool:
        uia_called.append("button_invoker")
        return True

    engine = ControlEngine(
        mouse=mouse,
        keyboard=kb,
        typing_config=TypingConfig(fast_mode=True),
        value_setter=_forbidden_set,
        option_setter=_forbidden_select,
        button_invoker=_forbidden_invoke,
        mouse_keyboard_first=True,
    )

    box = BBox(100, 100, 200, 26)
    engine.type_value(box, "HELLO")
    engine.clear(box)
    engine.click_field(box)
    engine.choose_date(box, "29 February 1992", date_format="dd MMMM yyyy")

    assert uia_called == [], f"Direct UIA mutation must never run in mouse_keyboard_first mode: {uia_called}"
    assert any(ev[0] == "click" for ev in drv.events)
    assert any(ev[0] == "char" for ev in drv.events)
    assert any(ev == ("hotkey", ("ctrl", "a")) for ev in drv.events)


def test_keyboard_navigation_shortcuts_unit() -> None:
    """Verify full keyboard navigation vocabulary: Tab, Shift+Tab, Home, End, PageUp/Down, Arrows."""
    drv = _RecordingDriver()
    kb = HumanKeyboard(drv, TypingConfig(fast_mode=True))
    kb.tab()
    kb.shift_tab()
    kb.home()
    kb.end()
    kb.page_up()
    kb.page_down(2)
    kb.arrow("down", 2)
    kb.arrow("up")
    kb.arrow("left")
    kb.arrow("right")
    kb.enter()
    kb.escape()

    assert ("press", "tab") in drv.events
    assert ("hotkey", ("shift", "tab")) in drv.events
    assert ("press", "home") in drv.events
    assert ("press", "end") in drv.events
    assert ("press", "pageup") in drv.events
    assert drv.events.count(("press", "pagedown")) == 2
    assert drv.events.count(("press", "down")) == 2
    assert ("press", "up") in drv.events
    assert ("press", "left") in drv.events
    assert ("press", "right") in drv.events
    assert ("press", "enter") in drv.events
    assert ("press", "esc") in drv.events


def _spawn_ps_form(script: str, title_prefix: str, timeout: float = 8.0) -> tuple[subprocess.Popen, int]:
    import win32gui

    enc = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    proc = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-EncodedCommand", enc])
    deadline = time.time() + timeout
    hwnd = 0
    while time.time() < deadline:
        found: list[int] = []
        win32gui.EnumWindows(
            lambda h, acc: acc.append(h)
            if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h).startswith(title_prefix)
            else None,
            found,
        )
        if found:
            hwnd = found[0]
            break
        time.sleep(0.1)
    assert hwnd, f"WinForms test window {title_prefix!r} failed to appear"
    time.sleep(0.25)
    return proc, hwnd


def test_live_clipboard_paste_and_window_move_coordinate_recovery() -> None:
    """Prove live Ctrl+V clipboard paste for long text and dynamic WindowCoordinateMapper
    recalculation after the WinForms window moves on screen."""
    import win32gui

    ps = r"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$f = New-Object System.Windows.Forms.Form
$f.Text = 'MK_CLIP_MOVE|'
$f.Size = New-Object System.Drawing.Size(440, 200)
$f.StartPosition = 'Manual'; $f.Location = New-Object System.Drawing.Point(80, 80)
$tb1 = New-Object System.Windows.Forms.TextBox; $tb1.Location = New-Object System.Drawing.Point(20, 20); $tb1.Size = New-Object System.Drawing.Size(340, 24)
$tb2 = New-Object System.Windows.Forms.TextBox; $tb2.Location = New-Object System.Drawing.Point(20, 70); $tb2.Size = New-Object System.Drawing.Size(340, 24)
$f.Controls.AddRange(@($tb1, $tb2))
$t = New-Object System.Windows.Forms.Timer; $t.Interval = 40
$t.Add_Tick({ $f.Text = "MK_CLIP_MOVE|TB1=$($tb1.Text)|TB2=$($tb2.Text)" })
$t.Start()
[System.Windows.Forms.Application]::Run($f)
"""
    proc, hwnd = _spawn_ps_form(ps, "MK_CLIP_MOVE|")
    try:
        drv = PyAutoGuiDriver(target_hwnd=hwnd)
        mouse = HumanMouse(drv, MouseConfig(fast_mode=True))
        kb = HumanKeyboard(drv, TypingConfig(fast_mode=True))
        engine = ControlEngine(
            mouse=mouse,
            keyboard=kb,
            typing_config=TypingConfig(fast_mode=True),
            clipboard_use_long=True,
            clipboard_min_length=20,
            mouse_keyboard_first=True,
        )
        mapper = WindowCoordinateMapper(hwnd)
        r1 = mapper.client_rect()
        assert r1 is not None

        # Locate TB1 live rect and paste long text (>20 chars) via clipboard Ctrl+V.
        children: list[tuple[int, str, tuple[int, int, int, int]]] = []
        win32gui.EnumChildWindows(
            hwnd,
            lambda c, acc: acc.append((c, win32gui.GetClassName(c), win32gui.GetWindowRect(c))) or True,
            children,
        )
        edits = sorted([r for _, cls, r in children if "EDIT" in cls.upper()], key=lambda r: r[1])
        tb1_rel_x, tb1_rel_y = mapper.to_relative((edits[0][0] + edits[0][2]) // 2, (edits[0][1] + edits[0][3]) // 2)
        tb2_rel_x, tb2_rel_y = mapper.to_relative((edits[1][0] + edits[1][2]) // 2, (edits[1][1] + edits[1][3]) // 2)

        long_val = "VENKATESHWARA SUBRAMANIAN CHANDRASEKARAN"
        b1 = BBox(edits[0][0], edits[0][1], edits[0][2] - edits[0][0], edits[0][3] - edits[0][1])
        outcome = engine.type_value(b1, long_val)
        assert outcome.ok and "pasted" in outcome.evidence
        time.sleep(0.1)
        assert f"TB1={long_val}" in win32gui.GetWindowText(hwnd)

        # Move the window on screen by (+120, +90) px and verify dynamic coordinate recovery!
        wl, wt, wr, wb = win32gui.GetWindowRect(hwnd)
        win32gui.MoveWindow(hwnd, wl + 120, wt + 90, wr - wl, wb - wt, True)
        time.sleep(0.12)
        assert mapper.geometry_changed() is True

        # Convert TB2's app-relative point to NEW live screen coords and click + type.
        sx2, sy2 = mapper.to_screen(tb2_rel_x, tb2_rel_y)
        assert sx2 > edits[1][0] + 80 and sy2 > edits[1][1] + 50
        mouse.click(sx2, sy2)
        kb.type_text("MOVED WINDOW OK")
        time.sleep(0.12)
        assert "TB2=MOVED WINDOW OK" in win32gui.GetWindowText(hwnd)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()


def test_live_pure_visual_ocr_dropdown_downward_upward_and_missing_sensitive() -> None:
    """Prove pure visual screenshot + PaddleOCR + mouse-wheel dropdown selection
    with ZERO UIA item reads on live WinForms ComboBoxes:
    1. Downward-opening long ComboBox scrolled via mouse wheel until exact OCR match -> clicked.
    2. Upward-opening long ComboBox near bottom of screen (like MPF Weight) -> upward popup
       detected visually, scrolled via mouse wheel, exact OCR match -> clicked.
    3. Missing option on sensitive dropdown -> Escape pressed, value remains empty (never guessed).
    """
    import win32gui
    from atlas.config import OcrConfig
    from atlas.vision.ocr import PaddleOcrReader

    ps = r"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$f = New-Object System.Windows.Forms.Form
$f.Text = 'MK_VIS_DD|'
$f.Size = New-Object System.Drawing.Size(480, 960)
$f.StartPosition = 'Manual'; $f.Location = New-Object System.Drawing.Point(80, 40)
$f.BackColor = [System.Drawing.Color]::White

$cbDown = New-Object System.Windows.Forms.ComboBox
$cbDown.Location = New-Object System.Drawing.Point(24, 30)
$cbDown.Size = New-Object System.Drawing.Size(260, 26)
$cbDown.DropDownStyle = 'DropDownList'
$cbDown.MaxDropDownItems = 6
$cbDown.Font = New-Object System.Drawing.Font('Segoe UI', 10)
1..22 | ForEach-Object { [void]$cbDown.Items.Add("Caste Option $_") }

$cbUp = New-Object System.Windows.Forms.ComboBox
$cbUp.Location = New-Object System.Drawing.Point(24, 860)
$cbUp.Size = New-Object System.Drawing.Size(260, 26)
$cbUp.DropDownStyle = 'DropDownList'
$cbUp.MaxDropDownItems = 6
$cbUp.Font = New-Object System.Drawing.Font('Segoe UI', 10)
50..75 | ForEach-Object { [void]$cbUp.Items.Add("$_ Kgs") }

$cbSens = New-Object System.Windows.Forms.ComboBox
$cbSens.Location = New-Object System.Drawing.Point(24, 140)
$cbSens.Size = New-Object System.Drawing.Size(260, 26)
$cbSens.DropDownStyle = 'DropDownList'
$cbSens.MaxDropDownItems = 6
$cbSens.Font = New-Object System.Drawing.Font('Segoe UI', 10)
@('Ezhava','Thiya','Nair','Brahmin') | ForEach-Object { [void]$cbSens.Items.Add($_) }

$f.Controls.AddRange(@($cbDown, $cbUp, $cbSens))
$t = New-Object System.Windows.Forms.Timer; $t.Interval = 40
$t.Add_Tick({ $f.Text = "MK_VIS_DD|DOWN=$($cbDown.SelectedItem)|UP=$($cbUp.SelectedItem)|SENS=$($cbSens.SelectedItem)" })
$t.Start()
[System.Windows.Forms.Application]::Run($f)
"""
    proc, hwnd = _spawn_ps_form(ps, "MK_VIS_DD|")
    grabber = ScreenGrabber()
    try:
        grabber.set_target_hwnd(hwnd)
        drv = PyAutoGuiDriver(target_hwnd=hwnd)
        mouse = HumanMouse(drv, MouseConfig(fast_mode=True))
        kb = HumanKeyboard(drv, TypingConfig(fast_mode=True))
        ocr = PaddleOcrReader(OcrConfig(engine="paddle", lang="en", confidence_threshold=0.35, preprocess=False))

        children: list[tuple[int, str, tuple[int, int, int, int]]] = []
        win32gui.EnumChildWindows(
            hwnd,
            lambda c, acc: acc.append((c, win32gui.GetClassName(c), win32gui.GetWindowRect(c))) or True,
            children,
        )
        combos = sorted([r for _, cls, r in children if "COMBOBOX" in cls.upper()], key=lambda r: r[1])
        assert len(combos) == 3
        b_down = BBox(combos[0][0], combos[0][1], combos[0][2] - combos[0][0], combos[0][3] - combos[0][1])
        b_sens = BBox(combos[1][0], combos[1][1], combos[1][2] - combos[1][0], combos[1][3] - combos[1][1])
        b_up = BBox(combos[2][0], combos[2][1], combos[2][2] - combos[2][0], combos[2][3] - combos[2][1])

        def _grab(region: BBox):
            return grabber.grab_rect(region.left, region.top, region.width, region.height)

        def _ocr_region(region: BBox):
            img = _grab(region)
            return ocr.read_image(img)

        nav = VisualDropdownNavigator(
            ocr_reader=_ocr_region,
            mouse=mouse,
            keyboard=kb,
            popup_height=180,
            max_scrolls=12,
            stall_limit=2,
            scroll_notches=4,
            frame_grabber=_grab,
            popup_rect_provider=None,  # Pure visual diff detection — ZERO UIA!
        )

        # 1) Downward-opening long dropdown requiring mouse-wheel scrolling inside popup
        ok_down = nav.open_and_select(b_down, "Caste Option 12", field_id="Cast")
        time.sleep(0.12)
        assert ok_down is True, f"Failed visual downward selection; title={win32gui.GetWindowText(hwnd)}"
        assert nav.last_popup_direction == "downward"
        assert nav.last_scroll_steps >= 1
        assert "DOWN=Caste Option 12|" in win32gui.GetWindowText(hwnd)

        # 2) Upward-opening long dropdown near bottom of screen (Weight)
        ok_up = nav.open_and_select(b_up, "62 Kgs", field_id="Weight")
        time.sleep(0.12)
        assert ok_up is True, f"Failed visual upward selection; title={win32gui.GetWindowText(hwnd)}"
        assert nav.last_popup_direction == "upward"
        assert nav.last_scroll_steps >= 1
        assert "UP=62 Kgs|" in win32gui.GetWindowText(hwnd)

        # 3) Missing sensitive option: scrolls, never guesses, Escape closes cleanly, value stays ""
        ok_sens = nav.open_and_select(b_sens, "NonExistentCasteXYZ", field_id="Cast")
        time.sleep(0.12)
        assert ok_sens is False
        assert win32gui.GetWindowText(hwnd).endswith("|SENS=")
    finally:
        grabber.close()
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()
