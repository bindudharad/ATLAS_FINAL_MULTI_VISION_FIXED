"""Part 6: Automated Stress and Failure-Injection Tests against the live native
WinForms MPF v7.3 Desktop Simulator (zero mocked UIA).

Tests real fault injection across all five required failure domains:
1. Focus interruption mid-run (`steal_focus`)
2. Delayed cascading dependent dropdown (`dependent_delay_ms`)
3. Independent scroll bounds & stall termination (`at_max`)
4. Missing required source field & chrome isolation
5. Upload failures: delayed confirmation/upload/download, server upload error,
   and stuck previous record after Load Another Form (anti-duplicate guard).
"""

from __future__ import annotations

import threading
import time

import pytest

from atlas.mapping.uia_map import UiaFieldMapBuilder
from atlas.observe.uia import UiaBackend
from atlas.workflow.scroll import PANEL_LEFT, PANEL_RIGHT
from atlas.workflow.scroller import pick_left_right_containers
from tools.mpf_simulator.launcher import MpfSimulator
from tools.mpf_simulator.runner import run_atlas_on_simulator
from tools.mpf_simulator.synthetic_records import generate_batch, generate_difficult_records


def test_focus_interruption_mid_run_completes_cleanly() -> None:
    """Inject transient focus-stealing popup windows mid-run; native Win32/UIA
    operations must complete with 100% accuracy and zero corrupted fields."""
    records = generate_batch(1, seed=301)

    def _inject_focus_interrupts(sim: MpfSimulator, _asst) -> None:
        def _worker() -> None:
            time.sleep(2.0)
            try:
                sim.steal_focus(350)
            except Exception:
                pass
            time.sleep(3.0)
            try:
                sim.steal_focus(350)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    res = run_atlas_on_simulator(
        records,
        max_records=1,
        fast_mode=True,
        on_before_run=_inject_focus_interrupts,
    )

    assert res.summary.completed == 1
    assert len(res.uploads) == 1
    assert res.field_accuracies[0]["matched"] == 38
    assert res.field_accuracies[0]["accuracy_pct"] == 100.0


def test_delayed_dependent_subcast_waits_and_selects_exact() -> None:
    """When Cast changes and Sub Cast disables for 450 ms while repopulating,
    ATLAS must wait until Sub Cast re-enables and select the exact Sub Cast."""
    records = generate_batch(1, seed=302)

    res = run_atlas_on_simulator(
        records,
        max_records=1,
        fast_mode=True,
        faults={"dependent_delay_ms": 450},
    )

    assert res.summary.completed == 1
    assert len(res.uploads) == 1
    assert res.field_accuracies[0]["matched"] == 38, (
        f"mismatches with dependent_delay_ms=450: {res.field_accuracies[0]['mismatches']}"
    )


def test_upload_server_error_detected_and_never_reports_success() -> None:
    """When the server returns an upload error after Yes confirmation, ATLAS
    must detect the error, NOT mark the record completed, and NOT double-upload."""
    records = generate_batch(1, seed=303)

    res = run_atlas_on_simulator(
        records,
        max_records=1,
        fast_mode=True,
        faults={"upload_error": True},
        submit_reset_timeout=5.0,
    )

    assert res.summary.completed == 0
    assert len(res.uploads) == 0
    assert res.final_state.get("modal_state") == "error"


def test_delayed_confirm_upload_and_download_transitions() -> None:
    """Inject realistic async delays on confirmation modal (400 ms), upload
    progress (600 ms), and next-record download (500 ms) across 2 records."""
    records = generate_batch(2, seed=304)

    res = run_atlas_on_simulator(
        records,
        max_records=2,
        fast_mode=True,
        faults={
            "confirm_delay_ms": 400,
            "upload_delay_ms": 600,
            "download_delay_ms": 500,
        },
        submit_reset_timeout=10.0,
    )

    assert res.summary.completed == 2
    assert len(res.uploads) == 2
    for acc in res.field_accuracies:
        assert acc["matched"] == 38, f"mismatches: {acc['mismatches']}"


def test_stuck_previous_record_prevents_duplicate_upload() -> None:
    """If the application reloads the SAME App No after Load Another Form,
    ATLAS must detect the stuck/duplicate record and NEVER upload it twice."""
    records = generate_batch(2, seed=305)

    res = run_atlas_on_simulator(
        records,
        max_records=2,
        fast_mode=True,
        faults={"stick_previous_record": True},
        submit_reset_timeout=6.0,
    )

    # Record 1 was uploaded once; after Load Another Form returned the same App No,
    # ATLAS detected the stuck record and refused to duplicate-upload!
    assert len(res.uploads) == 1, f"duplicate upload occurred: {[u.get('app_no') for u in res.uploads]}"


def test_missing_required_full_name_is_flagged_and_never_corrupted() -> None:
    """When required field Full Name is empty in source data, ATLAS must not
    fill Full Name with adjacent/chrome text and must surface NO_SOURCE status."""
    difficult = generate_difficult_records()
    missing_rec = difficult["missing_required"]

    res = run_atlas_on_simulator(
        [missing_rec],
        max_records=1,
        fast_mode=True,
        require_upload_approval=True,
        approve_uploads=False,
    )

    assert len(res.uploads) == 0
    assert res.final_controls.get("Full Name", "") == ""
    assert len(res.validation_reports) == 1
    status_counts = res.validation_reports[0].get("status_counts", {})
    assert status_counts.get("NO_SOURCE", 0) >= 1


def test_independent_right_scroll_reaches_bottom_without_moving_left() -> None:
    """Scrolling the right Entry Form container all the way to at_max must
    never scroll the left Record summary container, and stops cleanly at 100%."""
    records = generate_batch(1, seed=306)
    with MpfSimulator(records) as sim:
        backend = UiaBackend()
        fm = UiaFieldMapBuilder(backend=backend).build(sim.hwnd)
        origin = backend.client_origin(sim.hwnd)
        size = backend.client_size(sim.hwnd)
        client_rect = (origin[0], origin[1], origin[0] + size[0], origin[1] + size[1])
        picked = pick_left_right_containers(
            fm.scroll_containers,
            left_rect=fm.left_rect,
            right_rect=fm.right_rect,
            client_rect=client_rect,
        )
        assert PANEL_LEFT in picked and PANEL_RIGHT in picked
        left_c = picked[PANEL_LEFT]
        right_c = picked[PANEL_RIGHT]

        left_before = left_c.vertical_scroll_percent or 0.0
        assert (right_c.vertical_scroll_percent or 0.0) < 5.0

        for _ in range(10):
            if right_c.at_max:
                break
            backend.scroll_container_pattern(right_c, 450, sim.hwnd)
            backend.container_state(right_c, sim.hwnd)

        backend.container_state(left_c, sim.hwnd)
        assert right_c.at_max is True, f"right panel did not reach max: {right_c.vertical_scroll_percent}"
        assert abs((left_c.vertical_scroll_percent or 0.0) - left_before) < 1.0, (
            f"left panel moved unexpectedly: {left_before} -> {left_c.vertical_scroll_percent}"
        )
