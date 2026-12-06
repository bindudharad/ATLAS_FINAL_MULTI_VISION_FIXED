"""Phase 1 Automated Test Suite: Ultra-Fast Complete Left-Panel Source Reading Engine.

Verifies:
- 100 deterministic synthetic records (3,800 fields) with 100% accuracy
- Live native WinForms UIA-accessible RichTextBox extraction across all 100 records
- Live native WinForms owner-drawn Visual-OCR-Only panel (ZERO UIA text) with real
  mouse-wheel scrolling, real screenshots, real PaddleOCR, overlap deduplication,
  bottom detection, and scroll-to-top restoration
- Live native WinForms structured Label-element extraction (Channel 2)
- Negative/edge validation: DUPLICATE conflicts, MISSING required fields,
  UNREADABLE gibberish, AMBIGUOUS swapped codes, chrome/right-panel exclusion
- Dynamic content update & cache invalidation
- Repeated extraction stability (zero nondeterminism)
"""

from __future__ import annotations

from pathlib import Path

import pytest

from atlas.understanding.mpf_source_reader import (
    MPF_FIELD_SPECS,
    MpfSourceReader,
    SourceFieldStatus,
    consolidate_observations,
    parse_source_text_lines,
)
from atlas.understanding.source import MPF_SECTION_SCHEMA
from tools.mpf_simulator.source_panel import (
    SourcePanelSimulator,
    generate_phase1_dataset,
    generate_phase1_special_cases,
)


def _assert_sections_match(expected: dict[str, dict[str, str]], actual: dict[str, dict[str, str]], case_id: str) -> None:
    assert set(actual.keys()) == set(MPF_SECTION_SCHEMA.keys()), f"{case_id}: section keys mismatch"
    for sec, keys in MPF_SECTION_SCHEMA.items():
        for k in keys:
            exp = expected[sec][k].strip()
            got = actual[sec][k].strip()
            assert got == exp, f"{case_id} [{sec}.{k}]: expected {exp!r}, got {got!r}"


def test_100_synthetic_records_100pct_accuracy_and_structured_json() -> None:
    """Validate parser + consolidator + 38-field validator across 100 deterministic synthetic records."""
    dataset = generate_phase1_dataset(count=100, seed=2026)
    assert len(dataset) == 100

    total_fields = 0
    matched_fields = 0
    for case in dataset:
        lines = [(ln, 1.0) for ln in case.source_text.splitlines()]
        obs, excl = parse_source_text_lines(lines, method="uia_text", viewport_index=0)
        res = consolidate_observations(
            obs,
            excluded_chrome=excl,
            bottom_reached=True,
            title="MPF Form Filling Software (7.3)",
        )
        assert res.validation.valid is True, f"{case.case_id}: issues={res.validation.issues}"
        assert res.validation.total_schema_fields == 38
        assert res.record_key == case.app_no
        assert len(res.fields) == 38
        _assert_sections_match(case.expected_sections, res.sections, case.case_id)
        for sec, keys in MPF_SECTION_SCHEMA.items():
            for k in keys:
                total_fields += 1
                if res.sections[sec][k].strip() == case.expected_sections[sec][k].strip():
                    matched_fields += 1
        # Verify zero chrome contamination
        assert "Pro No" not in res.extra_pairs
        assert "Shift Details" not in res.extra_pairs
        assert "03:59:53" not in res.extra_pairs

    assert total_fields == 3800
    assert matched_fields == 3800


def test_live_winforms_uia_richtext_100_records_complete_and_zero_right_touches() -> None:
    """Read ALL 100 synthetic records live from the native WinForms RichTextBox
    source panel — proving 100% accuracy (3,800/3,800 fields), zero OCR calls,
    zero right-panel touches, and zero poison decoy leaks."""
    dataset = generate_phase1_dataset(count=100, seed=2026)

    with SourcePanelSimulator(dataset, render_mode="uia_richtext") as sim:
        with MpfSourceReader() as reader:
            for idx, case in enumerate(dataset):
                if idx > 0:
                    sim.load_record(idx)
                res = reader.read_window(sim.hwnd, mode="auto", force=True)
                assert res.validation.valid is True, f"{case.case_id}: {res.validation.issues}"
                assert res.bottom_reached is True
                assert res.timings.ocr_calls == 0
                assert res.timings.uia_tree_scans == 0  # Direct Win32 fast path!
                _assert_sections_match(case.expected_sections, res.sections, case.case_id)
                # Ensure poison decoy values from right panel NEVER leaked
                flat_vals = " ".join(v for sec in res.sections.values() for v in sec.values())
                assert "DECOY_RIGHT" not in flat_vals

        st = sim.read_state(refresh=True)
        assert st.right_controls_touched == 0, f"Right panel must NEVER be touched: {st}"
        assert st.right_mouse_wheels == 0, f"Right panel must NEVER be scrolled: {st}"


