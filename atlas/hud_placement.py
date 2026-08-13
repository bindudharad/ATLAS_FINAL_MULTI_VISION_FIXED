"""Pure placement logic for the floating dashboard/overlay windows.

Split out from ``atlas/dashboard.py`` and ``atlas/overlay.py`` so the
corner-picking logic that keeps these HUD windows off the attached target's
client rect can be unit-tested without a real display/tkinter (neither is
available in most CI/dev-container environments, including the one these
fixes were written and verified in).
"""

from __future__ import annotations


def compute_overlay_position(
    width: int,
    height: int,
    screen_w: int,
    screen_h: int,
    target_rect: tuple[int, int, int, int] | None,
    margin: int = 12,
) -> tuple[int, int]:
    """Return an (x, y) top-left position for a ``width``x``height`` window
    that avoids overlapping ``target_rect`` (left, top, right, bottom) when
    given, preferring the top-right screen corner.

    Falls back to a thin strip pinned to the very top of the screen if the
    target rect covers every candidate corner (e.g. a maximized/full-screen
    target) - this is deliberately never "no safe position exists", so a HUD
    window is never silently left overlapping the thing it must not obscure.
    """
    candidates = [
        (screen_w - width - margin, margin),  # top-right
        (margin, margin),  # top-left
        (screen_w - width - margin, screen_h - height - margin),  # bottom-right
        (margin, screen_h - height - margin),  # bottom-left
    ]
    if target_rect is None:
        return candidates[0]
    left, top, right, bottom = target_rect
    for cand_x, cand_y in candidates:
        overlaps = (
            cand_x < right and cand_x + width > left
            and cand_y < bottom and cand_y + height > top
        )
        if not overlaps:
            return cand_x, cand_y
    return margin, 0


__all__ = ["compute_overlay_position"]
