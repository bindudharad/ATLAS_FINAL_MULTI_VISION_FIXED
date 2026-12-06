"""Field control actions.

Defines the ``ControlInterface`` implemented by both the desktop control engine
(mouse/keyboard/clipboard) and the web DOM control engine (Playwright). The
action executor depends only on the interface, so swapping a target never
changes the executor.
"""

from __future__ import annotations

import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

from atlas.act.keyboard import HumanKeyboard
from atlas.act.mouse import HumanMouse
from atlas.config import TypingConfig
from atlas.core.logging import logger
from atlas.vision.models import BBox

ValueSetter = Callable[[BBox, str], bool]
ValueReader = Callable[[BBox], str | None]
#: Visual scrolling dropdown fallback: (bbox, value, field_id) -> bool.
VisualDropdownSelector = Callable[[BBox, str, str | None], bool]
#: Session option cache reader/writer hooks.
OptionCacheReader = Callable[[BBox, str | None], list[str] | None]

#: Direct UIA dropdown selection: (bbox, value, declared_options, field_id) -> bool.
#: Returns True when the option was selected without keyboard interaction.
OptionSetter = Callable[[BBox, str, list[str] | None, str | None], bool]
OptionLocator = Callable[[BBox, str, str | None], BBox | None]
#: Closes/inspects a selection panel. ``False`` means UIA still sees it open;
#: ``None`` means that control does not expose an observable panel state.
SelectionCloser = Callable[[BBox, str, str | None], bool | None]


#: High-sensitivity MPF dropdown fields that MUST NEVER use loose fuzzy
#: matching (selecting a similar Caste, Religion, Education, Height, Weight,
#: Nakshatra, Rashi, or Health/Disability option would corrupt the record).
SENSITIVE_DROPDOWN_TOKENS: tuple[str, ...] = (
    "cast",
    "caste",
    "subcast",
    "sub_cast",
    "sub cast",
    "religion",
    "mother tongue",
    "mothertongue",
    "nakshatra",
    "rashi",
    "pada",
    "health",
    "disability",
    "diet",
    "education",
    "height",
    "weight",
    "district",
    "state",
    "emp status",
    "annual income",
)


def normalize_option_text(text: str) -> str:
    """Canonical option comparison key (case/spacing/slash-spacing insensitive)."""
    s = (text or "").strip().lower()
    s = re.sub(r"\s*/\s*", " / ", s)
    s = re.sub(r"\s+", " ", s)
    return s


def exact_option_match(candidate: str, expected: str) -> bool:
    """Strict exact match on normalized option text (never substring/fuzzy)."""
    c = normalize_option_text(candidate)
    e = normalize_option_text(expected)
    if not c or not e:
        return False
    if c == e:
        return True
    # Also allow punctuation-stripped exact equality (e.g. "D.Arch" vs "D Arch")
    c_alnum = re.sub(r"[^a-z0-9]", "", c)
    e_alnum = re.sub(r"[^a-z0-9]", "", e)
    return bool(c_alnum) and c_alnum == e_alnum


def is_sensitive_dropdown(field_id: str | None) -> bool:
    """True when the dropdown belongs to a strict-match domain category."""
    if not field_id:
        return False
    norm = re.sub(r"[_\-:]+", " ", field_id.lower())
    return any(tok in norm for tok in SENSITIVE_DROPDOWN_TOKENS)