def test_live_winforms_visual_ocr_only_owner_drawn_scrolled_panel_complete(tmp_path: Path) -> None:
    """Prove complete visual extraction on an owner-drawn WinForms LEFT panel
    with ZERO UIA text children: real mouse-wheel left scrolling, real screenshots,
    real PaddleOCR, overlap deduplication, bottom detection, scroll-to-top
    restoration, and zero right-panel interaction."""
    special = generate_phase1_special_cases(seed=9001)
    case = special["ocr_scroll_complete"]

    with SourcePanelSimulator([case], render_mode="visual_ocr_only") as sim:
        with MpfSourceReader(
            max_scrolls=10,
            stall_limit=2,
            restore_scroll=True,
            save_screenshots_dir=tmp_path / "ocr_shots",
        ) as reader:
            res = reader.read_window(sim.hwnd, mode="auto", force=True)

        st = sim.read_state(refresh=True)
        assert st.left_mouse_wheels > 0, f"Expected real mouse-wheel scrolling inside LEFT panel: {st}"
        assert st.right_mouse_wheels == 0, f"Right panel must NEVER be scrolled: {st}"
        assert st.right_controls_touched == 0, f"Right panel must NEVER be touched: {st}"
        assert st.left_scroll_y == 0, f"Expected LEFT panel restored to top (y=0), got {st.left_scroll_y}"

        assert res.bottom_reached is True
        assert res.timings.ocr_calls >= 2
        assert res.timings.scroll_operations >= 2
        assert res.timings.screenshots_taken >= 2

        # All 5 sections must be populated accurately from visual OCR across scrolls
        for sec in MPF_SECTION_SCHEMA:
            assert res.validation.section_coverage[sec]["extracted"] >= 1, (
                f"Section {sec} not extracted visually: {res.validation.section_coverage}"
            )

        # Verify authoritative accuracy across all 38 fields on visual OCR
        mismatches: dict[str, tuple[str, str]] = {}
        for sec, keys in MPF_SECTION_SCHEMA.items():
            for k in keys:
                exp = case.expected_sections[sec][k].strip()
                got = res.normalized_sections[sec][k].strip()
                if exp.lower() != got.lower():
                    mismatches[f"{sec}.{k}"] = (exp, got)
        assert mismatches == {}, f"Visual OCR mismatches ({len(mismatches)}/38): {mismatches}"
        assert res.validation.valid is True, f"Validation issues: {res.validation.issues}"
        # Zero poison decoy values from right panel or Shift Details chrome
        flat_vals = " ".join(v for sec in res.sections.values() for v in sec.values())
        assert "DECOY_RIGHT" not in flat_vals
        assert "MPFNOISE999" not in flat_vals


def test_live_winforms_uia_labels_structured_elements_channel() -> None:
    """Verify Channel 2 structured static Label extraction on a scrollable left panel."""
    cases = generate_phase1_dataset(count=2, seed=4040)

    with SourcePanelSimulator(cases, render_mode="uia_labels") as sim:
        with MpfSourceReader() as reader:
            res = reader.read_window(sim.hwnd, mode="auto", force=True)
        st = sim.read_state(refresh=True)

    assert st.right_controls_touched == 0
    assert st.right_mouse_wheels == 0
    assert res.bottom_reached is True
    assert res.validation.valid is True, f"issues={res.validation.issues}"
    _assert_sections_match(cases[0].expected_sections, res.sections, cases[0].case_id)


