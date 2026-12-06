"""Phase 5 comprehensive tests for 4-tier dropdown automation:

- Method 1: Direct UIA SelectionItem / visible option click
- Method 2: Session option cache & explicit invalidation
- Method 3: Verified keyboard navigation (Home + Down + live read-back + Enter)
- Method 4: Visual OCR scrolling fallback (downward AND upward-opening popups,
  bounded scroll + stall detection + Escape on missing option)
- Strict safety rules: sensitive MPF dropdowns (Cast, Sub Cast, Religion,
  Education, Height, Weight, Rashi, Nakshatra, Health Info, Any Disability)
  NEVER select a vague/similar option; missing options fail for manual review.
"""

from __future__ import annotations

from atlas.act.controls import (
    ControlEngine,
    VisualDropdownNavigator,
    exact_option_match,
    is_sensitive_dropdown,
)
from atlas.act.keyboard import HumanKeyboard
from atlas.config import TypingConfig
from atlas.observe.uia import UiaBackend
from atlas.vision.models import BBox, OcrText


class _Driver:
    def __init__(self) -> None:
        self.pressed: list[str] = []
        self.typed: list[str] = []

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
        self.scrolls: list[tuple[str, int]] = []

    def move_to(self, x, y): pass
    def click(self, x, y): self.clicks.append((x, y))
    def scroll(self, direction, amount=3): self.scrolls.append((direction, amount))


def test_exact_option_match_and_sensitive_safety() -> None:
    assert exact_option_match("Ezhava", "ezhava") is True
    assert exact_option_match("Mesha / Aries", "Mesha/Aries") is True
    assert exact_option_match("6.00 / 72 in / 182.9 cm / 1.83 m", "6.00/72 in/182.9 cm/1.83 m") is True
    # Similar castes / degrees / weights MUST NEVER match!
    assert exact_option_match("Ezhuthachan", "Ezhava") is False
    assert exact_option_match("Faqir", "Fakir") is False
    assert exact_option_match("DipSc", "Diploma") is False
    assert exact_option_match("111 Kgs", "112 Kgs") is False

    for fid in ("Cast", "Sub Cast", "Religion", "Mother Tongue", "Nakshatra", "Rashi", "Education", "Height", "Weight", "Health Info", "Any Disability"):
        assert is_sensitive_dropdown(fid), fid


def test_method_2_session_option_cache_and_invalidation() -> None:
    backend = UiaBackend.__new__(UiaBackend)
    backend._option_cache = {}
    box = BBox(500, 300, 200, 24)
    backend.remember_options(100, box, ["Hindu", "Muslim", "Christian"])
    assert backend.cached_options(100, box) == ["Hindu", "Muslim", "Christian"]
    backend.invalidate_options(100, box)
    assert backend.cached_options(100, box) is None


def test_method_3_verified_keyboard_navigation_reads_highlighted_before_enter() -> None:
    items = ["Ekaradorabiddalu", "Ekili", "Elakula", "Elems", "Ezhava", "Ezhuthachan"]
    idx = {"i": 2}  # starts somewhere in middle

    class _NavDriver(_Driver):
        def press(self, key):
            super().press(key)
            if key == "home":
                idx["i"] = 0
            elif key == "down":
                idx["i"] = min(len(items) - 1, idx["i"] + 1)

    driver = _NavDriver()
    mouse = _Mouse()
    kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))
    engine = ControlEngine(
        mouse=mouse,
        keyboard=kb,
        typing_config=TypingConfig(fast_mode=True),
        value_reader=lambda _bbox: items[idx["i"]],
    )
    outcome = engine.select_option(BBox(500, 300, 200, 24), "Ezhava", None, "Cast")
    assert outcome.ok is True
    assert "verified-keyboard" in outcome.evidence
    assert driver.pressed[0] == "home"
    assert driver.pressed[-1] == "enter"
    assert items[idx["i"]] == "Ezhava"


def test_method_4_visual_scrolling_finds_option_after_scrolling() -> None:
    pages = [
        [OcrText("4.00 / 48 in / 121.9 cm / 1.22 m", BBox(10, 10, 180, 18)), OcrText("4.01 / 49 in / 124.5 cm / 1.24 m", BBox(10, 32, 180, 18))],
        [OcrText("5.05 / 65 in / 165.1 cm / 1.65 m", BBox(10, 10, 180, 18)), OcrText("5.06 / 66 in / 167.6 cm / 1.68 m", BBox(10, 32, 180, 18))],
        [OcrText("5.11 / 71 in / 180.3 cm / 1.80 m", BBox(10, 10, 180, 18)), OcrText("6.00 / 72 in / 182.9 cm / 1.83 m", BBox(10, 32, 180, 18))],
    ]
    mouse = _Mouse()
    driver = _Driver()
    kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))

    def fake_ocr(_region: BBox):
        page_idx = min(len(mouse.scrolls), len(pages) - 1)
        return pages[page_idx]

    nav = VisualDropdownNavigator(ocr_reader=fake_ocr, mouse=mouse, keyboard=kb, max_scrolls=10)
    ok = nav.select(BBox(500, 400, 220, 24), "6.00 / 72 in / 182.9 cm / 1.83 m", "Height")
    assert ok is True
    assert len(mouse.scrolls) == 2
    assert len(mouse.clicks) == 1


def test_method_4_handles_upward_opening_popup_like_mpf_weight() -> None:
    """When Weight sits at the bottom of the panel, the popup renders ABOVE the control."""
    field_box = BBox(500, 760, 220, 24)
    mouse = _Mouse()
    driver = _Driver()
    kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))

    def fake_ocr(region: BBox):
        # Below the control is empty (clipped by bottom of dialog); above holds options!
        if region.top >= field_box.bottom:
            return []
        return [
            OcrText("110 Kgs", BBox(10, 150, 100, 18)),
            OcrText("111 Kgs", BBox(10, 172, 100, 18)),
            OcrText("112 Kgs", BBox(10, 194, 100, 18)),
        ]

    nav = VisualDropdownNavigator(ocr_reader=fake_ocr, mouse=mouse, keyboard=kb, max_scrolls=5)
    ok = nav.select(field_box, "112 Kgs", "Weight")
    assert ok is True
    assert len(mouse.clicks) == 1
    # Click landed above field_box.top!
    assert mouse.clicks[0][1] < field_box.top


def test_sensitive_dropdown_missing_option_marks_manual_review_never_guesses() -> None:
    mouse = _Mouse()
    driver = _Driver()
    kb = HumanKeyboard(driver, TypingConfig(fast_mode=True))

    def fake_ocr(_region: BBox):
        return [OcrText("Ezhuthachan", BBox(10, 10, 120, 18)), OcrText("Fakir", BBox(10, 32, 120, 18))]

    nav = VisualDropdownNavigator(ocr_reader=fake_ocr, mouse=mouse, keyboard=kb, max_scrolls=4, stall_limit=2)
    engine = ControlEngine(
        mouse=mouse,
        keyboard=kb,
        typing_config=TypingConfig(fast_mode=True),
        visual_option_selector=nav.select,
    )
    outcome = engine.select_option(BBox(500, 300, 200, 24), "Ezhava", ["Ezhuthachan", "Fakir"], "Cast")
    assert outcome.ok is False
    assert "manual review" in outcome.evidence.lower()
    assert mouse.clicks == []
    assert "esc" in driver.pressed
