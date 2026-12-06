"""Phase 2 tests: MPF v7.3 left-panel source extraction, noise filtering,
independent left-panel scrolling, caching, and 5-section structured JSON."""

from __future__ import annotations

from atlas.core.record_builder import RecordBuilder
from atlas.mapping.uia_map import is_noise_label, pair_source_pairs
from atlas.observe.uia import UiaNode
from atlas.understanding.source import (
    LeftPanelSourceExtractor,
    MPF_SECTION_SCHEMA,
    SourceRecord,
    structure_mpf_record,
)
from atlas.vision.models import BBox


def _uia_text(text: str, y: int = 10, value: str | None = None) -> UiaNode:
    return UiaNode(
        name=text,
        control_type="Text",
        automation_id="",
        rect=BBox(20, y, 250, 18),
        value=value,
    )


def test_mpf_v73_chrome_and_timer_rejected_as_noise() -> None:
    chrome_items = [
        "Project Details",
        "Shift Details",
        "Shift Time Left",
        "Start MPF",
        "View Pro",
        "Pro No",
        "S Date",
        "E Date",
        "Finish",
        "Balance",
        "Qty",
        "03:59:53",
        "04:00:25",
        "MPF (Form Filling Page)",
        "MPF (Uploading Form)",
        "MPF (Downloading Form)",
        "Take Screenshot",
        "Load Another Form",
        "Go To Main Page",
        "Kindly wait, we are Uploading the form (31850251) to the server.",
        "The form (31850251) upload has been completed successfully.",
    ]
    for item in chrome_items:
        assert is_noise_label(item), f"expected noise: {item!r}"


def test_pair_source_pairs_parses_colon_delimited_uia_multiline_blob() -> None:
    blob = "\n".join([
        "Member Basic Information",
        "App No:31850251",
        "MBI Code:MBI1028745204",
        "Full Name:TEST MEMBER",
        "Genlder:Female",
        "DOB:23 December 1988",
        "Marital Status:Awaiting Divorce",
        "State:Telangana",
        "District:Khammam",
        "Taluk:Kallur",
        "Pincode:507209",
        "House Type:Own",
        "Religious and Astro Information",
        "RAI Code:RAI7899016806",
        "Cast:Ezhava",
        "SubCast:Thiya",
        "Physical and Habits Information",
        "PHI Code:PHI1372615747",
        "Health Info:No Health Problems",
        "Any Disability:None",
        "Diet:Non-Veg",
        "Height:6.00 / 72 in / 182.9 cm / 1.83 m",
        "Weight:112 Kgs",
        "Family Information",
        "FAI Code:FAI1372615747",
        "Sister:1 Sister",
        "Brother:2 Brothers",
        "Children Boy:No Boy Baby",
        "Children Girl:No Girl Baby",
        "Education and Career Information",
        "ECI Code:ECI1402594794",
        "Education:D.Arch",
        "Emp Status:Government / Public Sector",
        "Annual Income:1 Lakh to 2 Lakh Annually",
        "Shift Details",
        "Pro No:MPF59273PRO102",
        "03:59:53",
    ])
    pairs = pair_source_pairs([], [_uia_text(blob)])
    d = dict(pairs)
    assert d["App No"] == "31850251"
    assert d["Genlder"] == "Female"
    assert d["SubCast"] == "Thiya"
    assert d["Health Info"] == "No Health Problems"
    assert d["Any Disability"] == "None"
    assert d["Diet"] == "Non-Veg"
    assert d["Height"] == "6.00 / 72 in / 182.9 cm / 1.83 m"
    assert d["FAI Code"] == "FAI1372615747"
    assert d["Annual Income"] == "1 Lakh to 2 Lakh Annually"
    assert "Pro No" not in d
    assert "Shift Details" not in d
    assert "Member Basic Information" not in d


def test_structured_five_section_json_preserves_exact_and_missing_values() -> None:
    record = SourceRecord(
        pairs={
            "App No": "31850251",
            "MBI Code": "MBI1028745204",
            "Full Name": "TEST MEMBER",
            "Genlder": "Female",
            "DOB": "23 December 1988",
            "Cast": "Ezhava",
            "SubCast": "Thiya",
            "Health Info": "No Health Problems",
            "FAI Code": "FAI1372615747",
            "ECI Code": "ECI1402594794",
        },
        ordered_labels=[
            "App No", "MBI Code", "Full Name", "Genlder", "DOB",
            "Cast", "SubCast", "Health Info", "FAI Code", "ECI Code",
        ],
    )
    structured = record.to_structured_sections()
    assert set(MPF_SECTION_SCHEMA.keys()).issubset(structured.keys())
    assert structured["member_basic"]["app_no"] == "31850251"
    assert structured["member_basic"]["gender"] == "Female"
    assert structured["member_basic"]["dob"] == "23 December 1988"
    # Missing fields stay empty string (never invented)
    assert structured["member_basic"]["taluk"] == ""
    assert structured["religious_astro"]["cast"] == "Ezhava"
    assert structured["religious_astro"]["sub_cast"] == "Thiya"
    assert structured["physical_habits"]["health_info"] == "No Health Problems"
    assert structured["family_information"]["fai_code"] == "FAI1372615747"
    assert structured["education_career"]["eci_code"] == "ECI1402594794"


def test_left_panel_extractor_scrolls_merges_and_caches_without_reocr() -> None:
    viewports = [
        [("App No", "31850251"), ("MBI Code", "MBI1028745204"), ("Genlder", "Female"), ("Shift Details", "0")],
        [("RAI Code", "RAI7899016806"), ("Cast", "Ezhava"), ("Health Info", "No Health Problems")],
        [("FAI Code", "FAI1372615747"), ("ECI Code", "ECI1402594794"), ("Annual Income", "1 Lakh to 2 Lakh Annually")],
        [("FAI Code", "FAI1372615747")],  # stalled at bottom
    ]
    idx = {"pos": 0}

    def read_uia():
        return viewports[min(idx["pos"], len(viewports) - 1)]

    def scroll_left():
        if idx["pos"] < len(viewports) - 1:
            idx["pos"] += 1
            return True
        return False

    ocr_called = {"n": 0}

    def read_ocr():
        ocr_called["n"] += 1
        return []

    extractor = LeftPanelSourceExtractor(
        uia_reader=read_uia,
        ocr_reader=read_ocr,
        scroll_left=scroll_left,
        max_scrolls=5,
        stall_limit=1,
    )
    rec = extractor.extract(title="MPF (Form Filling Page)")
    assert rec.record_key == "31850251"
    assert rec.pairs["Genlder"] == "Female"
    assert rec.pairs["Health Info"] == "No Health Problems"
    assert rec.pairs["Annual Income"] == "1 Lakh to 2 Lakh Annually"
    assert "Shift Details" not in rec.pairs
    # UIA returned valued pairs -> OCR was never invoked!
    assert ocr_called["n"] == 0

    # Re-extracting same record hits cache immediately (no extra scrolls/OCR)
    idx["pos"] = 0
    prev_scrolls = extractor.scroll_calls
    rec2 = extractor.extract(title="MPF (Form Filling Page)")
    assert rec2.pairs == rec.pairs
    assert extractor.scroll_calls == prev_scrolls
