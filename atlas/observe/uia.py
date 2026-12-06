"""UI Automation (UIA) helpers.

Thin wrapper over pywinauto/comtypes UIAutomationCore used to (a) resolve the
control the user clicks as the ``StartControl`` anchor, and (b) enumerate the
form's editable controls and the source panel's labels so the agent does not
depend on the VLM for exact field geometry.

Every entry point is defensive: if the UIA provider is unavailable or a call
fails, the helpers degrade to ``None``/``[]`` so the rest of the pipeline keeps
working on vision-only data.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atlas.core.logging import logger, uia_logger
from atlas.vision.models import BBox, ElementType

#: UIA control types that represent editable form widgets.
EDITABLE_CONTROL_TYPES = {
    "Edit",
    "ComboBox",
    "CheckBox",
    "RadioButton",
    "Calendar",
    "List",
    "ListItem",
    "DataGrid",
    "DataItem",
    "Spinner",
    "Slider",
    "Tree",
    "TreeItem",
}

#: UIA control types that can host a scrollable region (a Pane, List, Document,
#: Custom control, Grid/Table, Tree or ScrollViewer). Only these are inspected
#: for a ScrollPattern / vertical scrollbar when discovering scroll containers;
#: leaf widgets (Edit, Button, Text) are never containers.
SCROLL_CONTAINER_TYPES = {
    "Pane",
    "List",
    "Document",
    "Custom",
    "Group",
    "Table",
    "DataGrid",
    "Tree",
    "Tab",
    "Window",
    "ScrollViewer",
    "ScrollBar",
}

#: WinForms / WPF / Win32 class-name fragments that mark a scrollable region.
_SCROLL_CLASS_HINTS = ("scroll", "vscroll", "scrollviewer", "listview", "datagrid")

#: A container smaller than this cannot be a meaningful scroll panel.
_MIN_SCROLL_CONTAINER_W = 40
_MIN_SCROLL_CONTAINER_H = 60

#: A container is "at the bottom" once this close to 100% vertical scroll.
_MAX_SCROLL_PERCENT = 99.5

#: Control types worth inspecting even when no editable widget is found; these
#: tell us the window is a real application form (vs a desktop shell).
INSPECTABLE_CONTROL_TYPES = EDITABLE_CONTROL_TYPES | {
    "Button",
    "SplitButton",
    "ScrollBar",
    "Pane",
    "Custom",
    "Table",
    "Document",
    "Group",
    "List",
    "ListItem",
    "Text",
    "Static",
}

#: UIA control types that carry static text (potential source-panel labels).
TEXT_CONTROL_TYPES = {"Text", "Static", "Document"}

#: UIA control types that carry a displayable value for read-back verification.
#: Deliberately narrower than EDITABLE_CONTROL_TYPES (which also includes list /
#: tree / grid containers) so a read-back never grabs popup list items.
_VALUE_CONTROL_TYPES = {"Edit", "ComboBox", "Calendar", "Spinner"}

#: Win32 / WinForms class-name fragments for native DateTimePicker controls.
#: WinForms exposes ``SysDateTimePick32`` with UIA ``control_type="Pane"``;
#: treating it as a value-bearing date picker prevents missing Date Of Birth.
_DTP_CLASS_HINTS = ("sysdatetimepick32", "datetimepicker")


def _is_win32_dtp(class_name: str | None) -> bool:
    cls = (class_name or "").lower()
    return any(hint in cls for hint in _DTP_CLASS_HINTS)


def _is_win32_combobox(class_name: str | None, control_type: str | None = None) -> bool:
    cls = (class_name or "").lower()
    return "combobox" in cls or (control_type or "") == "ComboBox"


def _send_message_w(hwnd: int, msg: int, wparam: int, lparam: Any) -> int:
    """64-bit-safe wrapper around ``user32.SendMessageW``."""
    import ctypes
    from ctypes import wintypes

    fn = ctypes.windll.user32.SendMessageW
    fn.restype = ctypes.c_ssize_t
    if isinstance(lparam, int):
        fn.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        return int(fn(wintypes.HWND(int(hwnd)), int(msg), int(wparam), int(lparam)))
    fn.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_void_p]
    return int(fn(wintypes.HWND(int(hwnd)), int(msg), int(wparam), ctypes.cast(lparam, ctypes.c_void_p)))


def _win32_combo_options(hwnd: int | None) -> list[str]:
    """Read every item of a native Win32/WinForms ComboBox via CB_GETLBTEXT."""
    if not hwnd:
        return []
    try:
        import ctypes

        CB_GETCOUNT = 0x0146
        CB_GETLBTEXT = 0x0148
        CB_GETLBTEXTLEN = 0x0149
        count = _send_message_w(int(hwnd), CB_GETCOUNT, 0, 0)
        if count <= 0 or count > 5000:
            return []
        items: list[str] = []
        for idx in range(count):
            length = _send_message_w(int(hwnd), CB_GETLBTEXTLEN, idx, 0)
            if length < 0 or length > 4096:
                continue
            buf = ctypes.create_unicode_buffer(length + 2)
            res = _send_message_w(int(hwnd), CB_GETLBTEXT, idx, buf)
            if res >= 0:
                items.append(buf.value)
        return items
    except Exception:
        return []


def _win32_combo_current_text(hwnd: int | None) -> str | None:
    """Read the currently selected item text of a Win32/WinForms ComboBox.

    Returns ``""`` when nothing is selected (``CB_GETCURSEL == -1``) so callers
    never confuse an empty dropdown with its field label, and ``None`` when
    ``hwnd`` is not a reachable Win32 ComboBox.
    """
    if not hwnd:
        return None
    try:
        import ctypes

        CB_GETCOUNT = 0x0146
        CB_GETCURSEL = 0x0147
        CB_GETLBTEXT = 0x0148
        CB_GETLBTEXTLEN = 0x0149
        count = _send_message_w(int(hwnd), CB_GETCOUNT, 0, 0)
        if count < 0:
            return None
        idx = _send_message_w(int(hwnd), CB_GETCURSEL, 0, 0)
        if idx < 0 or idx >= count:
            return ""
        length = _send_message_w(int(hwnd), CB_GETLBTEXTLEN, idx, 0)
        if length <= 0 or length > 4096:
            return ""
        buf = ctypes.create_unicode_buffer(length + 2)
        res = _send_message_w(int(hwnd), CB_GETLBTEXT, idx, buf)
        return buf.value if res >= 0 else ""
    except Exception:
        return None


def _win32_combo_select(hwnd: int | None, value: str) -> tuple[bool, list[str]]:
    """Select an exact normalized option on a Win32/WinForms ComboBox and fire
    ``CBN_SELCHANGE`` on its parent so WinForms cascading handlers run."""
    if not hwnd or not str(value or "").strip():
        return False, []
    options = _win32_combo_options(hwnd)
    if not options:
        return False, []
    try:
        from atlas.act.controls import exact_option_match

        match_idx: int | None = None
        for idx, opt in enumerate(options):
            if exact_option_match(opt, value):
                match_idx = idx
                break
        if match_idx is None:
            return False, options

        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        user32.GetDlgCtrlID.argtypes = [wintypes.HWND]
        user32.GetDlgCtrlID.restype = ctypes.c_int

        CB_SETCURSEL = 0x014E
        CB_GETCURSEL = 0x0147
        WM_COMMAND = 0x0111
        CBN_SELCHANGE = 1
        CBN_SELENDOK = 9

        _send_message_w(int(hwnd), CB_SETCURSEL, match_idx, 0)
        cur = _send_message_w(int(hwnd), CB_GETCURSEL, 0, 0)
        if cur != match_idx:
            return False, options

        parent = int(user32.GetParent(wintypes.HWND(int(hwnd))) or 0)
        ctrl_id = int(user32.GetDlgCtrlID(wintypes.HWND(int(hwnd)))) & 0xFFFF
        if parent:
            _send_message_w(parent, WM_COMMAND, (CBN_SELENDOK << 16) | ctrl_id, int(hwnd))
            _send_message_w(parent, WM_COMMAND, (CBN_SELCHANGE << 16) | ctrl_id, int(hwnd))
        return True, options
    except Exception as exc:
        logger.debug("win32 combo select failed (hwnd={}): {}", hwnd, exc)
        return False, options


def _win32_dtp_text(hwnd: int | None) -> str | None:
    """Read the formatted display date of a Win32 ``SysDateTimePick32`` control
    across processes via ``WM_GETTEXT``."""
    if not hwnd:
        return None
    try:
        import ctypes

        WM_GETTEXT = 0x000D
        buf = ctypes.create_unicode_buffer(256)
        nchars = _send_message_w(int(hwnd), WM_GETTEXT, 256, buf)
        if nchars > 0 and buf.value.strip():
            return buf.value.strip()
        return None
    except Exception:
        return None


def _win32_dtp_set_date(hwnd: int | None, day: int, month: int, year: int) -> bool:
    """Set a Win32/WinForms ``SysDateTimePick32`` (``dd MMMM yyyy``) directly
    via segment messages without stealing focus or opening MonthCalendar.

    Uses leap-year-safe ordering (Day=01 -> Year -> Month -> Day) so dates such
    as ``29 February 1992`` never get clamped when the prior year is non-leap.
    """
    if not hwnd:
        return False
    try:
        h = int(hwnd)
        WM_LBUTTONDOWN = 0x0201
        WM_LBUTTONUP = 0x0202
        WM_KEYDOWN = 0x0100
        WM_KEYUP = 0x0101
        WM_CHAR = 0x0102
        VK_RIGHT = 0x27
        VK_LEFT = 0x25

        # Click the leftmost (day) segment in client coordinates.
        lp = (10 << 16) | 10
        _send_message_w(h, WM_LBUTTONDOWN, 1, lp)
        _send_message_w(h, WM_LBUTTONUP, 0, lp)

        def _digits(s: str) -> None:
            for ch in s:
                vk = ord(ch)
                _send_message_w(h, WM_KEYDOWN, vk, 0)
                _send_message_w(h, WM_CHAR, vk, 0)
                _send_message_w(h, WM_KEYUP, vk, 0)

        def _vk(vk: int) -> None:
            _send_message_w(h, WM_KEYDOWN, vk, 0)
            _send_message_w(h, WM_KEYUP, vk, 0)

        _digits("01")
        _vk(VK_RIGHT)
        _vk(VK_RIGHT)
        _digits(f"{int(year):04d}")
        _vk(VK_LEFT)
        _digits(f"{int(month):02d}")
        _vk(VK_LEFT)
        _digits(f"{int(day):02d}")
        return True
    except Exception as exc:
        logger.debug("win32 dtp set date failed (hwnd={}): {}", hwnd, exc)
        return False


def _win32_button_click(hwnd: int | None) -> bool:
    """Click a native Win32/WinForms button via ``BM_CLICK`` (focus-safe)."""
    if not hwnd:
        return False
    try:
        import win32gui

        if not win32gui.IsWindow(int(hwnd)) or not win32gui.IsWindowEnabled(int(hwnd)):
            return False
        BM_CLICK = 0x00F5
        _send_message_w(int(hwnd), BM_CLICK, 0, 0)
        return True
    except Exception:
        return False


def _is_valid_win32_window(hwnd: int | None) -> bool:
    if not hwnd:
        return False
    try:
        import win32gui

        return bool(win32gui.IsWindow(int(hwnd)))
    except Exception:
        return False

#: UIA control types that are the drop-down popup of a combobox / listbox.
#: These host the ``SelectionItemPattern`` that lets the agent select an option
#: DIRECTLY - no focus click, no arrow keys, no Enter, no dropdown animation
#: wait (the phase-4 replacement for the 1.7-2.0 s per-field dropdown open
#: cost).
_SELECTION_ITEM_TYPES = {
    "ListItem",
    "ListBoxOption",
    "ComboBox",
    "List",
    "SelectionItem",
}

#: How long a freshly-read option list stays cached for a field before it is
#: re-read from the live tree.
#: Session-level TTL (seconds) for cached dropdown option lists. Static lists
#: (State, District, Religion, Cast, Height, Weight, Education, ...) stay warm
#: across records; cascading dependents call ``invalidate_options()`` on parent change.
_OPTION_CACHE_TTL = 600.0

#: UIA pattern names probed when resolving a direct selection target.
_SELECTION_PATTERNS = ("SelectionItem", "Selection", "ExpandCollapse")
#: UIA framework ids whose ComboBox ``name`` is the ADJACENT FIELD LABEL
#: ("Rashi", "Gender", ...) rather than the selected item, so the name can
#: never be trusted as a selected-item fallback for read-back verification.
_WEB_FRAMEWORK_HINTS = ("chrome", "chromium", "edge", "electron", "webview", "cef", "firefox", "safari")


def _is_web_framework(info) -> bool:
    """True when ``info`` comes from a browser/Electron-hosed runtime.

    Chromium/Electron combos expose an empty ValuePattern and put the field's
    label in ``name``; trusting that name as the selected value makes UIA read-
    back falsely return the label (verifying nothing and polluting evidence).
    """
    try:
        fw = (info.framework_id or "").lower()
    except Exception:
        fw = ""
    return any(hint in fw for hint in _WEB_FRAMEWORK_HINTS)


def _intersects(rect: BBox, box: BBox, margin: int = 0) -> bool:
    """True when two boxes overlap (optionally grown by ``margin`` px)."""
    return (
        rect.left <= box.right + margin
        and rect.right >= box.left - margin
        and rect.top <= box.bottom + margin
        and rect.bottom >= box.top - margin
    )


#: Mapping of UIA control type -> agent element type.
_CONTROL_TYPE_MAP: dict[str, ElementType] = {
    "Edit": ElementType.TEXTBOX,
    "ComboBox": ElementType.COMBOBOX,
    "CheckBox": ElementType.CHECKBOX,
    "RadioButton": ElementType.RADIO,
    "Calendar": ElementType.CALENDAR,
    "List": ElementType.LISTBOX,
    "ListItem": ElementType.LISTBOX,
    "DataGrid": ElementType.GRID,
    "DataItem": ElementType.GRID,
    "Spinner": ElementType.TEXTBOX,
    "Slider": ElementType.TEXTBOX,
    "Button": ElementType.BUTTON,
    "SplitButton": ElementType.BUTTON,
    "Text": ElementType.LABEL,
    "Static": ElementType.LABEL,
    "StatusBar": ElementType.STATUS_BAR,
    "ToolBar": ElementType.TOOLBAR,
    "Tab": ElementType.TAB,
    "TabItem": ElementType.TAB,
    "Tree": ElementType.TREE_VIEW,
    "TreeItem": ElementType.TREE_VIEW,
    "Menu": ElementType.MENU,
    "MenuItem": ElementType.MENU,
}


@dataclass
class UiaNode:
    """A UIA element flattened into plain data."""

    name: str = ""
    control_type: str = ""
    automation_id: str = ""
    class_name: str = ""
    handle: int | None = None
    rect: BBox | None = None  # absolute screen coordinates
    value: str | None = None
    enabled: bool = True
    visible: bool = True
    password: bool = False
    options: list[str] = field(default_factory=list)
    type_override: ElementType | None = None
    framework_id: str = ""
    is_keyboard_focusable: bool = False
    patterns: list[str] = field(default_factory=list)
    parent: dict[str, Any] | None = None
    children: list[dict[str, Any]] = field(default_factory=list)

    @property
    def editable(self) -> bool:
        return (self.control_type in EDITABLE_CONTROL_TYPES or _is_win32_dtp(self.class_name)) and self.enabled

    @property
    def element_type(self) -> ElementType:
        if self.type_override is not None:
            return self.type_override
        if _is_win32_dtp(self.class_name):
            return ElementType.DATE_PICKER
        if self.control_type == "Edit" and self.password:
            return ElementType.PASSWORD
        return _CONTROL_TYPE_MAP.get(self.control_type, ElementType.UNKNOWN)

    @property
    def center(self) -> tuple[int, int] | None:
        return self.rect.center if self.rect is not None else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "control_type": self.control_type,
            "automation_id": self.automation_id,
            "class_name": self.class_name,
            "handle": self.handle,
            "rect": self.rect.to_dict() if self.rect else None,
            "value": self.value,
            "enabled": self.enabled,
            "visible": self.visible,
            "password": self.password,
            "options": list(self.options),
            "type_override": self.type_override.value if self.type_override else None,
            "editable": self.editable,
            "element_type": self.element_type.value,
            "framework_id": self.framework_id,
            "is_keyboard_focusable": self.is_keyboard_focusable,
            "patterns": list(self.patterns),
            "parent": self.parent,
            "children": list(self.children),
        }


@dataclass
class ScrollContainer:
    """A vertically scrollable container discovered from the UIA tree.

    A split form has TWO of these (left source-data list, right entry form).
    Each is a real control that owns its own scrollbar / ScrollPattern and is
    scrolled *directly* - never by simulating wheel events over the window or
    the desktop. ``vertical_scroll_percent`` (0..100) is read from the live
    ScrollPattern and answers "is more content available?". The private
    ``_ref`` holds the live pywinauto element for runtime scrolling only.
    """

    name: str = ""
    control_type: str = ""
    automation_id: str = ""
    class_name: str = ""
    framework_id: str = ""
    handle: int | None = None
    rect: BBox | None = None
    has_scroll_pattern: bool = False
    vertical_scroll_percent: float | None = None
    vertical_view_size: float | None = None
    runtime_id: tuple[int, ...] = ()
    parent: dict[str, Any] | None = None
    dom_ref: str = ""
    _ref: Any = field(default=None, compare=False, repr=False)

    @property
    def at_max(self) -> bool:
        """True when the container is definitively scrolled to its bottom."""
        return self.vertical_scroll_percent is not None and self.vertical_scroll_percent >= _MAX_SCROLL_PERCENT

    @property
    def more_content(self) -> bool:
        """Whether more content likely exists below the fold.

        ``None`` percent (no ScrollPattern) means "unknown" and is treated as
        True so the scan keeps trying; ``False`` only when the container is
        definitively at its maximum scroll position.
        """
        return not self.at_max

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "control_type": self.control_type,
            "automation_id": self.automation_id,
            "class_name": self.class_name,
            "framework_id": self.framework_id,
            "handle": self.handle,
            "rect": self.rect.to_dict() if self.rect else None,
            "has_scroll_pattern": self.has_scroll_pattern,
            "vertical_scroll_percent": self.vertical_scroll_percent,
            "vertical_view_size": self.vertical_view_size,
            "runtime_id": list(self.runtime_id),
            "parent": self.parent,
            "dom_ref": self.dom_ref,
            "at_max": self.at_max,
            "more_content": self.more_content,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScrollContainer:
        rect = data.get("rect")
        box = None
        if isinstance(rect, dict):
            box = BBox.from_dict(rect)
        elif isinstance(rect, (list, tuple)) and len(rect) >= 4:
            box = BBox(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))
        return cls(
            name=data.get("name", ""),
            control_type=data.get("control_type", ""),
            automation_id=data.get("automation_id", ""),
            class_name=data.get("class_name", ""),
            framework_id=data.get("framework_id", ""),
            handle=data.get("handle"),
            rect=box,
            has_scroll_pattern=bool(data.get("has_scroll_pattern", False)),
            vertical_scroll_percent=data.get("vertical_scroll_percent"),
            vertical_view_size=data.get("vertical_view_size"),
            runtime_id=tuple(data.get("runtime_id") or ()),
            parent=data.get("parent"),
            dom_ref=data.get("dom_ref", "") or "",
        )


def _tree_rect(node: dict[str, Any]) -> BBox | None:
    """A node's rect from the recursive tree dict ``[left, top, right, bottom]``."""
    raw = node.get("rect")
    if not isinstance(raw, (list, tuple)) or len(raw) < 4:
        return None
    try:
        left, top, right, bottom = (int(v) for v in raw[:4])
    except (TypeError, ValueError):
        return None
    if right <= left or bottom <= top:
        return None
    return BBox(left, top, right - left, bottom - top)


