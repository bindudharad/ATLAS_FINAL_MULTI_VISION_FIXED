"""Phase 7 tests: WinForms DateTimePicker DOB automation, read-only pre-filled
App No handling, and legacy 3-combo DateGroupTarget compatibility."""

from __future__ import annotations

from types import SimpleNamespace

from atlas.act.controls import ControlEngine
from atlas.act.keyboard import HumanKeyboard
from atlas.act.models import ActionType
from atlas.act.verify import dates_match
from atlas.config import TypingConfig
from atlas.vision.models import BBox, ElementType
from atlas.workflow.field_engine import (
    DateGroupTarget,
    FieldTarget,
    build_field_actions,
)


class _Driver:
    def __init__(self) -> None:
        self.typed: list[str] = []
        self.pressed: list[str] = []

    def position(self): return (0, 0)
    def move_to(self, x, y, duration=0.0): pass
    def click(self, x, y, clicks=1, interval=0.0): pass
    def right_click(self, x, y): pass
    def scroll(self, dx, dy): pass
    def type_char(self, ch): self.typed.append(ch)
    def press(self, key): self.pressed.append(key)
    def hotkey(self, *keys): pass
    def release_all(self): pass


class _Mouse:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int]] = []

    def move_to(self, x, y): pass
    def click(self, x, y): self.clicks.append((x, y))
    def scroll(self, direction, amount=3): pass


def test_single_winforms_date_picker_emits_choose_date_action() -> None:
    node = SimpleNamespace(
        name="Date Of Birth",
        control_type="Custom",
        element_type=ElementType.DATE_PICKER,
        rect=BBox(500, 200, 220, 24),
        enabled=True,
        options=[],
    )
    target = FieldTarget(node=node, value="23 December 1988", ordinal=0, _match_key=("n", "Custom", "Date Of Birth", 0))
    actions = build_field_actions(target)
    assert [a.type for a in actions] == [ActionType.CLICK, ActionType.CHOOSE_DATE]
    assert actions[1].value == "23 December 1988"


def test_winforms_datetimepicker_segment_entry_replaces_calendar_drilling() -> None:
    driver = _Driver()
    mouse = _Mouse()
    kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))
    engine = ControlEngine(
        mouse=mouse,
        keyboard=kb,
        typing_config=TypingConfig(fast_mode=True),
        value_reader=lambda _bbox: "05 December 2026",
    )
    outcome = engine.choose_date(BBox(500, 200, 220, 24), "23 December 1988", None, "Date Of Birth")
    assert outcome.ok is True
    assert "segment-entered" in outcome.evidence
    assert "".join(driver.typed) == "23121988"
    assert driver.pressed == ["right", "right", "enter"]


def test_choose_date_skips_when_already_matching_semantically() -> None:
    driver = _Driver()
    mouse = _Mouse()
    kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))
    engine = ControlEngine(
        mouse=mouse,
        keyboard=kb,
        typing_config=TypingConfig(fast_mode=True),
        value_reader=lambda _bbox: "23 December 1988",
    )
    outcome = engine.choose_date(BBox(500, 200, 220, 24), "1988-12-23", None, "Date Of Birth")
    assert outcome.ok is True
    assert "already matches" in outcome.evidence
    assert driver.typed == []
    assert dates_match("23 December 1988", "1988-12-23")


def test_legacy_three_combo_date_group_still_emits_select_actions() -> None:
    subs = [
        FieldTarget(
            node=SimpleNamespace(
                name=part, control_type="ComboBox", element_type=ElementType.COMBOBOX,
                rect=BBox(500 + i * 70, 200, 60, 24), enabled=True, options=[],
            ),
            value=val,
            ordinal=i,
            _match_key=("n", "ComboBox", part, i),
        )
        for i, (part, val) in enumerate([("Day", "23"), ("Month", "12"), ("Year", "1988")])
    ]
    group = DateGroupTarget(targets=subs, date_value="23 December 1988")
    actions = build_field_actions(group)
    assert [a.type for a in actions] == [ActionType.CLICK, ActionType.SELECT] * 3
