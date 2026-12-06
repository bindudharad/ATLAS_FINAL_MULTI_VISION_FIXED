"""Phase 3 tests: Intelligent MPF v7.3 semantic field mapping, anti-shift safety,
and 100% coverage across all 38 video-observed fields."""

from __future__ import annotations

from pathlib import Path

from atlas.mapping.mapper import SemanticMapper
from atlas.mapping.uia_map import build_hybrid_mappings
from atlas.observe.uia import UiaNode
from atlas.understanding.fields import EditableField
from atlas.understanding.source import SourceRecord
from atlas.vision.models import BBox, ElementType, ScreenElement
from plugins.mpf.mpf_detector import load_field_mapping


_MPF_V73_38_FIELDS: list[tuple[str, str, ElementType, str]] = [
    ("App No", "App No", ElementType.TEXTBOX, "31850251"),
    ("MBI Code", "MBI Code", ElementType.TEXTBOX, "MBI1028745204"),
    ("Full Name", "Full Name", ElementType.TEXTBOX, "TEST MEMBER"),
    ("Genlder", "Gender", ElementType.COMBOBOX, "Female"),
    ("DOB", "Date Of Birth", ElementType.DATE_PICKER, "23 December 1988"),
    ("Marital Status", "Marital Status", ElementType.COMBOBOX, "Awaiting Divorce"),
    ("State", "State", ElementType.COMBOBOX, "Telangana"),
    ("District", "District", ElementType.COMBOBOX, "Khammam"),
    ("Taluk", "Taluk", ElementType.TEXTBOX, "Kallur"),
    ("Pincode", "Pincode", ElementType.TEXTBOX, "507209"),
    ("House Type", "House Type", ElementType.COMBOBOX, "Own"),
    ("RAI Code", "RAI Code", ElementType.TEXTBOX, "RAI7899016806"),
    ("Mother Tongue", "Mother Tongue", ElementType.COMBOBOX, "Malayalam"),
    ("Religion", "Religion", ElementType.COMBOBOX, "Hindu"),
    ("Cast", "Cast", ElementType.COMBOBOX, "Ezhava"),
    ("SubCast", "Sub Cast", ElementType.COMBOBOX, "Thiya"),
    ("Nakshatra", "Nakshatra", ElementType.COMBOBOX, "Ashwini"),
    ("Rashi", "Rashi", ElementType.COMBOBOX, "Mesha / Aries"),
    ("Pada", "Pada", ElementType.COMBOBOX, "4th Pada"),
    ("PHI Code", "PHI Code", ElementType.TEXTBOX, "PHI1372615747"),
    ("Health Info", "Health Info", ElementType.COMBOBOX, "No Health Problems"),
    ("Any Disability", "Any Disability", ElementType.COMBOBOX, "None"),
    ("Diet", "Diet", ElementType.COMBOBOX, "Non-Veg"),
    ("Height", "Height", ElementType.COMBOBOX, "6.00 / 72 in / 182.9 cm / 1.83 m"),
    ("Weight", "Weight", ElementType.COMBOBOX, "112 Kgs"),
    ("FAI Code", "FAI Code", ElementType.TEXTBOX, "FAI1372615747"),
    ("Father Status", "Father Status", ElementType.COMBOBOX, "Alive"),
    ("Father Name", "Father Name", ElementType.TEXTBOX, "TEST FATHER"),
    ("Mother Status", "Mother Status", ElementType.COMBOBOX, "Alive"),
    ("Mother Name", "Mother Name", ElementType.TEXTBOX, "TEST MOTHER"),
    ("Sister", "Sister", ElementType.COMBOBOX, "1 Sister"),
    ("Brother", "Brother", ElementType.COMBOBOX, "2 Brothers"),
    ("Children Boy", "Children Boy", ElementType.COMBOBOX, "No Boy Baby"),
    ("Children Girl", "Children Girl", ElementType.COMBOBOX, "No Girl Baby"),
    ("ECI Code", "ECI Code", ElementType.TEXTBOX, "ECI1402594794"),
    ("Education", "Education", ElementType.COMBOBOX, "D.Arch"),
    ("Emp Status", "Emp Status", ElementType.COMBOBOX, "Government / Public Sector"),
    ("Annual Income", "Annual Income", ElementType.COMBOBOX, "1 Lakh to 2 Lakh Annually"),
]