def discover_overflow_containers(
    tree: dict[str, Any] | list[dict[str, Any]],
    client_rect: tuple[int, int, int, int] | None = None,
    min_width: int = _MIN_SCROLL_CONTAINER_W,
    min_height: int = _MIN_SCROLL_CONTAINER_H,
    overflow_margin: int = 10,
) -> list[ScrollContainer]:
    """Discover scrollable panels from content overflow alone.

    Chrome-hosted forms (the MPF app) expose NO ScrollPattern and NO ScrollBar
    nodes: the only evidence that a panel scrolls is that its child content
    extends below its clipped visible rect. This walks the recursive UIA tree
    (``_tree_dict`` / ``dump_tree`` format) and reports every container-ish node
    whose descendant content overflows its rect by a meaningful amount.

    The returned containers carry ``has_scroll_pattern=False`` and a ``None``
    scroll percent (unknown), so ``more_content`` stays True and the reveal pass
    keeps scrolling until a DOM/pattern scroll proves the bottom.
    """
    roots = tree if isinstance(tree, list) else [tree]

    def _overflow_bottom(node: dict[str, Any], box: BBox) -> int | None:
        """Deepest bottom of descendant content that overflows ``box``, or None."""
        deepest: int | None = None
        stack = list(node.get("children") or [])
        while stack:
            child = stack.pop()
            rect = _tree_rect(child)
            if rect is None:
                stack.extend(child.get("children") or [])
                continue
            # Only content that shares this panel's column counts; elements in
            # the sibling panel never do.
            if rect.right <= box.left or rect.left >= box.right:
                stack.extend(child.get("children") or [])
                continue
            if rect.bottom > box.bottom + overflow_margin:
                deepest = rect.bottom if deepest is None else max(deepest, rect.bottom)
            stack.extend(child.get("children") or [])
        return deepest

    # Chrome wraps every page in a chain of full-window Panes/Groups. A
    # candidate that covers ~90% of the window is a wrapper, never a panel.
    wrapper_area: int = 0
    if client_rect is not None:
        left, top, right, bottom = client_rect
        wrapper_area = max(0, right - left) * max(0, bottom - top)
    elif roots:
        root_box = _tree_rect(roots[0])
        wrapper_area = root_box.area if root_box is not None else 0

    result: list[ScrollContainer] = []
    for root in roots:
        stack: list[dict[str, Any]] = [root]
        while stack:
            node = stack.pop()
            box = _tree_rect(node)
            if box is not None:
                ctype = node.get("control_type") or ""
                inside = True
                if client_rect is not None:
                    left, top, right, bottom = client_rect
                    inside = box.right > left and box.left < right and box.bottom > top and box.top < bottom
                if (
                    ctype in SCROLL_CONTAINER_TYPES
                    and ctype != "Window"
                    and box.width >= min_width
                    and box.height >= min_height
                    and inside
                    and (wrapper_area <= 0 or box.area < 0.9 * wrapper_area)
                ):
                    overflow = _overflow_bottom(node, box)
                    if overflow is not None:
                        result.append(ScrollContainer(
                            name=node.get("name") or "",
                            control_type=ctype,
                            automation_id=node.get("automation_id") or "",
                            class_name=node.get("class_name") or "",
                            framework_id=node.get("framework_id") or "",
                            handle=node.get("handle"),
                            rect=box,
                            has_scroll_pattern=False,
                            vertical_scroll_percent=None,
                        ))
            children = node.get("children") or []
            stack.extend(reversed(children))

    # De-duplicate nested candidates in the SAME column: the tall content
    # wrapper inside a visible panel (its clip) is dropped - the clip is the
    # scroll target the loop reasons about. Sibling panels (the MPF left source
    # list and right entry form) never contain each other and both stay.
    kept: list[ScrollContainer] = []
    for candidate in result:
        if candidate.rect is None:
            continue
        nested = any(
            other is not candidate
            and other.rect is not None
            and other.rect.height < candidate.rect.height
            and candidate.rect.left >= other.rect.left
            and candidate.rect.right <= other.rect.right
            and candidate.rect.top >= other.rect.top
            and candidate.rect.bottom <= other.rect.bottom
            and min(candidate.rect.right, other.rect.right) - max(candidate.rect.left, other.rect.left)
            >= 0.5 * candidate.rect.width
            for other in result
        )
        if not nested:
            kept.append(candidate)
    return kept


