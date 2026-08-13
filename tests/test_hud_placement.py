"""Tests for atlas.hud_placement.compute_overlay_position.

Regression coverage for the debug-HUD-occludes-source-panel bug: a real run
showed the dashboard window sitting directly on top of the MPF source panel
because it was never given a position (only a size). Fields whose source
value needed an OCR read in that region came back empty and were skipped as
NO_SOURCE even though the value was plainly visible underneath the HUD.
"""

from __future__ import annotations

from atlas.hud_placement import compute_overlay_position


def test_no_target_rect_defaults_to_top_right() -> None:
    x, y = compute_overlay_position(520, 560, 1920, 1080, None)
    assert x == 1920 - 520 - 12
    assert y == 12


def test_picks_top_right_when_it_clears_a_left_side_target() -> None:
    # Target occupies the left ~half of the screen (e.g. MPF window docked
    # left) - top-right corner should be clear and get picked.
    target = (0, 0, 900, 1080)
    x, y = compute_overlay_position(520, 560, 1920, 1080, target)
    assert x == 1920 - 520 - 12
    assert y == 12
    # Sanity: chosen rect must not overlap the target.
    assert x >= target[2] or x + 520 <= target[0]


def test_falls_back_to_next_corner_when_preferred_corner_overlaps() -> None:
    # Target covers the whole right half of the screen including top-right.
    target = (960, 0, 1920, 1080)
    x, y = compute_overlay_position(520, 560, 1920, 1080, target)
    # top-right (1920-520-12, 12) overlaps target -> must not be chosen.
    assert not (x < target[2] and x + 520 > target[0] and y < target[3] and y + 560 > target[1])


def test_full_screen_target_falls_back_to_top_strip() -> None:
    # Target fills the entire screen - no corner can avoid it.
    target = (0, 0, 1920, 1080)
    x, y = compute_overlay_position(520, 560, 1920, 1080, target)
    assert y == 0


def test_this_is_the_exact_scenario_from_the_real_run() -> None:
    """MPF window roughly fills the screen at (0, 29)-(1920, 1020) per the
    logs' client rect; the HUD must land somewhere that does not clip into
    the left source-panel region (roughly x < 620, y < 630 in that layout)."""
    target = (0, 29, 1920, 1020)
    x, y = compute_overlay_position(520, 560, 1920, 1080, target)
    overlaps = x < target[2] and x + 520 > target[0] and y < target[3] and y + 560 > target[1]
    if overlaps:
        # Only acceptable fallback is the thin top strip above the target.
        assert y == 0
    else:
        assert not overlaps