class VisualDropdownNavigator:
    """Visual OCR + bounded mouse-wheel scrolling selector for dropdowns without
    search boxes (Mouse + Keyboard First).

    Workflow (handles both downward-opening AND upward-opening popups such as
    MPF v7.3 ``Weight`` near the bottom of the form):
    1. Optionally clicks the dropdown to open its popup (with arrow-click
       recovery if no visual change / popup rect is detected).
    2. Detects popup bounds automatically (read-only popup rect, before/after
       screenshot diff below vs above the field, or OCR line presence).
    3. Captures visible options via local OCR.
    4. If exact match is visible -> moves mouse to that exact row and clicks it.
    5. Otherwise -> moves mouse INSIDE the popup list, scrolls down with the
       mouse wheel, verifies visible options actually changed, and repeats
       until located or bounded end-of-list stall is reached.
    6. Never guesses on missing options: presses Escape and returns False.
    """

    def __init__(
        self,
        ocr_reader: Callable[[BBox], list],
        mouse: HumanMouse,
        keyboard: HumanKeyboard,
        popup_height: int = 230,
        max_scrolls: int = 25,
        stall_limit: int = 2,
        scroll_notches: int = 5,
        frame_grabber: Callable[[BBox], object] | None = None,
        popup_rect_provider: Callable[[BBox], BBox | None] | None = None,
        value_reader: ValueReader | None = None,
    ) -> None:
        self._ocr_reader = ocr_reader
        self._mouse = mouse
        self._keyboard = keyboard
        self._popup_height = max(80, int(popup_height))
        self._max_scrolls = max(1, int(max_scrolls))
        self._stall_limit = max(1, int(stall_limit))
        self._scroll_notches = max(1, int(scroll_notches))
        self._frame_grabber = frame_grabber
        self._popup_rect_provider = popup_rect_provider
        self._value_reader = value_reader
        self.last_popup_direction: str = ""
        self.last_scroll_steps: int = 0

    def open_and_select(
        self,
        field_bbox: BBox,
        expected: str,
        field_id: str | None = None,
        popup_bbox: BBox | None = None,
    ) -> bool:
        """Click dropdown to open (with visual open check + click recovery), then select."""
        target = str(expected or "").strip()
        if not target or field_bbox is None:
            return False

        below_probe = BBox(field_bbox.left, field_bbox.bottom, max(field_bbox.width, 180), self._popup_height)
        above_probe = BBox(
            field_bbox.left,
            max(0, field_bbox.top - self._popup_height),
            max(field_bbox.width, 180),
            min(self._popup_height, field_bbox.top),
        )
        before_below = self._grab_frame(below_probe)
        before_above = self._grab_frame(above_probe) if above_probe.height >= 40 else None

        # Attempt 1: click dropdown center; Attempt 2 (recovery): click right arrow.
        click_points = [
            field_bbox.center,
            (max(field_bbox.left + 2, field_bbox.right - 10), field_bbox.center[1]),
        ]
        detected_box = popup_bbox
        for cx, cy in click_points:
            self._mouse.click(int(cx), int(cy))
            time.sleep(0.1)
            detected_box = self._detect_open_popup(
                field_bbox, below_probe, above_probe, before_below, before_above
            )
            if detected_box is not None:
                break

        return self.select(field_bbox, target, field_id=field_id, popup_bbox=detected_box or popup_bbox)

    def select(
        self,
        field_bbox: BBox,
        expected: str,
        field_id: str | None = None,
        popup_bbox: BBox | None = None,
    ) -> bool:
        """Scan visible popup rows via OCR, scrolling down until exact match or end."""
        target = str(expected or "").strip()
        if not target or field_bbox is None:
            return False

        self.last_scroll_steps = 0
        below_box = popup_bbox or BBox(
            field_bbox.left,
            field_bbox.bottom,
            max(field_bbox.width, 180),
            self._popup_height,
        )
        above_box = BBox(
            field_bbox.left,
            max(0, field_bbox.top - self._popup_height),
            max(field_bbox.width, 180),
            min(self._popup_height, field_bbox.top),
        )

        # Pick active popup region: explicit/live popup rect -> below -> upward above.
        if popup_bbox is not None:
            active_box = popup_bbox
            self.last_popup_direction = "upward" if popup_bbox.bottom <= field_bbox.top + 4 else "downward"
            lines = self._scan_lines(active_box)
        else:
            live_popup = self._query_popup_rect(field_bbox)
            if live_popup is not None:
                active_box = live_popup
                self.last_popup_direction = "upward" if live_popup.bottom <= field_bbox.top + 4 else "downward"
                lines = self._scan_lines(active_box)
            else:
                active_box = below_box
                self.last_popup_direction = "downward"
                lines = self._scan_lines(active_box)
                if not lines and above_box.height >= 40:
                    above_lines = self._scan_lines(above_box)
                    if above_lines:
                        active_box = above_box
                        self.last_popup_direction = "upward"
                        lines = above_lines

        last_sig: tuple[str, ...] | None = None
        last_frame = self._grab_frame(active_box)
        stalls = 0

        for step in range(self._max_scrolls + 1):
            if step > 0:
                self.last_scroll_steps = step
                cx, cy = active_box.center
                self._mouse.move_to(cx, cy)
                self._mouse.scroll("down", self._scroll_notches)
                time.sleep(0.05)
                lines = self._scan_lines(active_box)

            for text, row_bbox in lines:
                if exact_option_match(text, target):
                    # A row_bbox from read_image(crop) is crop-relative in BOTH axes;
                    # if either axis sits outside active_box's screen origin, shift both.
                    crop_relative = row_bbox.left < active_box.left or row_bbox.top < active_box.top
                    click_x = (active_box.left + row_bbox.center[0]) if crop_relative else row_bbox.center[0]
                    click_y = (active_box.top + row_bbox.center[1]) if crop_relative else row_bbox.center[1]
                    self._mouse.click(int(click_x), int(click_y))
                    time.sleep(0.05)
                    if self._value_reader is not None:
                        try:
                            obs = self._value_reader(field_bbox)
                            if obs and not exact_option_match(obs, target):
                                logger.debug(
                                    "visual dropdown click verification mismatch for {}: expected={!r} observed={!r}",
                                    field_id, target, obs,
                                )
                        except Exception:
                            pass
                    return True

            sig = tuple(normalize_option_text(t) for t, _ in lines)
            cur_frame = self._grab_frame(active_box)
            frame_changed = self._frames_differ(last_frame, cur_frame)
            last_frame = cur_frame
            if (not sig or sig == last_sig) and not frame_changed:
                stalls += 1
                if stalls >= self._stall_limit:
                    break
            else:
                stalls = 0
            last_sig = sig

        # Option not found: dismiss popup cleanly and signal manual review.
        try:
            self._keyboard.escape()
        except Exception:
            pass
        return False

    def _query_popup_rect(self, field_bbox: BBox) -> BBox | None:
        if self._popup_rect_provider is None:
            return None
        try:
            return self._popup_rect_provider(field_bbox)
        except Exception:
            return None

    def _grab_frame(self, region: BBox) -> object | None:
        if self._frame_grabber is None or region.width <= 0 or region.height <= 0:
            return None
        try:
            return self._frame_grabber(region)
        except Exception:
            return None

    @staticmethod
    def _frames_differ(a: object | None, b: object | None, threshold: float = 0.8) -> bool:
        if a is None or b is None:
            return False
        try:
            import numpy as np

            arr_a = np.asarray(a, dtype=np.int16)
            arr_b = np.asarray(b, dtype=np.int16)
            if arr_a.shape != arr_b.shape or arr_a.size == 0:
                return False
            return float(np.abs(arr_a - arr_b).mean()) >= threshold
        except Exception:
            return False

    def _detect_open_popup(
        self,
        field_bbox: BBox,
        below_probe: BBox,
        above_probe: BBox,
        before_below: object | None,
        before_above: object | None,
    ) -> BBox | None:
        live = self._query_popup_rect(field_bbox)
        if live is not None:
            return live
        after_below = self._grab_frame(below_probe)
        if self._frames_differ(before_below, after_below):
            return below_probe
        if above_probe.height >= 40:
            after_above = self._grab_frame(above_probe)
            if self._frames_differ(before_above, after_above):
                return above_probe
        return None

    def _scan_lines(self, region: BBox) -> list[tuple[str, BBox]]:
        try:
            raw = self._ocr_reader(region) or []
        except Exception as exc:
            logger.debug("visual dropdown OCR failed: {}", exc)
            return []
        out: list[tuple[str, BBox]] = []
        for item in raw:
            txt = (getattr(item, "text", None) or "").strip()
            box = getattr(item, "bbox", None)
            if txt and box is not None:
                out.append((txt, box))
        return out