def _mpf_mapper() -> SemanticMapper:
    cfg = load_field_mapping(Path("plugins/mpf/field_mapping.json"))
    mapper = SemanticMapper()
    for k, v in cfg.get("aliases", {}).items():
        mapper.aliases.learn(k, v)
    return mapper


def test_all_38_mpf_v73_fields_map_at_100_percent_accuracy() -> None:
    mapper = _mpf_mapper()
    pairs = {src: val for src, _tgt, _et, val in _MPF_V73_38_FIELDS}
    ordered = [src for src, *_ in _MPF_V73_38_FIELDS]
    record = SourceRecord(pairs=pairs, ordered_labels=ordered)
    fields = [
        EditableField(
            element=ScreenElement(
                element_id=f"f{i}",
                type=et,
                label=tgt,
                bbox=BBox(600, 40 + i * 28, 220, 22),
            ),
            offset=(0, 0),
        )
        for i, (_src, tgt, et, _val) in enumerate(_MPF_V73_38_FIELDS)
    ]
    res = mapper.map(record, fields)
    assert res.coverage == 1.0, f"unmapped={res.unmapped_source}, blocked={res.blocked}"
    by_target = {m.target_label: (m.source_label, m.source_value) for m in res.mappings}
    assert by_target["Gender"] == ("Genlder", "Female")
    assert by_target["Cast"] == ("Cast", "Ezhava")
    assert by_target["Sub Cast"] == ("SubCast", "Thiya")
    assert by_target["Date Of Birth"] == ("DOB", "23 December 1988")
    assert by_target["Health Info"] == ("Health Info", "No Health Problems")
    assert by_target["Any Disability"] == ("Any Disability", "None")
    assert by_target["Diet"] == ("Diet", "Non-Veg")
    assert by_target["FAI Code"] == ("FAI Code", "FAI1372615747")


def test_never_shifts_app_no_into_mbi_code_or_full_name_by_geometry() -> None:
    """Even if App No field is absent on the right, App No must NEVER map to
    MBI Code or Full Name just because they sit across from each other."""
    left = [
        UiaNode(name="App No", control_type="Text", rect=BBox(100, 100, 80, 18)),
        UiaNode(name="MBI Code", control_type="Text", rect=BBox(100, 130, 80, 18)),
    ]
    right = [
        UiaNode(name="MBI Code", control_type="Edit", rect=BBox(500, 100, 200, 22)),
        UiaNode(name="Full Name", control_type="Edit", rect=BBox(500, 130, 200, 22)),
    ]
    mappings = build_hybrid_mappings(left, right)
    by_target = {m["target"]: m["source"] for m in mappings}
    assert by_target.get("MBI Code") == "MBI Code"
    assert "Full Name" not in by_target


def test_field_mapping_json_reflects_mpf_v73_widget_types() -> None:
    cfg = load_field_mapping(Path("plugins/mpf/field_mapping.json"))
    fields = cfg["fields"]
    assert fields["Taluk"]["type"] == "textbox"
    assert fields["Sister"]["type"] == "combobox"
    assert fields["Brother"]["type"] == "combobox"
    assert fields["Children Boy"]["type"] == "combobox"
    assert fields["Children Girl"]["type"] == "combobox"
    assert fields["Health Info"]["type"] == "combobox"
    assert fields["Any Disability"]["type"] == "combobox"
    assert fields["Diet"]["type"] == "combobox"
    assert fields["FAI Code"]["type"] == "textbox"
    assert fields["App No"].get("readonly") is True
