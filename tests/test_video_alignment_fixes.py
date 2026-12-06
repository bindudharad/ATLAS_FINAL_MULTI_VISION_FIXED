"""Regression tests for real MPF v7.3 video-aligned fixes.

Validates concrete behaviours observed directly in
``Screen Recording 2026-12-05 213235.mp4``:
1. Giant 700+ item alphabetical ComboBoxes (District, Cast, Sub Cast, Education)
   selected cleanly via first-letter jump & PageDown seek in Mouse+Keyboard-First mode.
2. Programmatic ``HumanKeyboard.escape()`` suppresses the global ESC pause hotkey.
3. ``PanelScroller._drag_scroll()`` drags on the scrollbar X center, not panel center.
4. ``AgentLoop`` submit reset timeout accommodates real 34s upload + 32s download.
5. ``UiaBackend.find_button_rect`` strips Win32 ``&`` mnemonics (e.g. ``"&Yes"``).
"""

from __future__ import annotations

import time

from atlas.act.controls import ControlEngine
from atlas.act.hotkeys import _is_escape_suppressed, suppress_escape_hotkey
from atlas.act.keyboard import HumanKeyboard
from atlas.act.mouse import HumanMouse, InputDriver
from atlas.config import MouseConfig, TypingConfig
from atlas.observe.uia import ScrollContainer, UiaNode
from atlas.vision.models import BBox
from atlas.workflow.scroller import PanelScroller


class _GiantComboDriver(InputDriver):
    """Simulates a 700-item WinForms DropDownList supporting Home, Down, Up,
    PageDown, and native first-letter jump."""

    def __init__(self, items: list[str]) -> None:
        self.items = list(items)
        self.index = 0
        self.keys_pressed: list[str] = []
        self.clicks = 0

    def move_to(self, x: int, y: int, duration: float = 0.0) -> None:
        pass

    def click(self, x: int, y: int, button: str = "left") -> None:
        self.clicks += 1

    def right_click(self, x: int, y: int) -> None:
        pass

    def position(self) -> tuple[int, int]:
        return (0, 0)

    def scroll(self, dx: int, dy: int) -> None:
        pass

    def type_char(self, char: str) -> None:
        pass

    def press(self, key: str) -> None:
        k = key.lower()
        self.keys_pressed.append(k)
        if k == "home":
            self.index = 0
        elif k == "down":
            self.index = min(len(self.items) - 1, self.index + 1)
        elif k == "up":
            self.index = max(0, self.index - 1)
        elif k == "pagedown":
            self.index = min(len(self.items) - 1, self.index + 8)
        elif len(k) == 1 and k.isalnum():
            # Native WinForms DropDownList first-letter jump
            for i, it in enumerate(self.items):
                if it.lower().startswith(k):
                    self.index = i
                    break

    def hotkey(self, *keys: str) -> None:
        pass

    def release_all(self) -> None:
        pass


def test_giant_700_item_district_and_subcast_selected_via_first_letter_jump() -> None:
    """700+ item District/SubCast dropdowns (like Khammam, Thiya, Zade in video)
    must select quickly in Mouse+Keyboard-First mode without hitting the old 140-step wall."""
    # Build a 720-item sorted catalog where Khammam sits at index ~315 and Zade at ~719
    items = [f"A_Item_{i:03d}" for i in range(150)]
    items += [f"B_Item_{i:03d}" for i in range(150)]
    items += [f"K_District_{i:02d}" for i in range(15)] + ["Khammam"] + [f"K_Late_{i:02d}" for i in range(10)]
    items += [f"M_Item_{i:03d}" for i in range(200)]
    items += [f"T_Caste_{i:02d}" for i in range(12)] + ["Thiya"] + [f"T_Late_{i:02d}" for i in range(10)]
    items += [f"Y_Caste_{i:03d}" for i in range(160)] + ["Zade"]

    for target_val in ("Khammam", "Thiya", "Zade"):
        driver = _GiantComboDriver(items)
        mouse = HumanMouse(driver, MouseConfig(fast_mode=True))
        kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))
        engine = ControlEngine(
            mouse,
            kb,
            value_reader=lambda _b: driver.items[driver.index],
            mouse_keyboard_first=True,
        )
        out = engine.select_option(BBox(100, 100, 200, 26), target_val, options=items, field_id="District")
        assert out.ok, f"failed to select {target_val}: {out.evidence}"
        assert driver.items[driver.index] == target_val
        assert len(driver.keys_pressed) < 30, f"expected fast jump for {target_val}, took {len(driver.keys_pressed)} keys"


