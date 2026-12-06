"""Part 5: Real End-to-End Integration Tests against the live native WinForms
MPF v7.3 Desktop Simulator (zero mocked UIA).

Every test launches the actual .NET System.Windows.Forms desktop simulator
(`tools/mpf_simulator/mpf_sim_app.ps1`), attaches the real ATLAS desktop
pipeline (`Assistant`, `UiaBackend`, `UiaFieldMapBuilder`, `SemanticMapper`,
`ControlEngine`, `ActionExecutor`, `CompositeVerifier`, `AgentLoop`), and
asserts all outcomes against authoritative WinForms control & upload state.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.mpf_simulator.runner import compare_record_values, run_atlas_on_simulator
from tools.mpf_simulator.synthetic_records import generate_batch, generate_difficult_records


def test_full_three_record_lifecycle_and_all_38_fields(tmp_path: Path) -> None:
    """Verify complete 3-record (114-field) sequential desktop lifecycle:
    attach, left/right discovery, 38-field extraction & mapping, textboxes,
    long & cascading dropdowns, DateTimePicker DOB, 5-section right-panel
    scrolling, evidence-based verification, pre-upload validation reports,
    approval gating, Upload Details -> Yes -> Uploading -> Completed ->
    Load Another Form -> Downloading -> next record, with 100% field accuracy
    and zero duplicate uploads.
    """
    records = generate_batch(3, seed=101)
    report_dir = tmp_path / "e2e_reports"

    res = run_atlas_on_simulator(
        records,
        max_records=3,
        fast_mode=True,
        require_upload_approval=True,
        approve_uploads=True,
        report_dir=str(report_dir),
    )

    assert res.summary.completed == 3, f"expected 3 completed records, got {res.summary}"
    assert res.summary.failed == 0
    assert len(res.uploads) == 3
    assert len(res.validation_reports) == 3

    # Verify unique App Nos (zero duplicate uploads) and 100% authoritative field accuracy.
    uploaded_app_nos = [str(u.get("app_no")) for u in res.uploads]
    assert uploaded_app_nos == [r.app_no for r in records]
    assert len(set(uploaded_app_nos)) == 3

    for idx, acc in enumerate(res.field_accuracies, start=1):
        assert acc["total"] == 38
        assert acc["matched"] == 38, f"Record {idx} mismatches: {acc['mismatches']}"
        assert acc["accuracy_pct"] == 100.0

    # Verify validation reports generated & structured across all 5 MPF sections.
    for idx, rep in enumerate(res.validation_reports, start=1):
        assert rep["ready_for_upload"] is True
        assert rep["total_fields"] == 38
        assert rep["already_correct"] == 1  # Read-only pre-populated App No
        assert rep["verified"] == 37
        assert rep["failed"] == 0
        assert rep["blockers"] == []
        structured = rep.get("structured_source", {})
        assert set(structured.keys()) == {
            "member_basic",
            "religious_astro",
            "physical_habits",
            "family_information",
            "education_career",
        }
        report_file = report_dir / f"validation_report_{idx}.json"
        assert report_file.exists(), f"missing {report_file}"
        persisted = json.loads(report_file.read_text(encoding="utf-8"))
        assert persisted["ready_for_upload"] is True

    # Mouse+Keyboard-First proof: assert real WinForms mouse & keyboard events
    # touched all 37 editable controls, scrolled only the right panel, and
    # physically clicked Upload Details, Yes, and Load Another Form.
    tel = res.final_state.get("input_telemetry", {})
    assert tel.get("controls_touched_count", 0) == 37, f"expected all 37 editable controls touched, got {tel}"
    assert tel.get("textbox_mouse_downs", 0) >= 25, f"expected textbox mouse clicks, got {tel}"
    assert tel.get("textbox_key_downs", 0) >= 100, f"expected textbox keyboard input, got {tel}"
    assert tel.get("combobox_dropdown_opens", 0) >= 75, f"expected dropdown opens across 3 records, got {tel}"
    assert tel.get("combobox_mouse_downs", 0) >= 75, f"expected dropdown clicks across 3 records, got {tel}"
    assert tel.get("dtp_mouse_downs", 0) >= 3, f"expected DOB DateTimePicker clicks, got {tel}"
    assert tel.get("dtp_key_downs", 0) >= 20, f"expected DOB DateTimePicker keyboard segment entry, got {tel}"
    assert tel.get("right_panel_mouse_wheels", 0) > 0, f"expected right panel mouse wheel scrolling, got {tel}"
    assert tel.get("left_panel_mouse_wheels", 0) == 0, f"left panel must NEVER be scrolled accidentally: {tel}"
    assert tel.get("upload_button_mouse_downs", 0) == 3, f"expected 3 mouse clicks on Upload Details, got {tel}"
    assert tel.get("yes_button_mouse_downs", 0) == 3, f"expected 3 mouse clicks on Yes, got {tel}"
    assert tel.get("load_button_mouse_downs", 0) >= 2, f"expected >=2 mouse clicks on Load Another Form, got {tel}"


def test_upload_approval_gate_declined_blocks_submission(tmp_path: Path) -> None:
    """When human upload approval is declined, all 38 fields are filled and
    verified on the real WinForms form, a validation report is written, and
    Upload Details is NEVER clicked (0 uploads)."""
    records = generate_batch(1, seed=202)
    report_dir = tmp_path / "declined_reports"

    res = run_atlas_on_simulator(
        records,
        max_records=1,
        fast_mode=True,
        require_upload_approval=True,
        approve_uploads=False,
        report_dir=str(report_dir),
    )

    assert len(res.validation_reports) == 1
    assert res.validation_reports[0]["ready_for_upload"] is True
    assert res.validation_reports[0]["verified"] == 37
    assert res.validation_reports[0]["already_correct"] == 1
    assert len(res.uploads) == 0
    assert res.summary.completed == 0
    assert res.final_state.get("modal_state") == "form"

    # Authoritative live WinForms controls still hold all 38 exact values!
    comp = compare_record_values(records[0].to_flat_expected(), res.final_controls)
    assert comp["matched"] == 38, f"control mismatches: {comp['mismatches']}"


def test_difficult_edge_cases_long_name_leap_date_confusable_and_empty_optional() -> None:
    """Verify difficult synthetic edge cases live on WinForms:
    - long_name: long names without truncation
    - empty_optional: blank optional Taluk/Pincode handled cleanly without failing
    - similar_options: exact match on Ezhava vs Ezhuthachan, D.Arch vs DipSc, 111 Kgs vs 112 Kgs
    - unusual_date: leap-day 29 February 1992 accurately set on WinForms DateTimePicker
    - normalization_needed: lowercase text auto-uppercased, pincode & slash-spacing normalized
    """
    difficult = generate_difficult_records()
    batch = [
        difficult["long_name"],
        difficult["empty_optional"],
        difficult["similar_options"],
        difficult["unusual_date"],
        difficult["normalization_needed"],
    ]

    res = run_atlas_on_simulator(
        batch,
        max_records=len(batch),
        fast_mode=True,
        require_upload_approval=True,
        approve_uploads=True,
    )

    assert res.summary.completed == len(batch), f"summary={res.summary}"
    assert len(res.uploads) == len(batch)

    uploads_by_app = {str(u["app_no"]): u["values"] for u in res.uploads}

    # 1) Long name intact
    long_rec = difficult["long_name"]
    assert uploads_by_app[long_rec.app_no]["Full Name"] == long_rec.values["Full Name"].upper()

    # 2) Empty optional fields remain blank without corrupting adjacent fields
    empty_rec = difficult["empty_optional"]
    assert uploads_by_app[empty_rec.app_no]["Taluk"] == ""
    assert uploads_by_app[empty_rec.app_no]["Mother Name"] == ""
    assert uploads_by_app[empty_rec.app_no]["Full Name"] == empty_rec.values["Full Name"].upper()

    # 3) Confusable similar options selected with 100% precision (zero fuzzy swaps)
    sim_rec = difficult["similar_options"]
    assert uploads_by_app[sim_rec.app_no]["Cast"] == "Ezhava"
    assert uploads_by_app[sim_rec.app_no]["Sub Cast"] == "Thiya"
    assert uploads_by_app[sim_rec.app_no]["Education"] == "D.Arch"
    assert uploads_by_app[sim_rec.app_no]["Weight"] == "112 Kgs"

    # 4) Leap-day 29 February 1992 NOT clamped to 28 February 1992!
    leap_rec = difficult["unusual_date"]
    assert uploads_by_app[leap_rec.app_no]["Date Of Birth"] == "29 February 1992"

    # 5) Normalization (Kataka/Cancer -> Kataka / Cancer, lowercase -> UPPERCASE, pincode)
    norm_rec = difficult["normalization_needed"]
    assert uploads_by_app[norm_rec.app_no]["Rashi"] == "Kataka / Cancer"
    assert uploads_by_app[norm_rec.app_no]["Full Name"] == norm_rec.values["Full Name"].upper()


def test_unavailable_sensitive_option_never_guesses_and_blocks_upload() -> None:
    """When a sensitive dropdown (Cast) asks for an option that does NOT exist
    in the WinForms ComboBox (`NonExistentCasteXYZ`), ATLAS must NEVER pick a
    similar caste, must fail/block the record, and must NOT upload."""
    difficult = generate_difficult_records()
    bad_rec = difficult["unavailable_option"]

    res = run_atlas_on_simulator(
        [bad_rec],
        max_records=1,
        fast_mode=True,
        require_upload_approval=True,
        approve_uploads=True,
    )

    assert len(res.uploads) == 0, "record with unavailable sensitive option must NOT upload!"
    assert res.final_controls.get("Cast", "") == "", (
        f"sensitive Cast dropdown guessed wrong option: {res.final_controls.get('Cast')!r}"
    )
    assert res.summary.completed == 0