def test_live_winforms_special_cases_duplicate_missing_unreadable_ambiguous() -> None:
    """Verify explicit six-state validation (DUPLICATE, MISSING, UNREADABLE, AMBIGUOUS)
    on live WinForms simulator without fabricating or silently corrupting any field."""
    special = generate_phase1_special_cases(seed=9001)
    ordered_cases = [
        special["duplicate_conflict"],
        special["missing_required"],
        special["unreadable_value"],
        special["swapped_code_ambiguous"],
    ]

    with SourcePanelSimulator(ordered_cases, render_mode="uia_richtext") as sim:
        with MpfSourceReader() as reader:
            # 1. Duplicate conflicting State
            r_dup = reader.read_window(sim.hwnd, force=True)
            assert r_dup.validation.valid is False
            assert "state" in r_dup.validation.duplicate_fields
            assert r_dup.fields["state"].status is SourceFieldStatus.DUPLICATE
            assert len(r_dup.fields["state"].duplicate_values) == 2

            # 2. Missing required fields (MBI Code, Full Name) — never invented!
            sim.load_record(1)
            r_miss = reader.read_window(sim.hwnd, force=True)
            assert r_miss.validation.valid is False
            assert set(r_miss.validation.missing_required) == {"mbi_code", "full_name"}
            assert r_miss.fields["full_name"].status is SourceFieldStatus.MISSING
            assert r_miss.sections["member_basic"]["full_name"] == ""

            # 3. Unreadable gibberish value — explicitly flagged UNREADABLE!
            sim.load_record(2)
            r_unr = reader.read_window(sim.hwnd, force=True)
            assert r_unr.validation.valid is False
            assert "full_name" in r_unr.validation.unreadable_fields
            assert r_unr.fields["full_name"].status is SourceFieldStatus.UNREADABLE

            # 4. Cross-field swapped code (RAI code in MBI Code) — flagged AMBIGUOUS!
            sim.load_record(3)
            r_amb = reader.read_window(sim.hwnd, force=True)
            assert r_amb.validation.valid is False
            assert "mbi_code" in r_amb.validation.ambiguous_fields
            assert r_amb.fields["mbi_code"].status is SourceFieldStatus.AMBIGUOUS


def test_live_winforms_dynamic_content_change_and_cache_stability() -> None:
    """Verify per-record caching, forced refresh on dynamic text change, and
    repeated extraction determinism."""
    cases = generate_phase1_dataset(count=3, seed=5555)

    with SourcePanelSimulator(cases, render_mode="uia_richtext") as sim:
        with MpfSourceReader() as reader:
            r1 = reader.read_window(sim.hwnd)
            assert r1.timings.cache_hit is False
            _assert_sections_match(cases[0].expected_sections, r1.sections, "first")

            # Second read without force -> hits per-record cache immediately
            r1_cached = reader.read_window(sim.hwnd)
            assert r1_cached.timings.cache_hit is True
            assert r1_cached.sections == r1.sections

            # Dynamic live update of left panel text -> force=True extracts new record
            sim.update_text(cases[1].source_text)
            r2 = reader.read_window(sim.hwnd, force=True)
            assert r2.record_key == cases[1].app_no
            _assert_sections_match(cases[1].expected_sections, r2.sections, "dynamic_update")

            # Repeated extraction stability (5 consecutive reads must be identical)
            baseline = r2.sections
            for rep in range(5):
                again = reader.read_window(sim.hwnd, force=True)
                assert again.sections == baseline, f"Nondeterministic drift on repeat {rep}"


def test_cli_mpf_read_offline_simulator_generates_json_and_validation_reports(tmp_path: Path) -> None:
    """Verify `python main.py mpf-read --simulator` runs read-only and outputs
    structured JSON + validation reports with exit code 0."""
    import json
    from main import main as atlas_main

    out_dir = tmp_path / "cli_read_out"
    rc = atlas_main(["mpf-read", "--simulator", "--records", "2", "--out", str(out_dir)])
    assert rc == 0
    for idx in (1, 2):
        rec_file = out_dir / f"record_{idx}.json"
        val_file = out_dir / f"validation_{idx}.json"
        assert rec_file.exists() and val_file.exists()
        rec_data = json.loads(rec_file.read_text(encoding="utf-8"))
        val_data = json.loads(val_file.read_text(encoding="utf-8"))
        assert val_data["valid"] is True
        assert val_data["total_schema_fields"] == 38
        assert set(rec_data["sections"].keys()) == set(MPF_SECTION_SCHEMA.keys())