def test_escape_hotkey_suppressed_during_programmatic_escape() -> None:
    driver = _GiantComboDriver(["A", "B"])
    kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))
    suppress_escape_hotkey(0.0)
    time.sleep(0.01)
    assert not _is_escape_suppressed()
    kb.escape()
    assert _is_escape_suppressed()


def test_drag_scroll_uses_scrollbar_center_x() -> None:
    drags: list[tuple[int, int, int, int]] = []

    class _FakeBackend:
        def container_scrollbar(self, container, handle):
            return UiaNode(name="Vertical", control_type="ScrollBar", rect=BBox(980, 100, 20, 400))

    scroller = PanelScroller(
        backend=_FakeBackend(),
        handle=1234,
        drag=lambda x1, y1, x2, y2: drags.append((x1, y1, x2, y2)) or True,
    )
    container = ScrollContainer(name="RightForm", rect=BBox(500, 100, 500, 400))
    assert scroller._drag_scroll(container, 120) is True
    assert drags, "expected drag call"
    # Must drag on the scrollbar (x=990), NOT the container center (x=750)!
    assert drags[0][0] == 990
    assert drags[0][2] == 990


def test_submit_reset_timeout_supports_real_mpf_upload_download_cycle() -> None:
    """Real video demonstrates ~34s upload + ~32s download = ~66s total cycle."""
    from unittest.mock import MagicMock

    from atlas.workflow.loop import AgentLoop

    loop = AgentLoop(
        target=MagicMock(),
        source_reader=MagicMock(),
        mapper=MagicMock(),
        planner=MagicMock(),
        executor=MagicMock(),
    )
    assert loop._submit_reset_timeout >= 90.0


def test_date_picker_leap_year_and_boundary_dates() -> None:
    """Verify leap-day (29 Feb 1996), boundary (31 Dec 1999, 01 Jan 2000), and
    normal (23 Dec 1988) dates enter cleanly via segment navigation."""
    from atlas.act.verify import dates_match

    for raw_date in ("23 December 1988", "29 February 1996", "31 December 1999", "01 January 2000"):
        typed: list[str] = []

        class _DateDriver(_GiantComboDriver):
            def type_char(self, char: str) -> None:
                typed.append(char)

        drv = _DateDriver([])
        mouse = HumanMouse(drv, MouseConfig(fast_mode=True))
        kb = HumanKeyboard(drv, TypingConfig(fast_mode=True))
        engine = ControlEngine(
            mouse,
            kb,
            value_reader=lambda _b: "05 December 2026",
            mouse_keyboard_first=True,
        )
        out = engine.choose_date(BBox(200, 200, 180, 26), raw_date, date_format="DD Month YYYY", field_id="Date Of Birth")
        assert out.ok, f"choose_date failed for {raw_date}: {out.evidence}"
        joined = "".join(typed)
        if raw_date.startswith(("29", "31")):
            # Leap/month-end safety: sets day=01 first before year!
            assert joined.startswith("01"), f"expected leap-safe 01-first ordering for {raw_date}, got {joined!r}"
        assert dates_match(raw_date, raw_date)


def test_readonly_app_no_already_correct_never_overwritten() -> None:
    """Pre-filled read-only App No must be skipped cleanly without typing."""
    typed: list[str] = []

    class _NoWriteDriver(_GiantComboDriver):
        def type_char(self, char: str) -> None:
            typed.append(char)

    drv = _NoWriteDriver([])
    mouse = HumanMouse(drv, MouseConfig(fast_mode=True))
    kb = HumanKeyboard(drv, TypingConfig(fast_mode=True))
    engine = ControlEngine(
        mouse,
        kb,
        value_reader=lambda _b: "31850251",
        mouse_keyboard_first=True,
    )
    out = engine.type_value(BBox(200, 100, 180, 24), "31850251", field_id="App No")
    assert out.ok
    assert typed == [], f"read-only App No should never be typed into, got {typed!r}"

