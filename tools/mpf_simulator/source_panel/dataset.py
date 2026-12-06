"""Deterministic 100+ synthetic record dataset generator for Phase 1 left-panel
source extraction testing (all 5 sections, all 38 MPF v7.3 fields, plus
special edge cases: short, long, empty optional, duplicate conflicts,
ambiguous labels, unreadable text, missing required, and chrome noise)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from atlas.understanding.mpf_source_reader import MPF_FIELD_SPECS
from atlas.understanding.source import MPF_SECTION_SCHEMA
from tools.mpf_simulator.synthetic_records import (
    SyntheticRecord,
    generate_batch,
)

#: Maps canonical_key -> SyntheticRecord values dict display label.
_CANONICAL_TO_RIGHT_LABEL: dict[str, str] = {
    canonical: display for canonical, display, _, _ in MPF_FIELD_SPECS
}

#: Left-panel verbatim display label (matching MPF v7.3 video quirks!).
_CANONICAL_TO_LEFT_LABEL: dict[str, str] = {
    **{canonical: display for canonical, display, _, _ in MPF_FIELD_SPECS},
    "gender": "Genlder",
    "dob": "DOB",
    "sub_cast": "SubCast",
}

_SECTION_TITLES: dict[str, str] = {
    "member_basic": "Member Basic Information",
    "religious_astro": "Religious and Astro Information",
    "physical_habits": "Physical and Habits Information",
    "family_information": "Family Information",
    "education_career": "Education and Career Information",
}


@dataclass
class SourceTestCase:
    """One synthetic source-panel test case with authoritative expected JSON."""

    case_id: str
    app_no: str
    source_text: str
    expected_sections: dict[str, dict[str, str]]
    tags: list[str] = field(default_factory=list)
    expected_valid: bool = True
    expected_missing_required: list[str] = field(default_factory=list)
    expected_duplicates: list[str] = field(default_factory=list)
    expected_ambiguous: list[str] = field(default_factory=list)
    expected_unreadable: list[str] = field(default_factory=list)

    def to_sim_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "app_no": self.app_no,
            "source_text": self.source_text,
        }


def _record_to_expected_sections(rec: SyntheticRecord) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for sec, keys in MPF_SECTION_SCHEMA.items():
        out[sec] = {}
        for k in keys:
            rl = _CANONICAL_TO_RIGHT_LABEL[k]
            out[sec][k] = str(rec.values.get(rl, "") or "").strip()
    return out


def _render_sections_text(
    sections: dict[str, dict[str, str]],
    *,
    use_video_quirks: bool = True,
    omit_empty_lines: bool = False,
    extra_lines: list[tuple[str, str]] | None = None,
    space_after_colon: bool = False,
) -> str:
    sep = ": " if space_after_colon else ":"
    lines: list[str] = []
    for sec, keys in MPF_SECTION_SCHEMA.items():
        lines.append(_SECTION_TITLES[sec])
        for k in keys:
            val = sections[sec].get(k, "")
            if omit_empty_lines and not val:
                continue
            lbl = _CANONICAL_TO_LEFT_LABEL[k] if use_video_quirks else _CANONICAL_TO_RIGHT_LABEL[k]
            lines.append(f"{lbl}{sep}{val}")
        if extra_lines:
            for target_sec, extra_ln in extra_lines:
                if target_sec == sec:
                    lines.append(extra_ln)
    return "\r\n".join(lines)


def generate_phase1_dataset(count: int = 100, seed: int = 2026) -> list[SourceTestCase]:
    """Generate ``count`` (>= 100) deterministic, varied synthetic MPF source records."""
    rng = random.Random(seed)
    base_records = generate_batch(count, seed=seed)
    cases: list[SourceTestCase] = []

    for idx, rec in enumerate(base_records, start=1):
        secs = _record_to_expected_sections(rec)
        tags = ["standard"]

        # Inject controlled realistic variations across the 100-record dataset
        use_quirks = (idx % 5 != 0)
        space_after = (idx % 4 == 0)
        omit_empty = False

        if idx % 10 == 0:
            # Empty optional fields variation
            secs["member_basic"]["taluk"] = ""
            secs["family_information"]["mother_name"] = ""
            secs["family_information"]["children_boy"] = ""
            tags.append("empty_optional")
        if idx % 12 == 0:
            # Short record (optional blanks omitted)
            secs["member_basic"]["taluk"] = ""
            secs["member_basic"]["pincode"] = ""
            secs["family_information"]["sister"] = ""
            secs["family_information"]["brother"] = ""
            omit_empty = True
            tags.append("short_record")
        if idx % 9 == 0:
            # Long text record
            secs["member_basic"]["full_name"] = f"VENKATESHWARA SUBRAMANIAN CHANDRASEKARAN {idx}"
            secs["family_information"]["father_name"] = f"NARAYANASWAMY BALASUBRAMANIAN {idx}"
            tags.append("long_text")
        if idx % 7 == 0:
            # Confusable similar options
            secs["religious_astro"]["cast"] = "Ezhava"
            secs["religious_astro"]["sub_cast"] = "Thiya"
            secs["education_career"]["education"] = "D.Arch"
            secs["physical_habits"]["weight"] = "112 Kgs"
            tags.append("similar_labels")

        # Occasionally inject chrome/noise lines inside the source text to prove filtering
        extra: list[tuple[str, str]] = []
        if idx % 6 == 0:
            extra.append(("member_basic", "03:59:53"))
            extra.append(("education_career", "Shift Details"))
            extra.append(("education_career", "Pro No:MPF999PRO1"))
            tags.append("chrome_noise")

        text = _render_sections_text(
            secs,
            use_video_quirks=use_quirks,
            omit_empty_lines=omit_empty,
            extra_lines=extra,
            space_after_colon=space_after,
        )
        cases.append(
            SourceTestCase(
                case_id=f"rec_{idx:03d}",
                app_no=secs["member_basic"]["app_no"],
                source_text=text,
                expected_sections=secs,
                tags=tags,
                expected_valid=True,
            )
        )
    return cases


def generate_phase1_special_cases(seed: int = 9001) -> dict[str, SourceTestCase]:
    """Generate targeted negative/edge test cases for validator & error-recovery checks."""
    base = generate_batch(5, seed=seed)
    out: dict[str, SourceTestCase] = {}

    # 1. Duplicate conflicting label (State appears twice with two different states)
    s1 = _record_to_expected_sections(base[0])
    alt_state = "Kerala" if s1["member_basic"]["state"] != "Kerala" else "Tamil Nadu"
    t1 = _render_sections_text(s1, extra_lines=[("member_basic", f"State:{alt_state}")])
    out["duplicate_conflict"] = SourceTestCase(
        case_id="special_duplicate_conflict",
        app_no=s1["member_basic"]["app_no"],
        source_text=t1,
        expected_sections=s1,
        tags=["duplicate"],
        expected_valid=False,
        expected_duplicates=["state"],
    )

    # 2. Missing required fields (Full Name and MBI Code blank/missing)
    s2 = _record_to_expected_sections(base[1])
    s2["member_basic"]["full_name"] = ""
    s2["member_basic"]["mbi_code"] = ""
    t2 = _render_sections_text(s2, omit_empty_lines=True)
    out["missing_required"] = SourceTestCase(
        case_id="special_missing_required",
        app_no=s2["member_basic"]["app_no"],
        source_text=t2,
        expected_sections=s2,
        tags=["missing_required"],
        expected_valid=False,
        expected_missing_required=["mbi_code", "full_name"],
    )

    # 3. Unreadable garbled value
    s3 = _record_to_expected_sections(base[2])
    s3["member_basic"]["full_name"] = "###???***"
    t3 = _render_sections_text(s3)
    out["unreadable_value"] = SourceTestCase(
        case_id="special_unreadable_value",
        app_no=s3["member_basic"]["app_no"],
        source_text=t3,
        expected_sections=s3,
        tags=["unreadable"],
        expected_valid=False,
        expected_unreadable=["full_name"],
    )

    # 4. Cross-field swapped code (MBI Code given an RAI-prefixed value -> AMBIGUOUS)
    s4 = _record_to_expected_sections(base[3])
    s4["member_basic"]["mbi_code"] = "RAI9999888877"
    t4 = _render_sections_text(s4)
    out["swapped_code_ambiguous"] = SourceTestCase(
        case_id="special_swapped_code",
        app_no=s4["member_basic"]["app_no"],
        source_text=t4,
        expected_sections=s4,
        tags=["ambiguous"],
        expected_valid=False,
        expected_ambiguous=["mbi_code"],
    )

    # 5. Long visual-OCR-friendly record (clean readable font, all 38 fields, requires multiple scrolls)
    s5 = _record_to_expected_sections(base[4])
    s5["member_basic"]["full_name"] = "ANANYA KRISHNAMURTHY"
    s5["member_basic"]["taluk"] = "KALLUR"
    s5["member_basic"]["pincode"] = "507209"
    s5["religious_astro"]["cast"] = "Ezhava"
    s5["religious_astro"]["sub_cast"] = "Thiya"
    s5["physical_habits"]["any_disability"] = "None"
    s5["physical_habits"]["weight"] = "68 Kgs"
    s5["education_career"]["education"] = "D.Arch"
    t5 = _render_sections_text(s5, use_video_quirks=True, space_after_colon=True)
    out["ocr_scroll_complete"] = SourceTestCase(
        case_id="special_ocr_scroll_complete",
        app_no=s5["member_basic"]["app_no"],
        source_text=t5,
        expected_sections=s5,
        tags=["ocr_scroll", "complete_38"],
        expected_valid=True,
    )

    return out


__all__ = [
    "SourceTestCase",
    "generate_phase1_dataset",
    "generate_phase1_special_cases",
]