@dataclass
class ControlOutcome:
    """Result of a control operation."""

    ok: bool
    evidence: str = ""


class ControlInterface(ABC):
    """Operations the executor can perform on a single field."""

    @abstractmethod
    def focus(self, bbox: BBox | None, field_id: str | None = None) -> ControlOutcome: ...

    @abstractmethod
    def click_field(self, bbox: BBox | None, field_id: str | None = None) -> ControlOutcome: ...

    @abstractmethod
    def type_value(self, bbox: BBox | None, value: str, field_id: str | None = None) -> ControlOutcome: ...

    @abstractmethod
    def clear(self, bbox: BBox | None, field_id: str | None = None) -> ControlOutcome: ...

    @abstractmethod
    def select_option(
        self, bbox: BBox | None, value: str, options: list[str] | None = None, field_id: str | None = None
    ) -> ControlOutcome: ...

    @abstractmethod
    def toggle(self, bbox: BBox | None, value: str, field_id: str | None = None) -> ControlOutcome: ...

    @abstractmethod
    def choose_date(
        self, bbox: BBox | None, value: str, date_format: str | None = None, field_id: str | None = None
    ) -> ControlOutcome: ...

    @abstractmethod
    def press_tab(self) -> ControlOutcome: ...

    @abstractmethod
    def press_enter(self) -> ControlOutcome: ...

    @abstractmethod
    def press_escape(self) -> ControlOutcome: ...

    @abstractmethod
    def scroll(self, direction: str, amount: int = 3) -> ControlOutcome: ...

    def scroll_by_keys(self, direction: str, amount: int = 3) -> ControlOutcome:
        """Scroll via keyboard (PageUp/PageDown/Home/End).

        Default implementation reports it is unsupported so the executor can
        fall through to the scroll-bar strategy. Engines that can scroll a
        focused container by keys override this.
        """
        return ControlOutcome(ok=False, evidence="keyboard scroll not supported")

    def scroll_bar(self, direction: str, amount: int = 3) -> ControlOutcome:
        """Scroll by dragging / clicking the window's scroll bar.

        Default implementation reports it is unsupported so the executor can
        give up cleanly. Engines that can reach a scroll bar override this.
        """
        return ControlOutcome(ok=False, evidence="scroll-bar scroll not supported")

    @abstractmethod
    def paste(self, value: str, field_id: str | None = None) -> ControlOutcome: ...

    @abstractmethod
    def upload_file(self, bbox: BBox | None, path: str, field_id: str | None = None) -> ControlOutcome: ...