class UiaBackend:
    """Lazily loaded, defensive facade over pywinauto's UIA bindings.

    A single process-wide instance is safe because all UIA work happens on the
    thread that constructs it (the main agent thread).
    """

    _instance: UiaBackend | None = None

    #: Scroll-container discovery results are stable across scrolls (a panel's
    #: clip rect does not change when content scrolls inside it), so the result
    #: is cached per ``(handle, client_rect)`` to stop every field-map rebuild
    #: from paying two full recursive walks. Window resizes change the client
    #: rect and therefore invalidate the cache via the key.
    _SCROLL_CONTAINER_CACHE_TTL = 3.0

    def __init__(self) -> None:
        self._available = False
        self._desktop = None
        self._window = None
        self._scroll_container_cache: dict[tuple[int, tuple[int, int, int, int] | None], tuple[float, list[ScrollContainer]]] = {}
        self._option_cache: dict[tuple[int, tuple[int, int, int, int]], tuple[float, list[str]]] = {}
        self._value_info_cache: dict[tuple[int, tuple[int, int, int, int]], Any] = {}
        self._bbox_node_cache: dict[tuple[int, tuple[int, int, int, int]], UiaNode] = {}
        self._button_cache: dict[int, list[UiaNode]] = {}
        self._last_win32_snapshot: dict[int, tuple[frozenset[int], list[UiaNode]]] = {}
        self.uia_scan_count: int = 0
        try:
            from pywinauto import Desktop
            from pywinauto.controls.uiawrapper import UIAElementInfo
            from pywinauto.uia_defines import IUIA

            self._desktop = Desktop(backend="uia")
            self._element_info = UIAElementInfo
            self._iuia = IUIA()
            self._available = True
        except Exception as exc:  # noqa: BLE001 - degrade gracefully
            logger.warning("UIA backend unavailable: {}", exc)

    @classmethod
    def instance(cls) -> UiaBackend:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @property
    def available(self) -> bool:
        return self._available

    # -- resolution ----------------------------------------------------------

    def element_at(self, x: int, y: int) -> UiaNode | None:
        """Resolve the UIA element under an absolute screen point."""
        if not self._available:
            return None
        try:
            info = self._element_info.from_point(x, y)
            return self._flatten(info)
        except Exception as exc:
            logger.debug("element_at({}, {}) failed: {}", x, y, exc)
            return None

    def focused(self) -> UiaNode | None:
        """Return the currently focused UIA element, if any."""
        if not self._available:
            return None
        try:
            return self._flatten(self._element_info(self._iuia.get_focused_element()))
        except Exception as exc:
            logger.debug("focused() failed: {}", exc)
            return None

    # -- enumeration ---------------------------------------------------------

    def descendants(self, handle: int) -> list[UiaNode]:
        """Return every UIA descendant of a window handle (read order)."""
        if not self._available:
            return []
        self.uia_scan_count = getattr(self, "uia_scan_count", 0) + 1
        window = self._window_for(handle)
        if window is None:
            return []
        try:
            wrappers = window.descendants()
        except Exception as exc:
            logger.debug("descendants({}) failed: {}", handle, exc)
            return []
        nodes = []
        bbox_cache = getattr(self, "_bbox_node_cache", None)
        if bbox_cache is None:
            bbox_cache = {}
            self._bbox_node_cache = bbox_cache
        val_cache = getattr(self, "_value_info_cache", None)
        if val_cache is None:
            val_cache = {}
            self._value_info_cache = val_cache
        btn_cache = getattr(self, "_button_cache", None)
        if btn_cache is None:
            btn_cache = {}
            self._button_cache = btn_cache
        btn_list: list[UiaNode] = []
        for k in [k for k in bbox_cache if k[0] == handle]:
            bbox_cache.pop(k, None)
        for k in [k for k in val_cache if k[0] == handle]:
            val_cache.pop(k, None)
        for wrapper in wrappers:
            try:
                info = wrapper.element_info
                node = self._flatten(info, include_details=False)
            except Exception:
                continue
            if node is not None:
                nodes.append(node)
                if node.rect is not None and node.rect.width > 0 and node.rect.height > 0:
                    if node.control_type in _VALUE_CONTROL_TYPES or _is_win32_dtp(node.class_name):
                        rkey = (handle, (node.rect.x, node.rect.y, node.rect.width, node.rect.height))
                        bbox_cache[rkey] = node
                        val_cache[rkey] = info
                    if node.control_type in {"Button", "SplitButton", "MenuItem"} and node.name and node.name.strip():
                        btn_list.append(node)
        btn_cache[handle] = btn_list
        # Snapshot visible child HWND set + nodes for fast Win32 scroll refreshes.
        try:
            snap_cache = getattr(self, "_last_win32_snapshot", None)
            if snap_cache is None:
                snap_cache = {}
                self._last_win32_snapshot = snap_cache
            vis_hwnds = self._visible_child_hwnd_set(handle)
            if vis_hwnds:
                snap_cache[handle] = (vis_hwnds, list(nodes))
        except Exception:
            pass
        uia_logger.debug("uia descendants({}) -> {} nodes", handle, len(nodes))
        return nodes

    @staticmethod
    def _visible_child_hwnd_set(handle: int) -> frozenset[int]:
        try:
            import win32gui

            if not win32gui.IsWindow(int(handle)):
                return frozenset()
            found: list[int] = []

            def _cb(child: int, _: Any) -> bool:
                try:
                    if win32gui.IsWindowVisible(child):
                        found.append(child)
                except Exception:
                    pass
                return True

            win32gui.EnumChildWindows(int(handle), _cb, None)
            return frozenset(found)
        except Exception:
            return frozenset()

    def refresh_win32_nodes(self, handle: int) -> list[UiaNode] | None:
        """Ultra-fast (~6 ms) live Win32 geometry/value/enabled refresh after scroll.

        Valid ONLY when the attached window is a native Win32/WinForms form whose
        exact set of visible child HWNDs is unchanged since the last full UIA
        ``descendants()`` walk. Refreshes every node's live screen ``rect``
        (``GetWindowRect``), ``enabled`` (``IsWindowEnabled``), ``value``
        (``WM_GETTEXT`` / ``CB_GETCURSEL``), and updates ``_bbox_node_cache`` /
        ``_button_cache``. Returns ``None`` whenever any modal/layout change
        occurred so callers fall back to a full UIA ``descendants()`` walk.
        """
        if not self._available:
            return None
        snap = getattr(self, "_last_win32_snapshot", {}).get(handle)
        if snap is None:
            return None
        prev_hwnds, prev_nodes = snap
        cur_hwnds = self._visible_child_hwnd_set(handle)
        if not cur_hwnds or cur_hwnds != prev_hwnds:
            return None
        try:
            import ctypes
            import win32gui

            WM_GETTEXT = 0x000D
            WM_GETTEXTLENGTH = 0x000E
            bbox_cache = getattr(self, "_bbox_node_cache", None)
            if bbox_cache is None:
                bbox_cache = {}
                self._bbox_node_cache = bbox_cache
            for k in [k for k in bbox_cache if k[0] == handle]:
                bbox_cache.pop(k, None)
            btn_list: list[UiaNode] = []
            refreshed: list[UiaNode] = []

            for n in prev_nodes:
                h = n.handle
                new_rect = n.rect
                new_enabled = n.enabled
                new_value = n.value
                new_options = n.options
                if h and win32gui.IsWindow(int(h)):
                    try:
                        l, t, r, b = win32gui.GetWindowRect(int(h))
                        new_rect = BBox(int(l), int(t), max(0, int(r - l)), max(0, int(b - t)))
                    except Exception:
                        pass
                    try:
                        new_enabled = bool(win32gui.IsWindowEnabled(int(h)))
                    except Exception:
                        pass
                    cls_low = (n.class_name or "").lower()
                    if _is_win32_dtp(cls_low):
                        new_value = _win32_dtp_text(h)
                    elif "combobox" in cls_low:
                        new_value = _win32_combo_current_text(h)
                        new_options = _win32_combo_options(h)
                    elif "richedit" in cls_low or ("edit" in cls_low):
                        tlen = _send_message_w(int(h), WM_GETTEXTLENGTH, 0, 0)
                        if 0 <= tlen <= 65536:
                            buf = ctypes.create_unicode_buffer(tlen + 2)
                            _send_message_w(int(h), WM_GETTEXT, tlen + 2, buf)
                            new_value = buf.value
                node = UiaNode(
                    name=n.name,
                    control_type=n.control_type,
                    automation_id=n.automation_id,
                    class_name=n.class_name,
                    handle=h,
                    rect=new_rect,
                    value=new_value,
                    enabled=new_enabled,
                    visible=n.visible,
                    password=n.password,
                    options=list(new_options),
                    type_override=n.type_override,
                    framework_id=n.framework_id,
                    is_keyboard_focusable=n.is_keyboard_focusable,
                    patterns=list(n.patterns),
                    parent=n.parent,
                    children=list(n.children),
                )
                refreshed.append(node)
                if node.rect is not None and node.rect.width > 0 and node.rect.height > 0:
                    if node.control_type in _VALUE_CONTROL_TYPES or _is_win32_dtp(node.class_name):
                        bbox_cache[(handle, (node.rect.x, node.rect.y, node.rect.width, node.rect.height))] = node
                    if node.control_type in {"Button", "SplitButton", "MenuItem"} and node.name and node.name.strip():
                        btn_list.append(node)
            btn_cache = getattr(self, "_button_cache", None)
            if btn_cache is not None:
                btn_cache[handle] = btn_list
            self._last_win32_snapshot[handle] = (cur_hwnds, refreshed)
            return refreshed
        except Exception as exc:
            logger.debug("refresh_win32_nodes({}) failed: {}", handle, exc)
            return None

    def editable_fields(self, handle: int, nodes: list[UiaNode] | None = None) -> list[UiaNode]:
        """Editable form widgets under ``handle``, in reading order.

        Uses pywinauto's flat ``descendants()`` walk first. If that returns
        zero editable controls, falls back to an explicit recursive traversal
        (Step 3) so controls nested inside Panes/Customs/Tables are still
        found. Never silently returns zero without trying the full tree.
        """
        if nodes is None:
            nodes = self.descendants(handle)
        editable = [n for n in nodes if n.editable and not (n.rect is not None and (n.rect.width <= 0 or n.rect.height <= 0))]
        if editable:
            return editable
        # Step 3: recursive traversal fallback - inspect every child element.
        logger.info("flat UIA walk found 0 editable controls; trying recursive traversal")
        recursive = self.inspectable_nodes(handle)
        recursive_editable = [
            n for n in recursive
            if n.editable and not (n.rect is not None and (n.rect.width <= 0 or n.rect.height <= 0))
        ]
        if recursive_editable:
            logger.info("recursive traversal found {} editable controls", len(recursive_editable))
        return recursive_editable

    # -- UIA root / attachment discovery (Chrome_WidgetWin_1, CEF, Electron) ---

    def uia_root(self, handle: int):
        """Resolve the UIA root element of ``handle`` straight from the HWND.

        ``UIAElementInfo(hwnd)`` performs ``IUIAutomation.ElementFromHandle`` -
        the same resolution ``Desktop.window(handle=...)`` uses, but reached
        directly so a wrapper with pid=0 or an unusual backend never blocks it.
        Returns a ``UIAElementInfo`` (or None when UIA is unavailable).
        """
        if not self._available:
            return None
        try:
            return self._element_info(handle)
        except Exception as exc:
            logger.debug("uia_root({}) failed: {}", handle, exc)
            return None

    def walk_descendants(self, handle: int) -> list[UiaNode]:
        """Recursively walk the full tree from the RAW root element of ``handle``.

        Bypasses ``Desktop.window(handle=...)`` entirely - the raw
        ``ElementFromHandle`` root is the UIA root from HWND. Chromium /
        Electron expose their accessibility tree lazily; walking
        ``children()`` (instead of pywinauto's flat ``descendants()``) forces
        every Pane/Custom/Group level to materialize, which is what keeps
        nested WebView content discoverable.
        """
        if not self._available:
            return []
        root = self.uia_root(handle)
        if root is None:
            return []
        nodes: list[UiaNode] = []

        def _walk(info, depth: int = 0) -> None:
            if depth > 64:
                return
            try:
                node = self._flatten(info)
            except Exception:
                node = None
            if node is not None:
                nodes.append(node)
            try:
                children = info.children()
            except Exception:
                children = []
            for child in children:
                try:
                    _walk(child, depth + 1)
                except Exception:
                    continue

        try:
            _walk(root)
        except Exception as exc:
            logger.debug("walk_descendants({}) failed: {}", handle, exc)
        uia_logger.debug("uia walk_descendants({}) -> {} nodes", handle, len(nodes))
        return nodes

    def child_hwnds(self, handle: int, visible_only: bool = True) -> list[int]:
        """Every descendant HWND of ``handle`` via EnumChildWindows."""
        import win32gui

        found: list[int] = []

        def _enum(child: int, _: Any) -> bool:
            try:
                if not visible_only or win32gui.IsWindowVisible(child):
                    found.append(child)
            except Exception:
                pass
            return True

        try:
            win32gui.EnumChildWindows(handle, _enum, None)
        except Exception as exc:
            logger.debug("child_hwnds({}) failed: {}", handle, exc)
        return found

    def _editable_with_rect(self, handle: int) -> list[UiaNode]:
        editable = self.editable_fields(handle)
        if not editable:
            editable = [n for n in self.walk_descendants(handle) if n.editable]
        return [
            n for n in editable
            if n.rect is not None and n.rect.width > 0 and n.rect.height > 0
        ]

    def probe_editable_roots(self, handle: int) -> list[dict[str, Any]]:
        """Probe ``handle`` first, then every descendant HWND, for editable
        controls (strategies C + D).

        Chromium apps (class ``Chrome_WidgetWin_1`` / ``Chrome_RenderWidgetHostHWND``)
        often keep the real form in a CHILD window; the title-matched top-level
        may itself expose nothing editable. Each probed HWND yields a dict with
        its editable controls (empty when none) so the caller can pick the real
        root without assuming the top-level window is the form container.
        """
        if not self._available:
            return []
        results: list[dict[str, Any]] = []

        def probe(h: int) -> dict[str, Any]:
            try:
                editable = self._editable_with_rect(h)
            except Exception as exc:
                logger.debug("probe hwnd {} failed: {}", h, exc)
                editable = []
            return {"hwnd": h, "editable": editable, "count": len(editable)}

        results.append(probe(handle))
        for child in self.child_hwnds(handle):
            results.append(probe(child))
        results.sort(key=lambda r: (0 if r["count"] else 1, r["hwnd"]))
        return results

    def best_editable_root(self, handle: int) -> dict[str, Any] | None:
        """Best (hwnd -> editable controls) among ``handle`` and its children."""
        for probe in self.probe_editable_roots(handle):
            if probe["count"] > 0:
                return probe
        return None

    def focused_element_and_chain(self) -> dict[str, Any]:
        """Focused UIA element + its ancestor chain (strategy E).

        Returns ``{focused, chain, hwnd_roots, pid, class_name, control_type,
        name, automation_id, framework_id}``. ``hwnd_roots`` lists every native
        window handle on the focused element's ancestry - the caller climbs
        these to find the real application/root container regardless of which
        window owns the title match.
        """
        if not self._available:
            return {}
        try:
            info = self._element_info(self._iuia.get_focused_element())
        except Exception as exc:
            logger.debug("focused_element_and_chain failed: {}", exc)
            return {}
        chain: list[UiaNode] = []
        hwnd_roots: list[int] = []
        cur = info
        for _ in range(48):
            try:
                node = self._flatten(cur)
            except Exception:
                node = None
            if node is not None:
                chain.append(node)
            try:
                hwnd = int(cur.handle or 0)
            except Exception:
                hwnd = 0
            if hwnd:
                hwnd_roots.append(hwnd)
            try:
                parent = cur.parent
            except Exception:
                parent = None
            if parent is None:
                break
            cur = parent
        focused = chain[0] if chain else None
        focus = focused.to_dict() if focused is not None else {}
        info = {
            "focused": focus,
            "chain": [n.to_dict() for n in chain],
            "hwnd_roots": hwnd_roots,
            "hwnd": hwnd_roots[0] if hwnd_roots else 0,
            "pid": 0,
            "class": focus.get("class_name", ""),
            "control_type": focus.get("control_type", ""),
            "name": focus.get("name", ""),
            "automation_id": focus.get("automation_id", ""),
            "framework_id": focus.get("framework_id", ""),
        }
        if hwnd_roots:
            # richest detail: walk up from focused's own hwnd to a top-level.
            info["pid"] = self._pid_for_hwnd(hwnd_roots[0])
        return info

    def _pid_for_hwnd(self, hwnd: int) -> int:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
        ]
        pid = wintypes.DWORD(0)
        try:
            user32.GetWindowThreadProcessId(wintypes.HWND(int(hwnd)), ctypes.byref(pid))
        except Exception:
            pass
        return int(pid.value)

    def control_counts(self, handle: int) -> dict[str, int]:
        """Editable / ComboBox / Button / Edit / Date control counts."""
        nodes = self.walk_descendants(handle)
        return {
            "controls": len(nodes),
            "editable_controls": len([n for n in nodes if n.editable]),
            "comboboxes": len([n for n in nodes if n.control_type == "ComboBox"]),
            "buttons": len([n for n in nodes if n.control_type in {"Button", "SplitButton"}]),
            "textboxes": len([n for n in nodes if n.control_type == "Edit"]),
            "calendars": len([n for n in nodes if n.control_type == "Calendar"]),
        }

    def text_nodes(self, handle: int, nodes: list[UiaNode] | None = None) -> list[UiaNode]:
        """Static text controls under ``handle`` (source-panel labels)."""
        if nodes is None:
            nodes = self.descendants(handle)
        result = []
        for n in nodes:
            if n.control_type not in TEXT_CONTROL_TYPES:
                continue
            if not n.name or not n.name.strip():
                continue
            if n.rect is None or n.rect.width <= 0 or n.rect.height <= 0:
                continue
            result.append(n)
        return result

    # -- read-back verification ------------------------------------------------

    def control_text(self, handle: int, bbox: BBox) -> str | None:
        """Read the current text/value of the control(s) under ``bbox`` from the
        UIA tree - no clicks, no focus change, works while occluded.

        Collects the display text of every value-bearing control whose rect
        intersects the box (a single field, or the whole day/month/year date
        triplet at once) and joins them. Falls back to the element resolved
        under the box's centre when the tree walk finds nothing. Returns None
        when nothing readable was found (empty field, unknown widget).
        """
        if not self._available or bbox is None:
            return None

        # O(1) fast path for cached native Win32/WinForms controls (eliminates
        # 100+ redundant full-tree COM walks per 38-field record).
        rkey = (handle, (bbox.x, bbox.y, bbox.width, bbox.height))
        cached_node = getattr(self, "_bbox_node_cache", {}).get(rkey)
        ctrl_h: int | None = None
        cls_low = ""
        if cached_node is not None and cached_node.handle and _is_valid_win32_window(cached_node.handle):
            ctrl_h = int(cached_node.handle)
            cls_low = (cached_node.class_name or "").lower()
        elif _is_valid_win32_window(handle):
            # Cache miss (e.g. immediately after focus recovery or scroll):
            # resolve the exact child control HWND at bbox.center in < 1 ms so
            # an open ComboBox popup never leaks unselected items via _collect_texts.
            try:
                import win32gui

                cx, cy = bbox.center
                hits: list[tuple[int, int, str]] = []

                def _hit_cb(c: int, _: Any) -> bool:
                    try:
                        if not win32gui.IsWindowVisible(c):
                            return True
                        cl = (win32gui.GetClassName(c) or "").lower()
                        if not (
                            "combobox" in cl
                            or ("edit" in cl and "richedit" not in cl)
                            or _is_win32_dtp(cl)
                        ):
                            return True
                        l, t, r, b = win32gui.GetWindowRect(c)
                        if l <= cx < r and t <= cy < b:
                            hits.append(((r - l) * (b - t), int(c), cl))
                    except Exception:
                        pass
                    return True

                win32gui.EnumChildWindows(int(handle), _hit_cb, None)
                if hits:
                    hits.sort(key=lambda item: item[0])
                    ctrl_h, cls_low = hits[0][1], hits[0][2]
            except Exception:
                pass
        if ctrl_h:
            if _is_win32_dtp(cls_low):
                return _win32_dtp_text(ctrl_h)
            if "combobox" in cls_low:
                cb_txt = _win32_combo_current_text(ctrl_h)
                if cb_txt is not None:
                    return cb_txt.strip() or None
            if "edit" in cls_low and "richedit" not in cls_low:
                edit_txt = _win32_dtp_text(ctrl_h)
                return edit_txt.strip() if edit_txt else None

        window = self._window_for(handle)
        if window is None:
            return None
        try:
            root = window.element_info
        except Exception as exc:
            logger.debug("control_text: no root info: {}", exc)
            return None
        texts: list[str] = []
        self._collect_texts(root, bbox, texts)
        joined = " ".join(t for t in texts if t).strip()
        if joined:
            return joined
        node = self._deepest_node_at(root, *bbox.center)
        if node is not None and (node.value or node.name):
            return (node.value or node.name).strip() or None
        return None

    def _collect_texts(
        self,
        info,
        bbox: BBox,
        out: list[str],
        seen: set[str] | None = None,
        depth: int = 0,
        visited: set[tuple[Any, ...]] | None = None,
    ) -> None:
        """Depth-first: append the display text of editable controls in ``bbox``.

        ``seen`` de-duplicates identical text so a ComboBox and its inner Edit
        (which often report the same selection) appear only once. Bounded by
        ``depth <= 24`` and ``visited`` runtime-id/handle tracking so cyclic
        Win32/UIA subtrees (e.g. open ComboLBox popups) never recurse infinitely.
        """
        if depth > 24 or len(out) >= 12:
            return
        if seen is None:
            seen = set()
        if visited is None:
            visited = set()
        try:
            rid = getattr(info, "runtime_id", None)
            key = ("rid", tuple(rid)) if rid else ("h", getattr(info, "handle", None), getattr(info, "control_type", None))
            if key[1] is not None:
                if key in visited:
                    return
                visited.add(key)
        except Exception:
            pass
        box: BBox | None = None
        try:
            rect = info.rectangle
            box = BBox(
                int(rect.left), int(rect.top),
                max(0, rect.right - rect.left), max(0, rect.bottom - rect.top),
            )
        except Exception:
            box = None
        if box is not None and box.width > 0 and box.height > 0 and _intersects(box, bbox, margin=2):
            try:
                ctype = info.control_type or ""
            except Exception:
                ctype = ""
            try:
                cname = info.class_name or ""
            except Exception:
                cname = ""
            if ctype in _VALUE_CONTROL_TYPES or _is_win32_dtp(cname):
                text = self._control_display_text(info)
                if text and text not in seen:
                    seen.add(text)
                    out.append(text)
        if len(out) >= 12 or depth >= 24:
            return
        try:
            children = info.children()
        except Exception:
            return
        for child in children:
            if len(out) >= 12:
                return
            try:
                self._collect_texts(child, bbox, out, seen, depth + 1, visited)
            except Exception:
                continue

    def _deepest_node_at(self, root, x: int, y: int) -> UiaNode | None:
        """Deepest value-bearing UIA element within ``root``'s subtree that
        contains the point.

        Window-scoped alternative to a desktop ``from_point`` hit test, so an
        occluding window on top of the target can never leak its text into a
        read-back. Only value-bearing controls with readable text qualify - a
        window title or label is never returned.
        """
        best: UiaNode | None = None
        try:
            children = root.children()
        except Exception:
            children = []
        for child in children:
            try:
                text = self._control_display_text(child).strip()
            except Exception:
                text = ""
            if not text:
                continue
            try:
                rect = child.rectangle
                bx = BBox(
                    int(rect.left), int(rect.top),
                    max(0, rect.right - rect.left), max(0, rect.bottom - rect.top),
                )
            except Exception:
                bx = None
            if bx is None or bx.width <= 0 or bx.height <= 0 or not bx.contains(x, y):
                continue
            try:
                ctype = child.control_type or ""
            except Exception:
                ctype = ""
            try:
                cname = child.class_name or ""
            except Exception:
                cname = ""
            if ctype in _VALUE_CONTROL_TYPES or _is_win32_dtp(cname):
                return self._flatten(child)
        return best

    @staticmethod
    def _control_display_text(info) -> str:
        """Display text of one UIA element.

        ValuePattern text is authoritative (it is the control's actual value).
        For native Win32/WinForms ``ComboBox`` and ``SysDateTimePick32`` controls
        whose UIA ValuePattern is absent or empty, reads the live Win32 control
        state directly via ``CB_GETCURSEL``/``CB_GETLBTEXT`` or ``GetWindowText``
        so unselected combos return ``""`` (never their field label) and date
        pickers return their formatted date string.
        """
        try:
            ctype = info.control_type or ""
        except Exception:
            ctype = ""
        try:
            cname = info.class_name or ""
        except Exception:
            cname = ""
        try:
            ctrl_hwnd = info.handle
        except Exception:
            ctrl_hwnd = None

        # Native WinForms DateTimePicker (SysDateTimePick32)
        if _is_win32_dtp(cname) and ctrl_hwnd:
            dtp_text = _win32_dtp_text(ctrl_hwnd)
            if dtp_text:
                return dtp_text

        # Native Win32/WinForms ComboBox: authoritative selection read-back
        if ctrl_hwnd and "combobox" in cname.lower():
            cb_text = _win32_combo_current_text(ctrl_hwnd)
            if cb_text is not None:
                return cb_text.strip()

        value = ""
        try:
            if hasattr(info, "value_pattern"):  # test doubles / fakes
                value = info.value_pattern().current_value() or ""
            else:
                raw = getattr(info, "element", None)
                if raw is not None:
                    from pywinauto.uia_defines import get_elem_interface

                    value = get_elem_interface(raw, "Value").CurrentValue or ""
        except Exception:
            value = ""
        text = value.strip()
        if text:
            return text
        try:
            name = (info.name or "").strip()
        except Exception:
            name = ""
        if not name:
            return ""
        if ctype in ("Edit", "Spinner"):
            return ""
        if ctype in ("ComboBox", "Calendar") and len(name.split()) == 1 and len(name) <= 32:
            if not _is_web_framework(info):
                return name
        return ""

    # -- write-back (ValuePattern.SetValue) ------------------------------------

    @staticmethod
    def _element_value_iface(info):
        """The live, typed ``IUIAutomationValuePattern`` of ``info``, or None.

        pywinauto 0.6.9 does NOT expose ``value_pattern()`` on
        ``UIAElementInfo`` (only ``UIAWrapper`` has it), so the old
        ``hasattr(info, "value_pattern")`` guards were dead code in production
        and UIA reads silently returned nothing. The real pattern is reached
        through ``get_elem_interface`` on the raw COM element - the same
        route ``UIAWrapper.iface_value`` uses.
        """
        try:
            raw = getattr(info, "element", None)
            if raw is None:
                return None
            from pywinauto.uia_defines import get_elem_interface

            return get_elem_interface(raw, "Value")
        except Exception:
            return None

    def _deepest_value_info(self, root, x: int, y: int, _depth: int = 0):
        """Deepest value-bearing raw ``element_info`` under ``root`` whose own
        rect contains the point, or None.

        Returns the live element_info (so its ValuePattern can be written),
        not a flattened UiaNode. Recurse into every child (like
        ``_collect_texts``) instead of pruning on ancestor rects: UIA
        container Groups can report stale/oversized rects that fail the
        contains test even though their descendant Edit genuinely holds the
        point, so pruning by the ancestors would miss the target.
        """
        if _depth > 64:
            return None
        best = None
        try:
            children = root.children()
        except Exception:
            return None
        for child in children:
            try:
                rect = child.rectangle
                bx = BBox(
                    int(rect.left), int(rect.top),
                    max(0, rect.right - rect.left), max(0, rect.bottom - rect.top),
                )
            except Exception:
                bx = None
            if bx is not None and bx.width > 0 and bx.height > 0 and bx.contains(x, y):
                try:
                    ctype = child.control_type or ""
                except Exception:
                    ctype = ""
                try:
                    cname = child.class_name or ""
                except Exception:
                    cname = ""
                if ctype in _VALUE_CONTROL_TYPES or _is_win32_dtp(cname):
                    best = child
            deeper = self._deepest_value_info(child, x, y, _depth + 1)
            if deeper is not None:
                best = deeper
        return best

    def invalidate_control_cache(self) -> None:
        """Drop cached live control references after scrolling or layout change."""
        cache = getattr(self, "_value_info_cache", None)
        if cache is not None:
            cache.clear()
        bcache = getattr(self, "_bbox_node_cache", None)
        if bcache is not None:
            bcache.clear()

    def set_control_value(self, handle: int, bbox: BBox, value: str) -> bool:
        """Write ``value`` straight into the control under ``bbox`` via UIA
        ``ValuePattern.SetValue`` (or direct Win32 segment messages for native
        ``SysDateTimePick32`` date pickers) - no focus theft, no clipboard.

        Reuses a cached control reference for ``(handle, bbox)`` while valid,
        and automatically refreshes if stale. Case-insensitively skips writes
        when the control already holds the expected value (MPF v7.3 auto-
        uppercases textboxes).
        """
        if not self._available or bbox is None:
            return False
        cache: dict = getattr(self, "_value_info_cache", None)
        if cache is None:
            cache = {}
            self._value_info_cache = cache
        cache_key = (handle, (bbox.x, bbox.y, bbox.width, bbox.height))

        def _try_win32_dtp(ctrl_hwnd: int | None, cls_name: str) -> bool | None:
            if not ctrl_hwnd or not _is_win32_dtp(cls_name) or not _is_valid_win32_window(ctrl_hwnd):
                return None
            try:
                from atlas.act.verify import date_tokens, dates_match

                cur = _win32_dtp_text(ctrl_hwnd)
                if cur and dates_match(cur, str(value)):
                    return True
                toks = date_tokens(str(value))
                if toks is None:
                    return False
                day, month, year = toks
                if not _win32_dtp_set_date(ctrl_hwnd, day, month, year):
                    return False
                after = _win32_dtp_text(ctrl_hwnd)
                return bool(after and dates_match(after, str(value)))
            except Exception as exc:
                logger.debug("set_control_value win32 dtp failed: {}", exc)
                return False

        # O(1) cached Win32 DateTimePicker & Edit fast paths
        cached_node = getattr(self, "_bbox_node_cache", {}).get(cache_key)
        if cached_node is not None and _is_win32_dtp(cached_node.class_name):
            dtp_res = _try_win32_dtp(cached_node.handle, cached_node.class_name)
            if dtp_res is not None:
                return dtp_res
        if (
            cached_node is not None
            and cached_node.handle
            and "edit" in (cached_node.class_name or "").lower()
            and "richedit" not in (cached_node.class_name or "").lower()
            and _is_valid_win32_window(cached_node.handle)
        ):
            try:
                import ctypes
                import win32con
                import win32gui

                eh = int(cached_node.handle)
                style = win32gui.GetWindowLong(eh, win32con.GWL_STYLE)
                is_readonly = bool(style & 0x0800)  # ES_READONLY
                if not win32gui.IsWindowEnabled(eh) or is_readonly:
                    return False
                cur = _win32_dtp_text(eh)
                if cur is not None and cur.strip().lower() == str(value).strip().lower():
                    return True
                WM_SETTEXT = 0x000C
                buf = ctypes.create_unicode_buffer(str(value))
                res = _send_message_w(eh, WM_SETTEXT, 0, buf)
                if res:
                    return True
            except Exception as exc:
                logger.debug("win32 edit WM_SETTEXT failed: {}", exc)

        def _write_with_info(info_obj: Any) -> bool | None:
            try:
                cls_name = getattr(info_obj, "class_name", "") or ""
                ctrl_hwnd = getattr(info_obj, "handle", None)
            except Exception:
                cls_name, ctrl_hwnd = "", None
            if _is_win32_dtp(cls_name) and ctrl_hwnd:
                dtp_out = _try_win32_dtp(ctrl_hwnd, cls_name)
                if dtp_out is not None:
                    return dtp_out
            iface = self._element_value_iface(info_obj)
            if iface is None:
                return None
            try:
                if iface.CurrentIsReadOnly:
                    return False
                current = None
                try:
                    current = iface.CurrentValue
                except Exception:
                    current = None
                if current is not None and str(current).strip().lower() == str(value).strip().lower():
                    return True
                iface.SetValue(str(value))
                return True
            except Exception as exc:
                logger.debug("set_control_value failed: {}", exc)
                return None

        # Fast path: reuse live cached element reference if still valid.
        cached_info = cache.get(cache_key)
        if cached_info is not None:
            outcome = _write_with_info(cached_info)
            if outcome is not None:
                return outcome
            cache.pop(cache_key, None)

        window = self._window_for(handle)
        if window is None:
            return False
        try:
            root = window.element_info
        except Exception as exc:
            logger.debug("set_control_value: no root info: {}", exc)
            return False
        info = self._deepest_value_info(root, *bbox.center)
        if info is None:
            return False
        outcome = _write_with_info(info)
        if outcome is True:
            cache[cache_key] = info
            return True
        return False

    # -- direct selection (SelectionItem / ExpandCollapse) ---------------------

    @staticmethod
    def _element_pattern_iface(info, pattern: str):
        """The live, typed UIA pattern interface of ``info``, or None.

        Reached through ``get_elem_interface`` on the raw COM element, the
        same route ``_element_value_iface`` uses for the Value pattern.
        """
        try:
            raw = getattr(info, "element", None)
            if raw is None:
                return None
            from pywinauto.uia_defines import get_elem_interface

            return get_elem_interface(raw, pattern)
        except Exception:
            return None

    def _deepest_selection_info(self, root, x: int, y: int, _depth: int = 0):
        """Deepest selection-capable raw ``element_info`` under ``root`` whose
        rect contains the point, or None.

        Like ``_deepest_value_info`` but for selectable items: recurses past
        stale/oversized ancestor rects and prefers the DEEPEST element that
        supports a SelectionItem / Selection / ExpandCollapse pattern so a
        value written to a mid-level control still lands on the live item.
        """
        if _depth > 64:
            return None
        best = None
        try:
            children = root.children()
        except Exception:
            return None
        for child in children:
            try:
                rect = child.rectangle
                bx = BBox(
                    int(rect.left), int(rect.top),
                    max(0, rect.right - rect.left), max(0, rect.bottom - rect.top),
                )
            except Exception:
                bx = None
            if bx is not None and bx.width > 0 and bx.height > 0 and bx.contains(x, y):
                if self._supports_selection(child):
                    best = child
            deeper = self._deepest_selection_info(child, x, y, _depth + 1)
            if deeper is not None:
                best = deeper
        return best

    @classmethod
    def _supports_selection(cls, info) -> bool:
        """True when ``info`` can host a direct selection.

        Short-circuits on the control type first (the leaf is a ListItem /
        ComboBox / List without extra COM calls); only falls through to
        probing patterns when the type is ambiguous.
        """
        try:
            ctype = (info.control_type or "").strip()
        except Exception:
            ctype = ""
        if ctype in _SELECTION_ITEM_TYPES:
            return True
        if not ctype or ctype == "Pane":
            try:
                element = getattr(info, "element", None)
                if element is not None:
                    from pywinauto.uia_defines import get_elem_interface

                    for pattern in _SELECTION_PATTERNS:
                        try:
                            get_elem_interface(element, pattern)
                            return True
                        except Exception:
                            continue
            except Exception:
                return False
        return False

    def _select_item_by_name(self, info, value: str) -> bool:
        """Select the option matching ``value`` under ``info`` (or ``info``
        itself when it is the item). Returns True when a selection fired."""
        value_str = str(value or "").strip().lower()
        if not value_str:
            return False
        # ``info`` itself is the match (e.g. the popup already selected on the
        # combo and the deepest element IS the ListItem).
        if self._item_matches(info, value_str):
            iface = self._element_pattern_iface(info, "SelectionItem")
            if iface is not None:
                try:
                    iface.Select()
                    return True
                except Exception:
                    pass
        try:
            children = info.children()
        except Exception:
            return False
        for child in children:
            if self._select_item_by_name(child, value_str):
                return True
        return False

    @staticmethod
    def _item_matches(info, value: str) -> bool:
        if not value:
            return False
        try:
            name = (info.name or "").strip()
        except Exception:
            name = ""
        if not name:
            return False
        try:
            ctype = (info.control_type or "").strip()
        except Exception:
            ctype = ""
        if ctype not in _SELECTION_ITEM_TYPES:
            return False
        normalized = re.sub(r"[^a-z0-9]", "", name.lower())
        target = re.sub(r"[^a-z0-9]", "", value)
        return name.lower() == value or (normalized and normalized == target)

    def _option_list(self, info, out: list[str], seen: set[str] | None = None) -> None:
        """Collect the option names of a selection host into ``out``."""
        if seen is None:
            seen = set()
        try:
            ctype = (info.control_type or "").strip()
        except Exception:
            ctype = ""
        if ctype in _SELECTION_ITEM_TYPES or ctype in {"List", "ListBox"}:
            # Hosts (ComboBox / List / ListBox) carry their own label, not an
            # option; only leaf items contribute names to the option list.
            if ctype not in {"ComboBox", "List", "ListBox"}:
                try:
                    name = (info.name or "").strip()
                except Exception:
                    name = ""
                if name and name not in seen:
                    seen.add(name)
                    out.append(name)
        try:
            children = info.children()
        except Exception:
            return
        for child in children:
            self._option_list(child, out, seen)

    def _option_key(self, handle: int, bbox: BBox) -> tuple[int, tuple[int, int, int, int]]:
        return (handle, (bbox.x, bbox.y, bbox.width, bbox.height))

    def cached_options(self, handle: int, bbox: BBox, ttl: float | None = None) -> list[str] | None:
        """Fresh cached option list for the field at ``bbox``, or None."""
        key = self._option_key(handle, bbox)
        entry = self._option_cache.get(key)
        if entry is None:
            return None
        ts, options = entry
        max_age = _OPTION_CACHE_TTL if ttl is None else float(ttl)
        if time.monotonic() - ts > max_age:
            return None
        return list(options)

    def remember_options(self, handle: int, bbox: BBox, options: list[str]) -> None:
        """Store the option list read for the field so later selections on the
        same field (and the field map builder) reuse it without re-opening."""
        self._option_cache[self._option_key(handle, bbox)] = (time.monotonic(), list(options))

    def invalidate_options(self, handle: int | None = None, bbox: BBox | None = None) -> None:
        """Invalidate cached dropdown options when parent values or form state change."""
        if handle is None:
            self._option_cache.clear()
            return
        if bbox is not None:
            self._option_cache.pop(self._option_key(handle, bbox), None)
            return
        for k in [k for k in self._option_cache if k[0] == handle]:
            self._option_cache.pop(k, None)

    def select_option(self, handle: int, bbox: BBox, value: str, declared: list[str] | None = None) -> bool:
        """Select ``value`` in the dropdown / listbox under ``bbox`` directly.

        Order tries:
        1. a cached option list for the field (no dropdown open at all) with a
           direct ``SelectionItemPattern.Select()`` on the live item,
        2. a live ``SelectionItemPattern.Select()`` on the item under the box,
        3. ``ExpandCollapsePattern.Expand()`` then match-and-select the item,
           reading + caching the option list while the dropdown is open.

        Returns True when the selection fired without keyboard interaction;
        False when UIA cannot select the value (callers fall back to the
        arrow/type path). Never raises.
        """
        if not self._available or bbox is None:
            return False
        value_str = str(value or "").strip()
        if not value_str:
            return False

        # O(1) cached Win32 ComboBox fast path (zero tree walk!)
        rkey = (handle, (bbox.x, bbox.y, bbox.width, bbox.height))
        cached_node = getattr(self, "_bbox_node_cache", {}).get(rkey)
        if (
            cached_node is not None
            and cached_node.handle
            and "combobox" in (cached_node.class_name or "").lower()
            and _is_valid_win32_window(cached_node.handle)
        ):
            ok, opts = _win32_combo_select(cached_node.handle, value_str)
            if opts:
                self.remember_options(handle, bbox, opts)
            if ok:
                return True
            if opts:
                logger.debug(
                    "win32 combo exact match absent for value={!r} ({} items)",
                    value_str,
                    len(opts),
                )
                return False

        window = self._window_for(handle)
        if window is None:
            return False
        try:
            root = window.element_info
        except Exception as exc:
            logger.debug("select_option: no root info: {}", exc)
            return False

        # 0) Native Win32/WinForms ComboBox fast path: reads full item list via
        #    CB_GETLBTEXT, selects exact normalized match via CB_SETCURSEL, and
        #    notifies parent via WM_COMMAND(CBN_SELCHANGE) so dependent combos
        #    (e.g. Sub Cast By Cast) populate immediately without opening popups.
        target = self._deepest_selection_info(root, *bbox.center) or root
        try:
            t_cls = (getattr(target, "class_name", "") or "").lower()
            t_hwnd = getattr(target, "handle", None)
        except Exception:
            t_cls, t_hwnd = "", None
        if t_hwnd and "combobox" in t_cls:
            ok, opts = _win32_combo_select(t_hwnd, value_str)
            if opts:
                self.remember_options(handle, bbox, opts)
            if ok:
                return True
            if opts:
                # Native combo had an authoritative item list and exact value was absent.
                logger.debug(
                    "win32 combo exact match absent for value={!r} ({} items)",
                    value_str,
                    len(opts),
                )
                return False

        # 1) Direct select the live item under the box (already-open list,
        #    native combos whose list is a sibling). Prefer the deepest
        #    selection-capable element under the point; fall back to the root
        #    of the whole window subtree when nothing specific is found so
        #    items hanging off a popup still match.
        if self._select_item_by_name(target, value_str):
            self._cache_from_target(handle, bbox, target)
            return True

        # 2) ExpandCollapse path: open the dropdown, match + select, then
        #    collapse so the popup never covers the next field.
        expanded = self._expand_select(handle, bbox, target, value_str)
        if expanded:
            return True

        # 3) Everything failed - let the keyboard arrow/type path take over.
        logger.debug(
            "uia direct select failed value={!r} (no matching item/pattern)",
            value_str,
        )
        return False

    def option_bbox(
        self, handle: int, field_bbox: BBox, value: str, timeout: float = 0.45,
    ) -> BBox | None:
        """Return the visible UIA rectangle for a currently-open option.

        This supports the old, reliable interaction: click the opened field,
        then click the option itself.  It intentionally does *not* expand the
        field or select through UIA; callers use a ``None`` result to fall
        back to the existing keyboard/direct-selection mechanisms.
        """
        if not self._available or field_bbox is None:
            return None
        # O(1) read-only fast path for native Win32/WinForms ComboBox:
        # 1) If CB_GETDROPPEDSTATE == 0 (popup closed), return None immediately.
        # 2) If popup IS open (ComboLBox visible), inspect ONLY the currently
        #    visible rows via GetComboBoxInfo + LB_GETTOPINDEX + LB_GETITEMHEIGHT
        #    (< 1 ms, zero COM tree walk, zero state mutation!).
        rkey = (handle, (field_bbox.x, field_bbox.y, field_bbox.width, field_bbox.height))
        cached_node = getattr(self, "_bbox_node_cache", {}).get(rkey)
        combo_h = 0
        if (
            cached_node is not None
            and cached_node.handle
            and "combobox" in (cached_node.class_name or "").lower()
            and _is_valid_win32_window(cached_node.handle)
        ):
            combo_h = int(cached_node.handle)
        elif handle and _is_valid_win32_window(handle):
            try:
                import win32gui

                cx, cy = field_bbox.center
                hits: list[int] = []

                def _find_cb(c: int, _: Any) -> bool:
                    try:
                        if "combobox" in (win32gui.GetClassName(c) or "").lower() and win32gui.IsWindowVisible(c):
                            l, t, r, b = win32gui.GetWindowRect(c)
                            if l <= cx < r and t <= cy < b:
                                hits.append(int(c))
                                return False
                    except Exception:
                        pass
                    return True

                win32gui.EnumChildWindows(int(handle), _find_cb, None)
                if hits:
                    combo_h = hits[0]
            except Exception:
                pass
        if combo_h:
            CB_GETDROPPEDSTATE = 0x0157
            if _send_message_w(combo_h, CB_GETDROPPEDSTATE, 0, 0) == 0:
                return None
            try:
                import ctypes
                import win32gui
                from atlas.act.controls import exact_option_match

                class _CBI(ctypes.Structure):
                    _fields_ = [
                        ("cbSize", ctypes.c_uint),
                        ("rcItem", ctypes.c_long * 4),
                        ("rcButton", ctypes.c_long * 4),
                        ("stateButton", ctypes.c_uint),
                        ("hwndCombo", ctypes.c_void_p),
                        ("hwndItem", ctypes.c_void_p),
                        ("hwndList", ctypes.c_void_p),
                    ]

                cbi = _CBI()
                cbi.cbSize = ctypes.sizeof(_CBI)
                if ctypes.windll.user32.GetComboBoxInfo(combo_h, ctypes.byref(cbi)):
                    lh = int(cbi.hwndList or 0)
                    if lh and win32gui.IsWindowVisible(lh):
                        _, _, cw, ch = win32gui.GetClientRect(lh)
                        cl, ct = win32gui.ClientToScreen(lh, (0, 0))
                        top_idx = int(_send_message_w(lh, 0x018E, 0, 0))  # LB_GETTOPINDEX
                        item_h = int(_send_message_w(lh, 0x01A1, 0, 0)) or 15  # LB_GETITEMHEIGHT
                        all_opts = _win32_combo_options(combo_h)
                        # Account for mixed DPI scaling (e.g. DPI-aware Python at 125%
                        # inspecting a 96-DPI WinForms ComboLBox where ch is physical
                        # pixels while LB_GETITEMHEIGHT reports 96-DPI logical pixels).
                        scale = 1.0
                        try:
                            win_dpi = int(ctypes.windll.user32.GetDpiForWindow(lh)) or 96
                            # Monitor physical DPI via MonitorFromWindow + GetDpiForMonitor
                            hmon = ctypes.windll.user32.MonitorFromWindow(lh, 2)
                            dx, dy = ctypes.c_uint(96), ctypes.c_uint(96)
                            if ctypes.windll.shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
                                mon_dpi = int(dy.value) or 96
                                if mon_dpi > 0 and win_dpi > 0:
                                    scale = mon_dpi / float(win_dpi)
                        except Exception:
                            scale = 1.0
                        phys_item_h = max(4.0, float(item_h) * scale)
                        vis_count = max(1, int(round(ch / phys_item_h)))
                        if all_opts:
                            vis_count = min(len(all_opts), vis_count)
                        row_h = ch / float(max(1, vis_count))
                        for off in range(vis_count):
                            idx = top_idx + off
                            if 0 <= idx < len(all_opts) and exact_option_match(all_opts[idx], value):
                                row_top = ct + int(round(off * row_h))
                                row_bot = min(ct + ch, ct + int(round((off + 1) * row_h)))
                                row_w = max(20, cw - 22)
                                return BBox(int(cl + 2), int(row_top), int(row_w), max(4, int(row_bot - row_top)))
                        # Popup is open and we inspected all visible rows: not visible yet.
                        return None
            except Exception:
                pass
        window = self._window_for(handle)
        if window is None:
            return None
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            try:
                match = self._find_option_info(window.element_info, value)
                rect = self._info_bbox(match) if match is not None else None
                # An option inside the collapsed control is not a popup item.
                # A usable item must be rendered outside the field rectangle.
                if rect is not None and rect.width > 0 and rect.height > 0 and not _intersects(rect, field_bbox):
                    return rect
            except Exception as exc:
                logger.debug("UIA option geometry read failed: {}", exc)
                return None
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.03)

    def close_selection_panel(
        self, handle: int, bbox: BBox, value: str, timeout: float = 0.45,
    ) -> bool | None:
        """Confirm that the opened option list is no longer rendered.

        ``False`` means the same visible option remains in a rendered popup;
        ``True`` means it disappeared after the physical option click.
        ``None`` means UIA could not expose that option, so no arbitrary
        keyboard close command is inferred.
        """
        if not self._available or bbox is None or not str(value or "").strip():
            return None
        # O(1) authoritative check for native Win32/WinForms ComboBox popup state.
        rkey = (handle, (bbox.x, bbox.y, bbox.width, bbox.height))
        cached_node = getattr(self, "_bbox_node_cache", {}).get(rkey)
        if (
            cached_node is not None
            and cached_node.handle
            and "combobox" in (cached_node.class_name or "").lower()
            and _is_valid_win32_window(cached_node.handle)
        ):
            CB_GETDROPPEDSTATE = 0x0157
            dropped = _send_message_w(int(cached_node.handle), CB_GETDROPPEDSTATE, 0, 0)
            return dropped == 0
        window = self._window_for(handle)
        if window is None:
            return None
        deadline = time.monotonic() + max(0.0, timeout)
        observed_open = False
        while True:
            try:
                match = self._find_option_info(window.element_info, value)
                rect = self._info_bbox(match) if match is not None else None
                open_now = (
                    rect is not None and rect.width > 0 and rect.height > 0
                    and not _intersects(rect, bbox)
                )
            except Exception:
                return None
            observed_open = observed_open or open_now
            if not open_now:
                # A physical click normally removes the option list on the
                # first poll.  No state mutation or guessed key is needed.
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.03)

    def _find_option_info(self, root, value: str, depth: int = 0):
        """Find a visible selection item by normalized display name."""
        if root is None or depth > 64:
            return None
        if self._item_matches(root, str(value or "").strip().lower()):
            return root
        try:
            children = root.children()
        except Exception:
            return None
        for child in children:
            found = self._find_option_info(child, value, depth + 1)
            if found is not None:
                return found
        return None

    @staticmethod
    def _info_bbox(info) -> BBox | None:
        if info is None:
            return None
        try:
            rect = info.rectangle
            box = BBox(int(rect.left), int(rect.top), int(rect.right - rect.left), int(rect.bottom - rect.top))
            return box if box.width > 0 and box.height > 0 else None
        except Exception:
            return None

    @staticmethod
    def _expanded_state(iface) -> bool | None:
        """Return UIA ExpandCollapse state as expanded/collapsed/unknown."""
        try:
            state = iface.CurrentExpandCollapseState
        except Exception:
            return None
        try:
            value = int(state)
        except Exception:
            name = str(state).lower()
            if "expanded" in name and "collapsed" not in name:
                return True
            if "collapsed" in name or "leaf" in name:
                return False
            return None
        if value in (1, 2):
            return True
        if value in (0, 3):
            return False
        return None

    def _cache_from_target(self, handle: int, bbox: BBox, target) -> None:
        """Best-effort: cache the option list reachable from ``target``."""
        try:
            options: list[str] = []
            self._option_list(target, options)
            if options:
                self.remember_options(handle, bbox, options)
        except Exception:
            pass

    def _expand_select(self, handle: int, bbox: BBox, info, value: str) -> bool:
        """ExpandCollapsePattern.Expand() -> select -> Collapse()."""
        iface = self._element_pattern_iface(info, "ExpandCollapse")
        if iface is None:
            return False
        try:
            iface.Expand()
        except Exception as exc:
            logger.debug("uiExpand failed: {}", exc)
            return False
        try:
            # Let the popup materialize before matching (no-op when the tree
            # already had the items - matching is done once above).
            time.sleep(0.15)
            if self._select_item_by_name(info, value):
                self._cache_from_target(handle, bbox, info)
                return True
            return False
        finally:
            try:
                iface.Collapse()
            except Exception:
                pass

    def find_button_rect(self, handle: int, labels: tuple[str, ...]) -> BBox | None:
        """Read-only lookup of a visible enabled button's live screen BBox (< 2 ms).

        Never invokes or mutates the button — returns its screen rectangle so
        Mouse+Keyboard-First mode can move the mouse and issue a real click.
        """
        if not self._available:
            return None
        wanted = {lbl.strip().lower() for lbl in labels if lbl and lbl.strip()}
        if not wanted:
            return None
        try:
            import win32gui

            if win32gui.IsWindow(int(handle)):
                found: list[BBox] = []
                seen_buttons = 0

                def _cb(child: int, _extra: Any) -> bool:
                    nonlocal seen_buttons
                    try:
                        cls = (win32gui.GetClassName(child) or "").lower()
                        if "button" not in cls:
                            return True
                        seen_buttons += 1
                        if not win32gui.IsWindowVisible(child) or not win32gui.IsWindowEnabled(child):
                            return True
                        txt = (_win32_dtp_text(child) or win32gui.GetWindowText(child) or "").replace("&", "").strip().lower()
                        if txt in wanted:
                            l, t, r, b = win32gui.GetWindowRect(child)
                            if r > l and b > t:
                                found.append(BBox(int(l), int(t), int(r - l), int(b - t)))
                                return False
                    except Exception:
                        pass
                    return True

                try:
                    win32gui.EnumChildWindows(int(handle), _cb, None)
                except Exception:
                    pass
                if found:
                    return found[0]
                if seen_buttons > 0:
                    return None
        except Exception:
            pass
        try:
            for btn in self.buttons(handle):
                name = (btn.name or "").replace("&", "").strip().lower()
                if name in wanted and btn.enabled and btn.rect is not None:
                    return btn.rect
        except Exception:
            pass
        return None

    def open_combo_popup_rect(self, handle: int, bbox: BBox) -> BBox | None:
        """Read-only screen BBox of an open Win32 ComboLBox popup for the combo at ``bbox``."""
        if not self._available or bbox is None:
            return None
        try:
            import ctypes
            import win32gui

            cx, cy = bbox.center
            hits: list[int] = []

            def _cb(c: int, _: Any) -> bool:
                try:
                    if "combobox" in (win32gui.GetClassName(c) or "").lower() and win32gui.IsWindowVisible(c):
                        l, t, r, b = win32gui.GetWindowRect(c)
                        if l <= cx < r and t <= cy < b:
                            hits.append(int(c))
                            return False
                except Exception:
                    pass
                return True

            win32gui.EnumChildWindows(int(handle), _cb, None)
            combo_h = hits[0] if hits else 0
            if not combo_h:
                return None

            class _COMBOBOXINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", ctypes.c_uint),
                    ("rcItem", ctypes.c_long * 4),
                    ("rcButton", ctypes.c_long * 4),
                    ("stateButton", ctypes.c_uint),
                    ("hwndCombo", ctypes.c_void_p),
                    ("hwndItem", ctypes.c_void_p),
                    ("hwndList", ctypes.c_void_p),
                ]

            cbi = _COMBOBOXINFO()
            cbi.cbSize = ctypes.sizeof(_COMBOBOXINFO)
            if not ctypes.windll.user32.GetComboBoxInfo(combo_h, ctypes.byref(cbi)):
                return None
            lh = int(cbi.hwndList or 0)
            if lh and win32gui.IsWindowVisible(lh):
                l, t, r, b = win32gui.GetWindowRect(lh)
                if r > l and b > t:
                    return BBox(int(l), int(t), int(r - l), int(b - t))
        except Exception:
            pass
        return None

    def invoke_button(self, handle: int, labels: tuple[str, ...]) -> bool:
        """Click/invoke a matching button under ``handle`` via UIA/Win32 ``BM_CLICK``.

        Checks native Win32 child button HWNDs via ``EnumChildWindows`` first
        (< 2 ms, zero full UIA tree walk!) so delayed modals (e.g. ``Yes``,
        ``Load Another Form``) are detected and clicked immediately without
        racing a 3-second UIA scan; falls back to UIA ``buttons()`` for
        windowless/WPF/Chromium controls.
        """
        if not self._available:
            return False
        wanted = {lbl.strip().lower() for lbl in labels if lbl and lbl.strip()}
        if not wanted:
            return False
        # Fast Win32 child-HWND path (< 2 ms)
        try:
            import win32gui

            if win32gui.IsWindow(int(handle)):
                matched_hwnd: list[int] = []
                seen_win32_buttons = 0

                def _cb(child: int, _extra: Any) -> bool:
                    nonlocal seen_win32_buttons
                    try:
                        cls = (win32gui.GetClassName(child) or "").lower()
                        if "button" not in cls:
                            return True
                        seen_win32_buttons += 1
                        if not win32gui.IsWindowVisible(child) or not win32gui.IsWindowEnabled(child):
                            return True
                        txt = (_win32_dtp_text(child) or win32gui.GetWindowText(child) or "").replace("&", "").strip().lower()
                        if txt in wanted:
                            matched_hwnd.append(child)
                            return False
                    except Exception:
                        pass
                    return True

                try:
                    win32gui.EnumChildWindows(int(handle), _cb, None)
                except Exception:
                    pass
                if matched_hwnd and _win32_button_click(matched_hwnd[0]):
                    return True
                if seen_win32_buttons > 0:
                    # Native Win32/WinForms window with real button HWNDs: if the
                    # target button isn't visible yet, return immediately (< 2 ms)
                    # so callers can poll cleanly without a 3s COM descendants walk.
                    return False
        except Exception:
            pass
        try:
            for btn in self.buttons(handle):
                name = (btn.name or "").replace("&", "").strip().lower()
                if name in wanted and btn.enabled:
                    if btn.handle and _win32_button_click(btn.handle):
                        return True
        except Exception as exc:
            logger.debug("invoke_button({}) failed: {}", handle, exc)
        return False

    def invoke_button_at(self, handle: int, bbox: BBox) -> bool:
        """Invoke a cached native Win32 button under ``bbox`` via ``BM_CLICK``.

        Checks only the button cache populated by ``descendants()`` so clicking
        normal form fields (Edit/ComboBox/DateTimePicker) incurs zero UIA scans.
        """
        if not self._available or bbox is None:
            return False
        cached_buttons = getattr(self, "_button_cache", {}).get(handle) or []
        for btn in cached_buttons:
            if btn.rect is not None and btn.enabled and _intersects(btn.rect, bbox, margin=4):
                if btn.handle and _win32_button_click(btn.handle):
                    return True
        return False

    def visible_text_blob(self, handle: int) -> str:
        """Lowercased concatenation of visible static text / button names under ``handle``."""
        if not self._available:
            return ""
        # Fast Win32 child-HWND text scan (< 2 ms vs 3,000 ms COM descendants walk)
        try:
            import win32gui

            if win32gui.IsWindow(int(handle)):
                win_parts: list[str] = []

                def _txt_cb(child: int, _extra: Any) -> bool:
                    try:
                        if not win32gui.IsWindowVisible(child):
                            return True
                        cls = (win32gui.GetClassName(child) or "").lower()
                        if any(tok in cls for tok in ("static", "button", "label")):
                            txt = (_win32_dtp_text(child) or win32gui.GetWindowText(child) or "").strip()
                            if txt:
                                win_parts.append(txt)
                    except Exception:
                        pass
                    return True

                try:
                    win32gui.EnumChildWindows(int(handle), _txt_cb, None)
                except Exception:
                    pass
                if win_parts:
                    return " ".join(win_parts).lower()
        except Exception:
            pass
        try:
            nodes = self.descendants(handle)
            parts: list[str] = []
            for n in nodes:
                if n.control_type in {"Text", "Static", "Button", "Window", "Pane"} and n.name:
                    if n.rect is None or (n.rect.width > 0 and n.rect.height > 0):
                        parts.append(n.name.strip())
            return " ".join(parts).lower()
        except Exception:
            return ""

    def buttons(self, handle: int, nodes: list[UiaNode] | None = None) -> list[UiaNode]:
        """Button-like controls under ``handle``."""
        if nodes is None:
            nodes = self.descendants(handle)
        result = []
        for n in nodes:
            if n.control_type not in {"Button", "SplitButton", "MenuItem"}:
                continue
            if not n.name or not n.name.strip():
                continue
            if n.rect is None or n.rect.width <= 0 or n.rect.height <= 0:
                continue
            result.append(n)
        return result

    # -- geometry ------------------------------------------------------------

    @staticmethod
    def client_origin(handle: int) -> tuple[int, int]:
        """Absolute screen (x, y) of the window's client-area origin."""
        import win32gui

        try:
            return win32gui.ClientToScreen(handle, (0, 0))
        except Exception:
            return (0, 0)

    @staticmethod
    def client_size(handle: int) -> tuple[int, int]:
        """(width, height) of the window's client area."""
        import win32gui

        try:
            rect = win32gui.GetClientRect(handle)
            return (rect[2], rect[3])
        except Exception:
            return (0, 0)

    def scroll_into_view(self, node: UiaNode) -> UiaNode:
        """Best-effort ScrollItemPattern.ScrollIntoView + refreshed rect.
        
        Checks pattern availability before calling. Falls back to mouse wheel
        scrolling if UIA pattern is unavailable.
        """
        if not self._available:
            return node

        # Try UIA ScrollItemPattern first
        try:
            from comtypes.gen import UIAutomationClient

            info = self._element_info.from_point(*node.center)
            if info is not None:
                # Check if pattern is supported before calling
                pattern = info.element.GetCurrentPattern(UIAutomationClient.UIA_ScrollItemPatternId)
                if pattern is not None:
                    pattern.ScrollIntoView()
                    time.sleep(0.3)  # Wait for scroll to complete
                    refreshed = self.element_at(*node.center)
                    if refreshed is not None and refreshed.rect is not None:
                        return refreshed
        except Exception:
            pass  # Pattern not supported

        # Fallback: mouse wheel scroll using SendInput
        try:
            import win32api
            import win32con
            center_x, center_y = node.center if node.center else (0, 0)
            # Scroll down 3 times using win32api.mouse_event
            # Use MOUSEEVENTF_WHEEL (0x0800) with negative delta for scroll down
            for _ in range(3):
                win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, -600)
                time.sleep(0.1)
            # Refresh position
            refreshed = self.element_at(center_x, center_y)
            if refreshed is not None:
                return refreshed
        except Exception as exc:
            logger.debug("mouse wheel scroll failed: {}", exc)

        return node

    # -- scroll containers -----------------------------------------------------
    # The outer window never scrolls; only internal panels do. These helpers
    # discover the real scrollable containers from the UIA tree and scroll each
    # one *directly* via its own ScrollPattern — never by emitting wheel events
    # over the window/desktop at random positions.

    def scroll_containers(
        self,
        handle: int,
        client_rect: tuple[int, int, int, int] | None = None,
    ) -> list[ScrollContainer]:
        """Recursively discover every vertically scrollable container.

        A control is registered as a scroll container when it is a container-ish
        type (Pane/List/Document/Custom/Grid/Tree/...) AND (a) it supports the
        UIA ScrollPattern, (b) it has a vertical ScrollBar child, or (c) its
        class name hints at a scroll region. Only controls big enough to be a
        panel, inside the client area, are kept. Returns them in tree order.
        """
        if not self._available:
            return []
        window = self._window_for(handle)
        if window is None:
            return []
        found: list[ScrollContainer] = []

        cache_key = (handle, client_rect)
        cached = self._scroll_container_cache.get(cache_key)
        if cached is not None:
            stamp, value = cached
            if time.time() - stamp < self._SCROLL_CONTAINER_CACHE_TTL:
                uia_logger.debug("scroll containers({}) -> {} cached", handle, len(value))
                return value

        def _walk(info) -> None:
            try:
                container = self._scroll_container_for(info, client_rect)
            except Exception as exc:
                logger.debug("scroll container inspect failed: {}", exc)
                container = None
            if container is not None:
                found.append(container)
            try:
                children = info.children()
            except Exception:
                children = []
            for child in children:
                try:
                    _walk(child)
                except Exception:
                    continue

        try:
            _walk(window.element_info)
        except Exception as exc:
            logger.debug("scroll container discovery failed: {}", exc)

        # Chrome-hosted content (the MPF web app) exposes no ScrollPattern and
        # no ScrollBar, so the walk above finds nothing. Only pay the expensive
        # full ``dump_tree`` walk when native ScrollPattern/ScrollBar discovery
        # found fewer than 2 real scrollable containers.
        pattern_backed = sum(1 for c in found if c.has_scroll_pattern)
        if pattern_backed < 2:
            try:
                tree = self.dump_tree(handle)
                if isinstance(tree, dict) and "error" not in tree:
                    overflow = discover_overflow_containers(tree, client_rect)
                    found = self._merge_containers(found, overflow)
            except Exception as exc:
                logger.debug("overflow container discovery failed: {}", exc)
        self._scroll_container_cache[cache_key] = (time.time(), found)
        if len(self._scroll_container_cache) > 16:
            oldest = min(self._scroll_container_cache, key=lambda k: self._scroll_container_cache[k][0])
            self._scroll_container_cache.pop(oldest, None)
        uia_logger.debug("scroll containers({}) -> {} found", handle, len(found))
        return found

    @staticmethod
    def _merge_containers(
        existing: list[ScrollContainer], extra: list[ScrollContainer]
    ) -> list[ScrollContainer]:
        """Merge overflow-discovered containers without duplicating known ones.

        Two containers describe the same region when their rects coincide (the
        pattern/scrollbar-backed discovery is more authoritative, so it wins).
        """
        merged = list(existing)

        def _same_region(a: ScrollContainer, b: ScrollContainer) -> bool:
            if a.rect is None or b.rect is None:
                return False
            return (
                a.rect.left == b.rect.left
                and a.rect.top == b.rect.top
                and a.rect.right == b.rect.right
                and a.rect.bottom == b.rect.bottom
            )

        for candidate in extra:
            if candidate.rect is None:
                continue
            if any(_same_region(candidate, known) for known in merged):
                continue
            merged.append(candidate)
        return merged

    def _scroll_container_for(
        self,
        info,
        client_rect: tuple[int, int, int, int] | None,
    ) -> ScrollContainer | None:
        """Build a ScrollContainer for a UIA element if it can scroll vertically."""
        # Fast pre-filter before calling _flatten(): skips ~95% of leaf widgets
        # (Text, Button, ComboBox, Static, ScrollBar) without extra COM queries.
        try:
            ctype = info.control_type or ""
        except Exception:
            ctype = ""
        if ctype in {"Text", "Static", "Button", "SplitButton", "ComboBox", "CheckBox", "RadioButton", "ScrollBar", "Image", "MenuItem", "TitleBar"}:
            return None
        try:
            r = info.rectangle
            box = BBox(int(r.left), int(r.top), max(0, int(r.right - r.left)), max(0, int(r.bottom - r.top)))
        except Exception:
            return None
        if box.width < _MIN_SCROLL_CONTAINER_W or box.height < _MIN_SCROLL_CONTAINER_H:
            return None
        if client_rect is not None:
            left, top, right, bottom = client_rect
            if box.right <= left or box.left >= right or box.bottom <= top or box.top >= bottom:
                return None
        pattern = self._scroll_pattern(info)
        has_scrollbar = self._has_vertical_scrollbar(info) if pattern is None else False
        try:
            cname = info.class_name or ""
        except Exception:
            cname = ""
        class_hint = any(h in cname.lower() for h in _SCROLL_CLASS_HINTS)
        if pattern is None and not has_scrollbar and not class_hint:
            return None
        node = self._flatten(info, include_details=False)
        if node is None or node.rect is None:
            return None
        percent, view = self._scroll_percent(info)
        runtime_id = ()
        try:
            runtime_id = tuple(info.element.CurrentRuntimeId or ())
        except Exception:
            runtime_id = ()
        return ScrollContainer(
            name=node.name,
            control_type=node.control_type,
            automation_id=node.automation_id,
            class_name=node.class_name,
            framework_id=node.framework_id,
            handle=node.handle,
            rect=box,
            has_scroll_pattern=pattern is not None,
            vertical_scroll_percent=percent,
            vertical_view_size=view,
            runtime_id=runtime_id,
            parent=node.parent,
            _ref=info,
        )

    def container_state(self, container: ScrollContainer, handle: int | None = None) -> ScrollContainer:
        """Refresh a container's scroll position (percent / view size) from the
        live element, returning the same (mutated) container."""
        info = self._container_info(container, handle)
        if info is None:
            return container
        percent, view = self._scroll_percent(info)
        container.vertical_scroll_percent = percent
        container.vertical_view_size = view
        return container

    def scroll_container_pattern(self, container: ScrollContainer, pixels: int, handle: int | None = None) -> bool:
        """Scroll a container by ``pixels`` down via its UIA ScrollPattern.

        Only the given container's own scrollbar is touched - never the window,
        never the desktop. ``pixels`` is translated into an absolute scroll
        percent using the container's view size and on-screen height so it lands
        in the requested band instead of jumping to the end. Returns True if the
        pattern was invoked successfully.
        """
        info = self._container_info(container, handle)
        if info is None:
            return False
        pattern = self._scroll_pattern(info)
        if pattern is None:
            return False
        try:
            from comtypes.gen import UIAutomationClient

            pixels = max(1, int(pixels))
            view_size = float(getattr(pattern, "CurrentVerticalViewSize", 0.0) or 0.0)
            percent = float(getattr(pattern, "CurrentVerticalScrollPercent", 0.0) or 0.0)
            view_size = float(getattr(pattern, "CurrentVerticalViewSize", 0.0) or 0.0)
            percent = float(getattr(pattern, "CurrentVerticalScrollPercent", 0.0) or 0.0)
            try:
                box = container.rect
                rect_h = box.height if box is not None else 0
            except Exception:
                rect_h = 0
            if view_size > 0 and rect_h > 0:
                content_h = rect_h / (view_size / 100.0)  # full scrollable height, px
                delta = (pixels / content_h) * 100.0
                target = min(100.0, max(0.0, percent + delta))
                pattern.SetScrollPercent(-1.0, float(target))
            else:
                # No geometry to translate pixels: one viewport increment.
                pattern.Scroll(
                    UIAutomationClient.ScrollAmount_NoAmount,
                    UIAutomationClient.ScrollAmount_LargeIncrement,
                )
            time.sleep(0.05)
            return True
        except Exception as exc:
            logger.debug("scroll_container_pattern failed: {}", exc)
            return False

    def container_scrollbar(self, container: ScrollContainer, handle: int | None = None) -> UiaNode | None:
        """The vertical ScrollBar child of a container (for click/drag fallbacks),
        or None when the container exposes no separate scrollbar control."""
        info = self._container_info(container, handle)
        if info is None:
            return None
        try:
            children = info.children()
        except Exception:
            return None
        for child in children:
            try:
                if (child.control_type or "") != "ScrollBar":
                    continue
                if self._scrollbar_is_vertical(child):
                    return self._flatten(child)
            except Exception:
                continue
        return None

    # -- scroll helpers (internal) -------------------------------------------

    @staticmethod
    def _scroll_pattern(info):
        """The live, typed ``IUIAutomationScrollPattern`` of an element, or None.

        ``GetCurrentPattern`` hands back an untyped COM pointer even when the
        element genuinely supports scrolling - it must be QueryInterface'd
        into the typed interface before any member access works. Returning
        the raw pointer here (as before) made every caller believe the
        element "has" a scroll pattern when in fact every real use of it
        (``.Scroll``, ``.CurrentVerticalViewSize``, ...) would silently fail.
        """
        try:
            from comtypes.gen import UIAutomationClient

            raw = info.element.GetCurrentPattern(UIAutomationClient.UIA_ScrollPatternId)
            if not raw:
                return None
            return raw.QueryInterface(UIAutomationClient.IUIAutomationScrollPattern)
        except Exception:
            return None

    @staticmethod
    def _scroll_percent(info) -> tuple[float | None, float | None]:
        """(vertical_scroll_percent, vertical_view_size) of a scrollable, or (None, None)."""
        pattern = UiaBackend._scroll_pattern(info)
        if pattern is None:
            return None, None
        try:
            return float(pattern.CurrentVerticalScrollPercent), float(pattern.CurrentVerticalViewSize)
        except Exception:
            return None, None

    def _has_vertical_scrollbar(self, info) -> bool:
        try:
            children = info.children()
        except Exception:
            children = []
        for child in children:
            try:
                if (child.control_type or "") == "ScrollBar" and self._scrollbar_is_vertical(child):
                    return True
            except Exception:
                continue
        return False

    @staticmethod
    def _scrollbar_is_vertical(info) -> bool:
        try:
            orientation = getattr(info, "orientation", None)
            if orientation is not None:
                return str(orientation).lower() in {"vertical", "small"}
        except Exception:
            pass
        try:
            r = info.rectangle
            if r is not None:
                w = max(0, r.right - r.left)
                h = max(0, r.bottom - r.top)
                if w > 0 and h > w:  # tall & narrow -> vertical scrollbar
                    return True
        except Exception:
            pass
        return True  # a lone ScrollBar child is assumed vertical

    def _container_info(self, container: ScrollContainer, handle: int | None):
        """Resolve the live element for a container: prefer its stored ref,
        else re-find it by runtime id in the tree (handles UIA refresh)."""
        if container._ref is not None:
            try:
                _ = container._ref.name  # is the reference still valid?
                return container._ref
            except Exception:
                container._ref = None
        if handle is None or not self._available:
            return None
        window = self._window_for(handle)
        if window is None:
            return None
        if not container.runtime_id:
            return None
        target = tuple(container.runtime_id)

        def _find(info):
            try:
                rid = tuple(info.element.CurrentRuntimeId or ())
                if rid == target:
                    return info
            except Exception:
                pass
            try:
                for child in info.children():
                    found = _find(child)
                    if found is not None:
                        return found
            except Exception:
                pass
            return None

        found = _find(window.element_info)
        if found is not None:
            container._ref = found
        return found

    # -- diagnostics ---------------------------------------------------------

    def dump_tree(self, handle: int) -> dict[str, Any]:
        """Serialisable UIA tree for ``debug/mpf/uia_tree.json``."""
        if not self._available:
            return {"available": False}
        window = self._window_for(handle)
        if window is None:
            return {"available": True, "error": "window not found"}
        try:
            return self._tree_dict(window.element_info)
        except Exception as exc:
            return {"available": True, "error": str(exc)}

    def inspectable_nodes(self, handle: int) -> list[UiaNode]:
        """Every node whose control type we can act on, recursing the full tree.

        Unlike :meth:`descendants` (pywinauto's flat walk), this recurses
        explicitly through ``children()`` so controls nested inside Panes,
        Customs, Groups and Tables are still found.
        """
        if not self._available:
            return []
        window = self._window_for(handle)
        if window is None:
            return []
        nodes: list[UiaNode] = []

        def _walk(info) -> None:
            node = self._flatten(info)
            if node is not None and node.control_type in INSPECTABLE_CONTROL_TYPES:
                nodes.append(node)
            try:
                children = info.children()
            except Exception:
                children = []
            for child in children:
                try:
                    _walk(child)
                except Exception:
                    continue

        try:
            _walk(window.element_info)
        except Exception as exc:
            logger.debug("inspectable_nodes({}) failed: {}", handle, exc)
        nodes.sort(key=lambda n: (n.rect.top, n.rect.left) if n.rect else (10**9, 10**9))
        return nodes

    def dump_diagnostics(self, handle: int, out_dir: str | Path) -> dict[str, Any]:
        """Write the full UIA diagnostic set to ``debug/uia/``.

        Files:
          window.json            - handle / title / pid / exe / class / thread / client area
          tree.json              - full recursive UIA tree
          controls.json          - every inspectable control, flattened
          editable_controls.json - the editable form widgets
          labels.json            - static text nodes (source-panel labels)
          focus.json             - the currently focused element
          bounding_boxes.json    - name/type/bbox for every boxed node

        Returns a summary dict (control counts) for the caller.
        """
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        summary: dict[str, Any] = {"handle": handle}

        nodes = self.descendants(handle)
        editable = self.editable_fields(handle)
        text = self.text_nodes(handle)
        boxes = [n for n in nodes if n.rect is not None]

        window_info = self._window_json(handle)
        self._write_json(out / "window.json", window_info)
        self._write_json(out / "tree.json", self.dump_tree(handle))
        self._write_json(out / "controls.json", {"controls": [n.to_dict() for n in nodes], "count": len(nodes)})
        self._write_json(
            out / "editable_controls.json",
            {"editable_controls": [n.to_dict() for n in editable], "count": len(editable)},
        )
        self._write_json(out / "labels.json", {"labels": [n.to_dict() for n in text], "count": len(text)})
        focus = self.focused()
        self._write_json(out / "focus.json", focus.to_dict() if focus else None)
        self._write_json(
            out / "bounding_boxes.json",
            {"bounding_boxes": [_bbox_dict(n) for n in boxes], "count": len(boxes)},
        )

        summary.update(
            {
                "window": window_info,
                "controls": len(nodes),
                "editable_controls": len(editable),
                "labels": len(text),
                "bounding_boxes": len(boxes),
            }
        )
        logger.info(
            "UIA diagnostics written to {} ({} controls, {} editable)",
            out,
            len(nodes),
            len(editable),
        )
        return summary

    def _window_json(self, handle: int) -> dict[str, Any]:
        import win32gui

        def _safe(fn: Any) -> Any:
            try:
                return fn()
            except Exception:
                return None

        title = _safe(lambda: win32gui.GetWindowText(handle)) or ""
        class_name = _safe(lambda: win32gui.GetClassName(handle)) or ""
        thread_id, pid = 0, 0
        try:
            thread_id, pid = win32gui.GetWindowThreadProcessId(handle)
        except Exception:
            pass
        left, top, width, height = self.client_origin(handle)[0], self.client_origin(handle)[1], *self.client_size(handle)
        return {
            "handle": handle,
            "title": title,
            "class_name": class_name,
            "process_id": pid,
            "thread_id": thread_id,
            "executable": self._executable_for_pid(pid),
            "client_area": {"left": left, "top": top, "width": width, "height": height},
            "generated_at": time.strftime("%Y%m%d-%H%M%S"),
        }

    @staticmethod
    def _executable_for_pid(pid: int) -> str:
        if pid <= 0:
            return ""
        try:
            import psutil

            return psutil.Process(pid).name() or ""
        except Exception:
            return ""

    @staticmethod
    def _write_json(path: Path, data: Any) -> None:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    # -- internals -----------------------------------------------------------

    def _window_for(self, handle: int):
        try:
            return self._desktop.window(handle=handle)
        except Exception as exc:
            logger.debug("desktop.window({}) failed: {}", handle, exc)
            return None

    def _flatten(self, info, include_details: bool = True) -> UiaNode | None:
        try:
            rect = info.rectangle
        except Exception:
            rect = None
        box = None
        if rect is not None:
            try:
                width = max(0, rect.right - rect.left)
                height = max(0, rect.bottom - rect.top)
                box = BBox(int(rect.left), int(rect.top), int(width), int(height))
            except Exception:
                box = None
        try:
            name = info.name or ""
        except Exception:
            name = ""
        try:
            control_type = info.control_type or ""
        except Exception:
            control_type = ""
        try:
            automation_id = info.automation_id or ""
        except Exception:
            automation_id = ""
        try:
            handle = info.handle
        except Exception:
            handle = None
        try:
            class_name = info.class_name or ""
        except Exception:
            class_name = ""
        try:
            enabled = bool(info.enabled)
        except Exception:
            enabled = True
        try:
            visible = bool(info.visible)
        except Exception:
            visible = True
        value: str | None = None
        options: list[str] = []
        if _is_win32_dtp(class_name) and handle:
            value = _win32_dtp_text(handle)
        elif handle and "combobox" in class_name.lower():
            value = _win32_combo_current_text(handle)
            options = _win32_combo_options(handle)
        elif control_type in _VALUE_CONTROL_TYPES:
            try:
                if hasattr(info, "value_pattern"):  # test doubles / fakes
                    value = info.value_pattern().current_value()
                else:
                    raw = getattr(info, "element", None)
                    if raw is not None:
                        from pywinauto.uia_defines import get_elem_interface

                        value = get_elem_interface(raw, "Value").CurrentValue
            except Exception:
                value = None
        # Additional UIA properties (Step 2).
        framework_id = ""
        try:
            framework_id = info.framework_id or ""
        except Exception:
            framework_id = ""
        is_keyboard_focusable = False
        patterns: list[str] = []
        children: list[dict[str, Any]] = []
        if include_details:
            try:
                is_keyboard_focusable = bool(info.is_keyboard_focusable)
            except Exception:
                is_keyboard_focusable = False
            try:
                patterns = self._extract_patterns(info)
            except Exception:
                patterns = []
            try:
                for child in info.children():
                    children.append({
                        "name": getattr(child, "name", "") or "",
                        "control_type": getattr(child, "control_type", "") or "",
                        "automation_id": getattr(child, "automation_id", "") or "",
                    })
            except Exception:
                children = []
        parent: dict[str, Any] | None = None
        try:
            parent_info = info.parent
            if parent_info is not None:
                parent = {
                    "name": getattr(parent_info, "name", "") or "",
                    "control_type": getattr(parent_info, "control_type", "") or "",
                    "automation_id": getattr(parent_info, "automation_id", "") or "",
                }
        except Exception:
            parent = None
        return UiaNode(
            name=name,
            control_type=control_type,
            automation_id=automation_id,
            class_name=class_name,
            handle=handle,
            rect=box,
            value=value,
            enabled=enabled,
            visible=visible,
            options=options,
            framework_id=framework_id,
            is_keyboard_focusable=is_keyboard_focusable,
            patterns=patterns,
            parent=parent,
            children=children,
        )

    @staticmethod
    def _extract_patterns(info) -> list[str]:
        """Best-effort extraction of the UIA patterns supported by an element."""
        patterns: list[str] = []
        # pywinauto exposes patterns via element_info.element.GetSupportedPatterns().
        try:
            element = info.element
            supported = element.GetSupportedPatterns()
            for pattern in supported:
                try:
                    name = str(pattern)
                    # comtypes GUIDs -> readable names.
                    if "Pattern" in name:
                        patterns.append(name.split(".")[-1].split(" ")[0])
                except Exception:
                    continue
        except Exception:
            pass
        return patterns

    def _tree_dict(self, info) -> dict[str, Any]:
        try:
            name = info.name or ""
        except Exception:
            name = ""
        try:
            control_type = info.control_type or ""
        except Exception:
            control_type = ""
        try:
            auto_id = info.automation_id or ""
        except Exception:
            auto_id = ""
        try:
            handle = info.handle
        except Exception:
            handle = None
        try:
            class_name = info.class_name or ""
        except Exception:
            class_name = ""
        try:
            framework_id = info.framework_id or ""
        except Exception:
            framework_id = ""
        try:
            enabled = bool(info.enabled)
        except Exception:
            enabled = True
        try:
            r = info.rectangle
            rect = [int(r.left), int(r.top), int(r.right), int(r.bottom)]
        except Exception:
            rect = None
        try:
            patterns = self._extract_patterns(info)
        except Exception:
            patterns = []
        node: dict[str, Any] = {
            "name": name,
            "control_type": control_type,
            "automation_id": auto_id,
            "class_name": class_name,
            "framework_id": framework_id,
            "handle": handle,
            "enabled": enabled,
            "rect": rect,
            "patterns": patterns,
        }
        try:
            children = info.children()
        except Exception:
            children = []
        kids = []
        for child in children:
            try:
                kids.append(self._tree_dict(child))
            except Exception:
                continue
        if kids:
            node["children"] = kids
        return node


def _bbox_dict(node: UiaNode) -> dict[str, Any]:
    """Compact bbox entry for a UIA node."""
    return {
        "name": node.name,
        "control_type": node.control_type,
        "automation_id": node.automation_id,
        "bbox": node.rect.to_dict() if node.rect else None,
        "editable": node.editable,
    }


__all__ = [
    "UiaBackend",
    "UiaNode",
    "ScrollContainer",
    "discover_overflow_containers",
    "EDITABLE_CONTROL_TYPES",
    "TEXT_CONTROL_TYPES",
    "INSPECTABLE_CONTROL_TYPES",
    "SCROLL_CONTAINER_TYPES",
]