class ControlEngine(ControlInterface):
    """Desktop control engine: mouse, keyboard and clipboard."""

    def __init__(
        self,
        mouse: HumanMouse,
        keyboard: HumanKeyboard,
        typing_config: TypingConfig | None = None,
        clipboard_use_long: bool = True,
        clipboard_min_length: int = 25,
        value_setter: ValueSetter | None = None,
        value_reader: ValueReader | None = None,
        option_setter: OptionSetter | None = None,
        option_locator: OptionLocator | None = None,
        selection_closer: SelectionCloser | None = None,
        visual_option_selector: VisualDropdownSelector | None = None,
        button_invoker: Callable[[BBox], bool] | None = None,
        popup_rect_provider: Callable[[BBox], BBox | None] | None = None,
        option_cache_reader: Callable[[BBox, str | None], list[str] | None] | None = None,
        mouse_keyboard_first: bool = False,
    ) -> None:
        self._mouse = mouse
        self._keyboard = keyboard
        self._typing = typing_config or TypingConfig()
        self._clipboard_long = clipboard_use_long
        self._clipboard_min = clipboard_min_length
        self._mouse_keyboard_first = bool(mouse_keyboard_first)
        # In Mouse+Keyboard-First mode, direct UIA write/select/invoke mutations
        # are disabled so every interaction happens via real mouse & keyboard.
        self._value_setter = None if self._mouse_keyboard_first else value_setter
        self._value_reader = value_reader
        self._option_setter = None if self._mouse_keyboard_first else option_setter
        self._option_locator = option_locator
        self._selection_closer = selection_closer
        self._visual_option_selector = visual_option_selector
        self._button_invoker = None if self._mouse_keyboard_first else button_invoker
        self._popup_rect_provider = popup_rect_provider
        self._option_cache_reader = option_cache_reader
        self._selection_panel_open = False
        self._last_focused_bbox: BBox | None = None

    def invalidate_focus(self) -> None:
        """Reset cached focus tracking after scrolls or layout transitions."""
        self._last_focused_bbox = None

    def focus(self, bbox: BBox | None, field_id: str | None = None) -> ControlOutcome:
        if bbox is None:
            return ControlOutcome(ok=True, evidence="focus skipped (no bbox)")
        x, y = bbox.center
        self._mouse.click(x, y)
        self._last_focused_bbox = bbox
        if not getattr(self._typing, "fast_mode", False):
            time.sleep(0.15)
        return ControlOutcome(ok=True, evidence=f"focused ({x},{y})")

    def click_field(self, bbox: BBox | None, field_id: str | None = None) -> ControlOutcome:
        if bbox is None:
            return ControlOutcome(ok=False, evidence="no bbox for click")
        if self._button_invoker is not None:
            try:
                if self._button_invoker(bbox):
                    return ControlOutcome(ok=True, evidence=f"invoked native button at {bbox.center}")
            except Exception as exc:
                logger.debug("button_invoker failed: {}", exc)
        x, y = bbox.center
        self._mouse.click(x, y)
        self._last_focused_bbox = bbox
        if not getattr(self._typing, "fast_mode", False):
            time.sleep(0.1)
        return ControlOutcome(ok=True, evidence=f"clicked ({x},{y})")

    def type_value(self, bbox: BBox | None, value: str, field_id: str | None = None) -> ControlOutcome:
        target_str = str(value)
        current = self._read_current_value(bbox)
        if current is not None and current.strip().lower() == target_str.strip().lower() and target_str.strip():
            return ControlOutcome(ok=True, evidence="already holds value (skipped)")
        if self._try_set_value(bbox, target_str, field_id):
            return ControlOutcome(ok=True, evidence=f"set via UIA ValuePattern {len(target_str)} chars")
        self._ensure_focus(bbox)
        # Avoid unnecessary clearing when the control is already confirmed empty.
        if current is None or current != "":
            self._keyboard.clear_field()
            if not getattr(self._typing, "fast_mode", False):
                time.sleep(0.1)
        if self._clipboard_long and len(target_str) >= self._clipboard_min:
            self._paste_value(target_str)
            return ControlOutcome(ok=True, evidence=f"pasted {len(target_str)} chars")
        self._keyboard.type_text(target_str)
        return ControlOutcome(ok=True, evidence=f"typed {len(target_str)} chars")

    def clear(self, bbox: BBox | None, field_id: str | None = None) -> ControlOutcome:
        if self._try_set_value(bbox, "", field_id):
            return ControlOutcome(ok=True, evidence="cleared via UIA ValuePattern")
        self._ensure_focus(bbox)
        self._keyboard.clear_field()
        return ControlOutcome(ok=True, evidence="cleared")

    def select_option(
        self, bbox: BBox | None, value: str, options: list[str] | None = None, field_id: str | None = None
    ) -> ControlOutcome:
        value_str = str(value or "").strip()
        logger.info("[SELECT] field={} option={!r} opening", field_id or "<unknown>", value_str)
        if not value_str:
            return ControlOutcome(ok=True, evidence=f"select skipped (empty value) for {field_id!r}")

        # Pre-check: skip if control already holds the exact requested option.
        current = self._read_current_value(bbox)
        if current is not None and exact_option_match(current, value_str):
            if self._popup_rect_provider is not None and bbox is not None:
                try:
                    if self._popup_rect_provider(bbox) is not None:
                        self._keyboard.escape()
                except Exception:
                    pass
            return ControlOutcome(ok=True, evidence=f"already selected {value_str!r}")

        strict = is_sensitive_dropdown(field_id)

        # Early O(1) read-only short-circuit for sensitive dropdowns BEFORE any
        # mouse wheel or keyboard arrow touches the WinForms DropDownList (which
        # can mutate SelectedIndex from -1 to 0 even if Escape is pressed).
        known_options = list(options) if options else []
        if strict and not known_options and self._option_cache_reader is not None and bbox is not None:
            try:
                cached_opts = self._option_cache_reader(bbox, field_id)
                if cached_opts:
                    known_options = list(cached_opts)
            except Exception:
                pass
        if (
            strict
            and (self._option_setter is not None or self._mouse_keyboard_first)
            and known_options
            and self._find_option_index(known_options, value_str, strict=True) is None
        ):
            try:
                self._keyboard.escape()
            except Exception:
                pass
            return ControlOutcome(
                ok=False,
                evidence=f"option {value_str!r} not in options for sensitive dropdown {field_id!r}; manual review required",
            )

        # Method 1a: Visible rendered option click (+ bounded mouse-wheel scroll
        # inside open dropdown popup in Mouse+Keyboard-First mode, supporting
        # both downward-opening and upward-opening popups).
        if self._option_locator is not None and bbox is not None:
            try:
                option_bbox = self._option_locator(bbox, value_str, field_id)
            except Exception as exc:
                logger.debug("selection option lookup failed for {}: {}", field_id, exc)
                option_bbox = None
            if option_bbox is not None:
                logger.info("[SELECT] field={} panel_open=YES option_found=YES", field_id or "<unknown>")
                self._mouse.click(*option_bbox.center)
                return self._selection_complete(field_id, value_str, "visible-option-click", bbox)

            # Fast Mouse+Keyboard-First path for off-viewport options inside long
            # WinForms DropDownLists (District, Cast, Sub Cast, Education, Annual
            # Income): real mouse click + Home -> First-Letter Jump + PageDown seek
            # selects in < 0.15s instead of 80 wheel-scroll steps (~8s), while
            # remaining 100% read-back verified. For sensitive dropdowns we only
            # run this ahead of popup wheel-scroll when known_options already
            # verified the exact option exists (read-only check above).
            if (
                self._mouse_keyboard_first
                and self._value_reader is not None
                and (not strict or bool(known_options))
            ):
                if self._select_by_verified_keyboard(
                    bbox, value_str, field_id, options=known_options or options, max_steps=400,
                ):
                    return self._selection_complete(field_id, value_str, "verified-keyboard", bbox)

            if self._mouse_keyboard_first and self._popup_rect_provider is not None:
                popup_rect = None
                try:
                    popup_rect = self._popup_rect_provider(bbox)
                except Exception:
                    popup_rect = None
                if popup_rect is not None:
                    # Scroll inside the open popup with real mouse wheel until the
                    # exact option becomes visible, then click it directly.
                    # Never mutates SelectedIndex if absent — Escape cancels cleanly!
                    cx, cy = popup_rect.center
                    for _ in range(80):
                        self._mouse.scroll_at(cx, cy, "down", 5)
                        time.sleep(0.015)
                        try:
                            option_bbox = self._option_locator(bbox, value_str, field_id)
                        except Exception:
                            option_bbox = None
                        if option_bbox is not None:
                            logger.info("[SELECT] field={} popup_scrolled=YES option_found=YES", field_id or "<unknown>")
                            self._mouse.click(*option_bbox.center)
                            return self._selection_complete(field_id, value_str, "popup-wheel-click", bbox)
                        # Check if popup closed unexpectedly
                        try:
                            if self._popup_rect_provider(bbox) is None:
                                break
                        except Exception:
                            break
                    # Not found in full popup scroll: press Escape cleanly without guessing.
                    try:
                        self._keyboard.escape()
                    except Exception:
                        pass
                    if strict:
                        return ControlOutcome(
                            ok=False,
                            evidence=f"option {value_str!r} not found in sensitive dropdown {field_id!r}; manual review required",
                        )

        # Method 1b + 2: Direct UIA SelectionItem / ExpandCollapse + session option cache.
        if self._option_setter is not None and bbox is not None:
            try:
                if self._option_setter(bbox, value_str, options, field_id):
                    return self._selection_complete(field_id, value_str, "UIA direct", bbox)
            except Exception as exc:
                logger.debug("uia direct select failed: {}", exc)

        # Short-circuit for sensitive dropdowns when an authoritative option list
        # is already known (read-only) and the exact normalized value is absent:
        # NEVER step arrows through a WinForms DropDownList (which mutates
        # SelectedIndex even if Escape is pressed) or guess a nearby option!
        if (
            strict
            and (self._option_setter is not None or self._mouse_keyboard_first)
            and options
            and self._find_option_index(options, value_str, strict=True) is None
        ):
            return ControlOutcome(
                ok=False,
                evidence=f"option {value_str!r} not in options for sensitive dropdown {field_id!r}; manual review required",
            )

        # Method 3 (verified mouse-click + keyboard navigation):
        # Click dropdown to focus/open, use first-letter jump + option-index seek
        # + Home/Down fallback with live read-back, and press Enter ONLY when
        # exact_option_match succeeds. Handles 600–1,000+ item MPF catalogs
        # (District, Cast, Sub Cast, Education) and 1-row clipped popups cleanly.
        if self._value_reader is not None and bbox is not None:
            if self._select_by_verified_keyboard(
                bbox, value_str, field_id, options=options, max_steps=400,
            ):
                return self._selection_complete(field_id, value_str, "verified-keyboard", bbox)

        # Method 4 (visual OCR scrolling fallback — supports upward & downward popups).
        if self._visual_option_selector is not None and bbox is not None:
            try:
                if self._visual_option_selector(bbox, value_str, field_id):
                    return self._selection_complete(field_id, value_str, "visual-scroll", bbox)
            except Exception as exc:
                logger.debug("visual dropdown scroll failed for {}: {}", field_id, exc)
            if strict:
                return ControlOutcome(
                    ok=False,
                    evidence=f"option {value_str!r} not found in sensitive dropdown {field_id!r}; manual review required",
                )

        # Fallback arrow-key selection when static option list is known.
        if options:
            idx = self._find_option_index(options, value_str, strict=strict)
            if idx is not None:
                logger.debug(
                    "select_option {} value={!r} options={} idx={} (arrow branch, bbox={})",
                    field_id, value_str, len(options), idx, bbox,
                )
                self._ensure_focus(bbox)
                time.sleep(self._typing.dropdown_wait)
                self._keyboard.press("down", idx + 1)
                self._keyboard.enter()
                return self._selection_complete(field_id, value_str, f"arrow-selected #{idx}", bbox)
            if strict:
                # Sensitive dropdown had an explicit option list and exact value was absent:
                # NEVER pick a vague/nearby caste, religion, education, height, or weight!
                return ControlOutcome(
                    ok=False,
                    evidence=f"option {value_str!r} not in options for sensitive dropdown {field_id!r}; manual review required",
                )

        if strict and self._value_reader is not None and bbox is not None:
            return ControlOutcome(
                ok=False,
                evidence=f"option {value_str!r} not located in sensitive dropdown {field_id!r}; manual review required",
            )

        logger.debug(
            "select_option {} value={!r} options={} (typed branch, bbox={})",
            field_id, value_str, len(options or ()), bbox,
        )
        self._ensure_focus(bbox)
        self._keyboard.type_text(value_str)
        time.sleep(self._typing.dropdown_wait)
        self._keyboard.enter()
        return self._selection_complete(field_id, value_str, f"typed option {value_str!r}", bbox)

    def _select_by_verified_keyboard(
        self,
        bbox: BBox,
        value_str: str,
        field_id: str | None = None,
        options: list[str] | None = None,
        max_steps: int = 400,
    ) -> bool:
        """Click dropdown to focus and select ``value_str`` via real keyboard
        navigation verified by ``value_reader`` before pressing Enter.

        Supports huge 600–1,000+ item WinForms DropDownLists (e.g. District,
        Cast, Sub Cast, Education) via:
        1. First-letter jump + prefix sweep (native WinForms DropDownList
           behaviour: pressing 'k' jumps straight to the 'K...' block).
        2. Optional index-guided ``PageDown`` seek when read-only ``options``
           is known.
        3. Bounded ``Home`` + ``Down`` fallback scan.
        """
        self._ensure_focus(bbox, force=self._mouse_keyboard_first)
        self._keyboard.press("home")
        observed_home = self._read_current_value(bbox)
        if observed_home is not None and exact_option_match(observed_home, value_str):
            self._keyboard.enter()
            return True

        # Phase A: First-letter jump from Home (always lands on FIRST matching prefix item
        # inside giant 600-1,000+ item alphabetical WinForms DropDownLists)
        stripped = value_str.strip()
        first_ch = stripped[0].lower() if stripped and stripped[0].isascii() and stripped[0].isalnum() else ""
        if first_ch:
            self._keyboard.press(first_ch)
            observed = self._read_current_value(bbox)
            if observed is not None and exact_option_match(observed, value_str):
                self._keyboard.enter()
                return True
            if observed and observed.strip().lower().startswith(first_ch):
                last_seen = observed
                stalls = 0
                for _ in range(min(max_steps, 250)):
                    self._keyboard.press("down")
                    observed = self._read_current_value(bbox)
                    if observed is not None and exact_option_match(observed, value_str):
                        self._keyboard.enter()
                        return True
                    if observed is None or observed == last_seen:
                        stalls += 1
                        if stalls >= 3:
                            break
                    else:
                        stalls = 0
                        # Left the target letter block in an alphabetical list
                        if not observed.strip().lower().startswith(first_ch):
                            break
                    last_seen = observed

            # Reset to Home before Phase B fallback scan
            self._keyboard.press("home")

        # Phase B: Optional PageDown seek + sequential Down scan
        if options:
            target_idx = self._find_option_index(options, value_str, strict=True)
            if target_idx is not None and target_idx > 12:
                # Jump near the target in coarse PageDown leaps (typically 8 rows/page)
                for _ in range(max(0, (target_idx - 8) // 8)):
                    self._keyboard.press("pagedown")
                    obs_pg = self._read_current_value(bbox)
                    if obs_pg is not None and exact_option_match(obs_pg, value_str):
                        self._keyboard.enter()
                        return True
                    if obs_pg is not None:
                        cur_idx = self._find_option_index(options, obs_pg, strict=True)
                        if cur_idx is not None and cur_idx >= target_idx:
                            # Overshot slightly — walk Up to exact index
                            for _ in range(min(30, cur_idx - target_idx + 4)):
                                self._keyboard.press("up")
                                obs_up = self._read_current_value(bbox)
                                if obs_up is not None and exact_option_match(obs_up, value_str):
                                    self._keyboard.enter()
                                    return True
                            break

        last_seen = None
        stalls = 0
        for step in range(max_steps):
            if step > 0:
                self._keyboard.press("down")
            observed = self._read_current_value(bbox)
            if observed is not None and exact_option_match(observed, value_str):
                self._keyboard.enter()
                return True
            if observed is None or observed == last_seen:
                stalls += 1
                if stalls >= 3:
                    break
            else:
                stalls = 0
            last_seen = observed
        try:
            self._keyboard.escape()
        except Exception:
            pass
        return False

    def selection_panel_open(self) -> bool | None:
        """Return a known-open panel state for selection recovery, if known."""
        return self._selection_panel_open if self._selection_closer is not None else None

    def _selection_complete(
        self, field_id: str | None, value: str, method: str, bbox: BBox | None,
    ) -> ControlOutcome:
        """Perform the control-specific close step before read-back verifies."""
        closed: bool | None = None
        if self._selection_closer is not None and bbox is not None:
            try:
                closed = self._selection_closer(bbox, value, field_id)
            except Exception as exc:
                logger.debug("selection close check failed for {}: {}", field_id, exc)
        self._selection_panel_open = closed is False
        logger.info(
            "[SELECT] field={} option={!r} option_clicked=YES panel_closed={}",
            field_id or "<unknown>", value,
            "NO" if closed is False else "YES" if closed is True else "UNKNOWN",
        )
        if closed is False:
            return ControlOutcome(ok=False, evidence=f"{method}; selection panel still open")
        return ControlOutcome(ok=True, evidence=f"{method}; panel_closed={closed is not False}")

    def toggle(self, bbox: BBox | None, value: str, field_id: str | None = None) -> ControlOutcome:
        if bbox is None:
            return ControlOutcome(ok=True, evidence="toggle skipped (no bbox)")
        x, y = bbox.center
        self._mouse.click(x, y)
        return ControlOutcome(ok=True, evidence=f"toggled {value!r} at ({x},{y})")

    def choose_date(
        self, bbox: BBox | None, value: str, date_format: str | None = None, field_id: str | None = None
    ) -> ControlOutcome:
        raw_val = str(value or "").strip()
        if not raw_val:
            return ControlOutcome(ok=True, evidence=f"date skipped (empty value) for {field_id!r}")

        from atlas.act.verify import date_tokens, dates_match

        current = self._read_current_value(bbox)
        if current and dates_match(current, raw_val):
            return ControlOutcome(ok=True, evidence=f"date already matches {raw_val!r}")

        date_str = self._normalize_date(raw_val, date_format)
        tokens = date_tokens(raw_val) or date_tokens(date_str)
        long_date_str = self._format_long_date(tokens) if tokens else date_str

        # Detect WinForms DateTimePicker displaying word-month format (e.g. "05 December 2026")
        is_word_month_dtp = bool(
            (date_format and "month" in date_format.lower())
            or (current and re.search(r"[a-zA-Z]{3,}", current))
        )

        # 1) Try UIA ValuePattern first (preferring matching display format).
        if is_word_month_dtp and self._try_set_value(bbox, long_date_str, field_id):
            return ControlOutcome(ok=True, evidence=f"set date via UIA ValuePattern {long_date_str!r}")
        if self._try_set_value(bbox, date_str, field_id):
            return ControlOutcome(ok=True, evidence=f"set date via UIA ValuePattern {date_str!r}")

        # 2) WinForms DateTimePicker direct segment entry:
        #    For days <= 28, direct DD -> Right -> MM -> Right -> YYYY;
        #    for days >= 29 (e.g. 29 Feb leap-day / 31st), Day=01 -> Year -> Month -> Day
        #    so a non-leap starting year never clamps 29 Feb to 28 Feb.
        if is_word_month_dtp and tokens is not None and bbox is not None:
            day, month, year = tokens
            # Click left segment (day) inside the DateTimePicker
            self._mouse.click(bbox.left + min(12, max(4, bbox.width // 10)), bbox.center[1])
            self._last_focused_bbox = bbox
            if day >= 29:
                self._keyboard.type_text("01")
                self._keyboard.press("right")
                self._keyboard.press("right")
                self._keyboard.type_text(f"{year:04d}")
                self._keyboard.press("left")
                self._keyboard.type_text(f"{month:02d}")
                self._keyboard.press("left")
                self._keyboard.type_text(f"{day:02d}")
            else:
                self._keyboard.type_text(f"{day:02d}")
                self._keyboard.press("right")
                self._keyboard.type_text(f"{month:02d}")
                self._keyboard.press("right")
                self._keyboard.type_text(f"{year:04d}")
            self._keyboard.enter()
            return ControlOutcome(ok=True, evidence=f"segment-entered date {long_date_str!r}")

        # 3) Standard date textbox fallback (DD/MM/YYYY + Enter).
        self._ensure_focus(bbox)
        self._keyboard.clear_field()
        if not getattr(self._typing, "fast_mode", False):
            time.sleep(0.1)
        self._keyboard.type_text(date_str)
        if not getattr(self._typing, "fast_mode", False):
            time.sleep(self._typing.dropdown_wait)
        self._keyboard.enter()
        return ControlOutcome(ok=True, evidence=f"typed date {date_str!r}")

    @staticmethod
    def _format_long_date(tokens: tuple[int, int, int]) -> str:
        months = (
            "", "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        )
        day, month, year = tokens
        m_name = months[month] if 1 <= month <= 12 else str(month)
        return f"{day:02d} {m_name} {year:04d}"

    def press_tab(self) -> ControlOutcome:
        self._keyboard.tab()
        return ControlOutcome(ok=True, evidence="tab")

    def press_enter(self) -> ControlOutcome:
        self._keyboard.enter()
        return ControlOutcome(ok=True, evidence="enter")

    def press_escape(self) -> ControlOutcome:
        self._keyboard.escape()
        return ControlOutcome(ok=True, evidence="escape")

    def scroll(self, direction: str, amount: int = 3) -> ControlOutcome:
        self._mouse.scroll(direction, amount)
        return ControlOutcome(ok=True, evidence=f"scrolled {direction} {amount}")

    def scroll_by_keys(self, direction: str, amount: int = 3) -> ControlOutcome:
        """Scroll a focused container with PageUp/PageDown keys.

        Useful when the mouse wheel is over a region that does not capture the
        wheel (nested scroll panes, web iframes). Pressing PageUp/PageDown
        scrolls whatever control currently has focus.
        """
        key = "pagedown" if direction == "down" else "pageup"
        presses = max(1, abs(amount))
        self._keyboard.press(key, presses)
        return ControlOutcome(ok=True, evidence=f"key-scrolled {direction} {presses}")

    def scroll_bar(self, direction: str, amount: int = 3) -> ControlOutcome:
        """Scroll by pressing End/Home keys toward the desired edge.

        A true scroll-bar drag requires knowing the bar's geometry; End/Home
        jump to the end of the active scroll region, which covers the same
        goal for the common long-form case.
        """
        key = "end" if direction == "down" else "home"
        self._keyboard.press(key)
        return ControlOutcome(ok=True, evidence=f"scroll-bar jump {direction} ({key})")

    def paste(self, value: str, field_id: str | None = None) -> ControlOutcome:
        self._paste_value(value)
        return ControlOutcome(ok=True, evidence=f"pasted {len(value)} chars")

    def upload_file(self, bbox: BBox | None, path: str, field_id: str | None = None) -> ControlOutcome:
        """Fill a file-upload control.

        Desktop file inputs (and their ``<input type=file>`` equivalents in
        Chromium/Electron) accept a file path once focused. Click the control
        then type the absolute path and confirm. Never raises.
        """
        if not path:
            return ControlOutcome(ok=False, evidence="no file path for upload")
        if bbox is not None:
            x, y = bbox.center
            self._mouse.click(x, y)
            time.sleep(self._typing.dropdown_wait)
        self._keyboard.clear_field()
        time.sleep(0.1)
        self._keyboard.type_text(path)
        time.sleep(self._typing.dropdown_wait)
        self._keyboard.enter()
        return ControlOutcome(ok=True, evidence=f"uploaded file {path!r}")

    # -- internal helpers ----------------------------------------------------

    def _try_set_value(self, bbox: BBox | None, value: str, field_id: str | None = None) -> bool:
        """Write ``value`` through the injected UIA ValuePattern setter.

        Returns True when the setter applied the value (no focus click, no
        clearing, no typing needed). Never raises - any failure means the
        caller should fall back to the click/clear/type path.
        """
        if self._value_setter is None or bbox is None:
            return False
        try:
            return self._value_setter(bbox, str(value))
        except Exception:
            return False

    def _read_current_value(self, bbox: BBox | None) -> str | None:
        if self._value_reader is None or bbox is None:
            return None
        try:
            return self._value_reader(bbox)
        except Exception:
            return None

    def _ensure_focus(self, bbox: BBox | None, force: bool = False) -> None:
        """Focus the field once before keyboard-dependent operations.

        Deduplicates back-to-back clicks on the exact same control bbox (e.g.
        a CLICK action immediately followed by TYPE) unless ``force=True``.
        """
        if bbox is None:
            return
        if not force and self._last_focused_bbox == bbox:
            return
        if self._mouse_keyboard_first:
            self._mouse.click(*bbox.center)
        else:
            self._mouse.click(bbox.left + 1, bbox.top + 1)
        self._last_focused_bbox = bbox
        if not getattr(self._typing, "fast_mode", False):
            time.sleep(0.12)

    def _paste_value(self, value: str) -> None:
        from atlas.act.clipboard import ClipboardEngine

        settle = 0.02 if getattr(self._typing, "fast_mode", False) else 0.1
        ClipboardEngine(driver=self._keyboard.driver, paste_settle=settle).paste_into_focused(value)
        if not getattr(self._typing, "fast_mode", False):
            time.sleep(0.15)

    @staticmethod
    def _find_option_index(options: list[str], value: str, strict: bool = False) -> int | None:
        target = value.strip().lower()
        normalized = re.sub(r"[^a-z0-9]", "", target)
        for i, option in enumerate(options):
            if option.strip().lower() == target:
                return i
        for i, option in enumerate(options):
            if exact_option_match(option, value):
                return i
        if strict:
            # Strict safety mode: never pick a substring/vague match for
            # sensitive dropdowns (caste, religion, education, height, etc.).
            return None
        best_i: int | None = None
        best_score: float = 0.0
        for i, option in enumerate(options):
            o = option.lower()
            if normalized and (normalized in o or o in normalized):
                score = min(len(normalized), len(o)) / max(len(normalized), len(o), 1)
                if score > best_score:
                    best_score, best_i = score, i
        return best_i

    @staticmethod
    def _normalize_date(value: str, date_format: str | None = None) -> str:
        value = value.strip()
        if not value:
            return value
        month_names = {
            "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
            "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
            "august": 8, "aug": 8, "september": 9, "sep": 9, "october": 10, "oct": 10,
            "november": 11, "nov": 11, "december": 12, "dec": 12,
        }
        m = re.match(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$", value)
        if m:
            a, b, year = int(m.group(1)), int(m.group(2)), m.group(3)
            if b > 12 and a <= 12:
                # e.g. 03/21/1996 (MM/DD) -> day=21, month=03
                day, month = b, a
            elif a > 12 and b <= 12:
                # e.g. 21/03/1996 (DD/MM) -> day=21, month=03
                day, month = a, b
            else:
                day, month = a, b
            return f"{day:02d}/{month:02d}/{year}"
        m = re.match(r"^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})$", value)
        if m:
            y_str, mo, d = m.groups()
            return f"{int(d):02d}/{int(mo):02d}/{y_str}"
        m = re.match(r"^(\d{1,2})\s+([a-zA-Z]+)\s+(\d{4})$", value)
        if m:
            d_str, month_name, y_str = m.groups()
            month_num = month_names.get(month_name.lower())
            if month_num:
                return f"{int(d_str):02d}/{month_num:02d}/{y_str}"
        if "/" in value and value.count("/") == 2:
            parts = value.split("/")
            if all(p.isdigit() for p in parts):
                return value
        return value


__all__ = [
    "ControlInterface",
    "ControlEngine",
    "ControlOutcome",
    "ValueSetter",
    "ValueReader",
    "VisualDropdownNavigator",
    "SENSITIVE_DROPDOWN_TOKENS",
    "normalize_option_text",
    "exact_option_match",
    "is_sensitive_dropdown",
]
