"""Source record reading (the "left data panel").

Given a scene, identify the source data region (the panel that shows the
current record - typically the left panel) and extract label/value pairs.
These pairs become the source record that is mapped onto the destination
form's editable fields.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from atlas.core.logging import logger
from atlas.vision.models import ElementType, SceneDescription, ScreenElement

#: Label shapes that identify the record key used for next-record detection.
APP_NUMBER_PATTERNS = re.compile(
    r"(application|app|appl|case|file|record|serial|reference)\s*(no|number|#|id)", re.IGNORECASE
)

#: Structured 5-section MPF v7.3 schema (matches reference video verbatim).
MPF_SECTION_SCHEMA: dict[str, tuple[str, ...]] = {
    "member_basic": (
        "app_no",
        "mbi_code",
        "full_name",
        "gender",
        "dob",
        "marital_status",
        "state",
        "district",
        "taluk",
        "pincode",
        "house_type",
    ),
    "religious_astro": (
        "rai_code",
        "mother_tongue",
        "religion",
        "cast",
        "sub_cast",
        "nakshatra",
        "rashi",
        "pada",
    ),
    "physical_habits": (
        "phi_code",
        "health_info",
        "any_disability",
        "diet",
        "height",
        "weight",
    ),
    "family_information": (
        "fai_code",
        "father_status",
        "father_name",
        "mother_status",
        "mother_name",
        "sister",
        "brother",
        "children_boy",
        "children_girl",
    ),
    "education_career": (
        "eci_code",
        "education",
        "emp_status",
        "annual_income",
    ),
}

#: Normalized source label -> (section_key, field_key) lookup table.
_MPF_LABEL_TO_SCHEMA: dict[str, tuple[str, str]] = {
    "app no": ("member_basic", "app_no"),
    "appno": ("member_basic", "app_no"),
    "application no": ("member_basic", "app_no"),
    "application number": ("member_basic", "app_no"),
    "mbi code": ("member_basic", "mbi_code"),
    "mbi": ("member_basic", "mbi_code"),
    "full name": ("member_basic", "full_name"),
    "fullname": ("member_basic", "full_name"),
    "name": ("member_basic", "full_name"),
    "gender": ("member_basic", "gender"),
    "genlder": ("member_basic", "gender"),
    "sex": ("member_basic", "gender"),
    "dob": ("member_basic", "dob"),
    "date of birth": ("member_basic", "dob"),
    "birth date": ("member_basic", "dob"),
    "marital status": ("member_basic", "marital_status"),
    "state": ("member_basic", "state"),
    "district": ("member_basic", "district"),
    "taluk": ("member_basic", "taluk"),
    "taluka": ("member_basic", "taluk"),
    "pincode": ("member_basic", "pincode"),
    "pin code": ("member_basic", "pincode"),
    "house type": ("member_basic", "house_type"),
    "rai code": ("religious_astro", "rai_code"),
    "rai": ("religious_astro", "rai_code"),
    "mother tongue": ("religious_astro", "mother_tongue"),
    "religion": ("religious_astro", "religion"),
    "cast": ("religious_astro", "cast"),
    "caste": ("religious_astro", "cast"),
    "subcast": ("religious_astro", "sub_cast"),
    "sub cast": ("religious_astro", "sub_cast"),
    "sub caste": ("religious_astro", "sub_cast"),
    "subcaste": ("religious_astro", "sub_cast"),
    "nakshatra": ("religious_astro", "nakshatra"),
    "nakshathra": ("religious_astro", "nakshatra"),
    "rashi": ("religious_astro", "rashi"),
    "raasi": ("religious_astro", "rashi"),
    "rasi": ("religious_astro", "rashi"),
    "pada": ("religious_astro", "pada"),
    "paada": ("religious_astro", "pada"),
    "phi code": ("physical_habits", "phi_code"),
    "phi": ("physical_habits", "phi_code"),
    "health info": ("physical_habits", "health_info"),
    "health information": ("physical_habits", "health_info"),
    "any disability": ("physical_habits", "any_disability"),
    "disability": ("physical_habits", "any_disability"),
    "physical status": ("physical_habits", "any_disability"),
    "diet": ("physical_habits", "diet"),
    "height": ("physical_habits", "height"),
    "weight": ("physical_habits", "weight"),
    "fai code": ("family_information", "fai_code"),
    "fai": ("family_information", "fai_code"),
    "father status": ("family_information", "father_status"),
    "father name": ("family_information", "father_name"),
    "mother status": ("family_information", "mother_status"),
    "mother name": ("family_information", "mother_name"),
    "sister": ("family_information", "sister"),
    "sisters": ("family_information", "sister"),
    "brother": ("family_information", "brother"),
    "brothers": ("family_information", "brother"),
    "children boy": ("family_information", "children_boy"),
    "children girl": ("family_information", "children_girl"),
    "eci code": ("education_career", "eci_code"),
    "eci": ("education_career", "eci_code"),
    "education": ("education_career", "education"),
    "qualification": ("education_career", "education"),
    "emp status": ("education_career", "emp_status"),
    "employment status": ("education_career", "emp_status"),
    "annual income": ("education_career", "annual_income"),
    "income": ("education_career", "annual_income"),
}


def _norm_schema_label(label: str) -> str:
    text = re.sub(r"[^\w\s]", " ", (label or "").lower())
    return re.sub(r"\s+", " ", text).strip()


def structure_mpf_record(record: SourceRecord) -> dict[str, dict[str, str]]:
    """Convert a flat :class:`SourceRecord` into the 5-section MPF JSON structure.

    Preserves exact source values without inventing missing ones (missing fields
    remain ``""``). Unrecognised real pairs are preserved under ``extra`` rather
    than dropped.
    """
    structured: dict[str, dict[str, str]] = {
        section: {key: "" for key in fields}
        for section, fields in MPF_SECTION_SCHEMA.items()
    }
    extra: dict[str, str] = {}
    for label in record.ordered_labels:
        value = (record.pairs.get(label) or "").strip()
        target = _MPF_LABEL_TO_SCHEMA.get(_norm_schema_label(label))
        if target is not None:
            section, key = target
            if value and not structured[section][key]:
                structured[section][key] = value
        elif value:
            extra[label] = value
    if extra:
        structured["extra"] = extra
    return structured


@dataclass
class SourceRecord:
    """A source record: an ordered mapping of label -> value."""

    pairs: dict[str, str] = field(default_factory=dict)
    ordered_labels: list[str] = field(default_factory=list)
    title: str = ""

    @property
    def record_key(self) -> str | None:
        """The value of the application/record number field, if present."""
        for label in self.ordered_labels:
            if APP_NUMBER_PATTERNS.search(label):
                value = self.pairs.get(label)
                if value:
                    return value
        for label, value in self.pairs.items():
            if APP_NUMBER_PATTERNS.search(label) and value:
                return value
        return None

    def __len__(self) -> int:
        return len(self.pairs)

    def get(self, label: str, default: str | None = None) -> str | None:
        return self.pairs.get(label, default)

    def to_structured_sections(self) -> dict[str, dict[str, str]]:
        """Return the 5-section structured MPF record representation."""
        return structure_mpf_record(self)

    def to_dict(self) -> dict:
        return {
            "pairs": dict(self.pairs),
            "ordered_labels": list(self.ordered_labels),
            "title": self.title,
            "record_key": self.record_key,
        }


class LeftPanelSourceExtractor:
    """Extracts and caches a complete multi-section source record from the LEFT panel.

    Strategy hierarchy (fastest reliable channel first):
      1. UIA text/value extraction (``uia_reader``),
      2. local OCR fallback (``ocr_reader``) only when UIA yields no/incomplete values,
      3. optional vision fallback (``vision_reader``).

    When a long left source panel overflows its viewport (e.g. MPF v7.3 needs ~3
    viewports to show all 5 sections), ``extract()`` scrolls the LEFT panel
    independently via ``scroll_left`` until no new pairs appear (stall detection)
    or ``max_scrolls`` is reached, merges exact values across viewports, and
    caches the finished record by ``record_key`` so neither scrolling nor OCR
    repeats for the same record.
    """

    def __init__(
        self,
        uia_reader: Callable[[], list[tuple[str, str]]] | None = None,
        ocr_reader: Callable[[], list[tuple[str, str]]] | None = None,
        vision_reader: Callable[[], list[tuple[str, str]]] | None = None,
        scroll_left: Callable[[], bool] | None = None,
        max_scrolls: int = 6,
        stall_limit: int = 2,
        min_complete_fields: int = 34,
    ) -> None:
        self._uia_reader = uia_reader
        self._ocr_reader = ocr_reader
        self._vision_reader = vision_reader
        self._scroll_left = scroll_left
        self._max_scrolls = max(0, int(max_scrolls))
        self._stall_limit = max(1, int(stall_limit))
        self._min_complete_fields = max(1, int(min_complete_fields))
        self._cache: dict[str, SourceRecord] = {}
        self.ocr_calls: int = 0
        self.uia_calls: int = 0
        self.scroll_calls: int = 0

    def invalidate(self, record_key: str | None = None) -> None:
        """Clear cached source record(s) when moving to the next record."""
        if record_key is None:
            self._cache.clear()
        else:
            self._cache.pop(record_key, None)

    def cached(self, record_key: str) -> SourceRecord | None:
        return self._cache.get(record_key)

    def extract(self, title: str = "", force: bool = False) -> SourceRecord:
        """Extract all sections from the left panel and cache by record key."""
        from atlas.mapping.uia_map import is_noise_label

        merged: dict[str, str] = {}
        ordered: list[str] = []

        def _absorb(pairs: list[tuple[str, str]]) -> int:
            added = 0
            for raw_label, raw_value in pairs:
                label = re.sub(r"[:：\s]+$", "", (raw_label or "")).strip()
                value = (raw_value or "").strip()
                if not label or is_noise_label(label):
                    continue
                if label not in merged:
                    merged[label] = value
                    ordered.append(label)
                    if value:
                        added += 1
                elif value and not merged[label]:
                    merged[label] = value
                    added += 1
            return added

        def _read_current_viewport() -> int:
            added = 0
            uia_valued = 0
            if self._uia_reader is not None:
                self.uia_calls += 1
                try:
                    uia_pairs = self._uia_reader() or []
                except Exception as exc:
                    logger.debug("left-panel UIA read failed: {}", exc)
                    uia_pairs = []
                uia_valued = sum(1 for _, v in uia_pairs if (v or "").strip())
                added += _absorb(uia_pairs)
            # Only invoke OCR when UIA produced no valued pairs in this viewport.
            if uia_valued == 0 and self._ocr_reader is not None:
                self.ocr_calls += 1
                try:
                    ocr_pairs = self._ocr_reader() or []
                except Exception as exc:
                    logger.debug("left-panel OCR read failed: {}", exc)
                    ocr_pairs = []
                added += _absorb(ocr_pairs)
            if not merged and self._vision_reader is not None:
                try:
                    vis_pairs = self._vision_reader() or []
                except Exception as exc:
                    logger.debug("left-panel vision read failed: {}", exc)
                    vis_pairs = []
                added += _absorb(vis_pairs)
            return added

        _read_current_viewport()
        probe = SourceRecord(pairs=dict(merged), ordered_labels=list(ordered), title=title)
        if not force and probe.record_key and probe.record_key in self._cache:
            return self._cache[probe.record_key]

        # Independently scroll LEFT panel if needed (stop once complete or stalled).
        stalls = 0
        for _ in range(self._max_scrolls):
            valued_count = sum(1 for v in merged.values() if v)
            if valued_count >= self._min_complete_fields:
                break
            if self._scroll_left is None:
                break
            self.scroll_calls += 1
            try:
                moved = bool(self._scroll_left())
            except Exception as exc:
                logger.debug("left-panel scroll failed: {}", exc)
                moved = False
            if not moved:
                break
            added = _read_current_viewport()
            if added == 0:
                stalls += 1
                if stalls >= self._stall_limit:
                    break
            else:
                stalls = 0

        record = SourceRecord(pairs=merged, ordered_labels=ordered, title=title)
        if record.record_key:
            self._cache[record.record_key] = record
        return record


class SourceReader:
    """Extracts a SourceRecord from a scene using the VLM-provided pairs.

    The VLM already annotates each element with ``label`` and ``value``. The
    source panel is the section that contains non-editable, value-bearing
    elements (typically the left panel). Elements are collected in visual
    order so the record preserves field order.
    """

    def __init__(self) -> None:
        self._cache: dict[str, SourceRecord] = {}

    def read(self, scene: SceneDescription) -> SourceRecord:
        if not scene.elements:
            return SourceRecord(title=scene.window_title)

        key = self._scene_key(scene)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        pairs: dict[str, str] = {}
        ordered: list[str] = []

        # 1) Prefer label/value pairs on non-editable elements in the source
        #    panel (tagged by a plugin, e.g. the MPF left panel).
        source_elements = [
            e
            for e in sorted(scene.elements, key=lambda e: _element_order(e))
            if not e.editable and e.section in {"source", "left", "data"}
        ]
        for element in source_elements:
            label = self._clean_label(element)
            value = self._clean_value(element)
            if label and value is not None and label not in pairs:
                pairs[label] = value
                ordered.append(label)

        # 2) General fallback: any non-editable label/value element.
        if not pairs:
            for element in sorted(scene.elements, key=lambda e: _element_order(e)):
                if element.editable:
                    continue
                label = self._clean_label(element)
                value = self._clean_value(element)
                if label and value is not None and label not in pairs:
                    pairs[label] = value
                    ordered.append(label)

        # 3) Final fallback: LABEL elements that were assigned a value by the VLM.
        if not pairs:
            for element in sorted(scene.elements, key=lambda e: _element_order(e)):
                if element.type == ElementType.LABEL and element.value:
                    label = self._clean_label(element)
                    if label and label not in pairs:
                        pairs[label] = element.value.strip()
                        ordered.append(label)

        record = SourceRecord(pairs=pairs, ordered_labels=ordered, title=scene.window_title)
        self._cache[key] = record
        if record.record_key:
            logger.debug("source record key: {}", record.record_key)
        return record

    @staticmethod
    def _clean_label(element: ScreenElement) -> str:
        label = element.label or element.name or ""
        label = re.sub(r"[:：\s]+$", "", label).strip()
        return label

    @staticmethod
    def _clean_value(element: ScreenElement) -> str | None:
        value = element.value
        if value is None:
            return None
        value = str(value).strip()
        return value if value else None

    @staticmethod
    def _scene_key(scene: SceneDescription) -> str:
        digest = hashlib.md5()
        for element in sorted(scene.elements, key=lambda e: e.element_id):
            digest.update(
                f"{element.element_id}|{element.type.value}|{element.label}|{element.value}|{element.bbox}".encode(
                    "utf-8", errors="replace"
                )
            )
        return digest.hexdigest()


def _element_order(element: ScreenElement) -> tuple[int, int]:
    bbox = element.bbox
    if bbox is None:
        return (10**9, 10**9)
    return (bbox.top, bbox.left)


__all__ = [
    "SourceRecord",
    "SourceReader",
    "LeftPanelSourceExtractor",
    "MPF_SECTION_SCHEMA",
    "structure_mpf_record",
    "APP_NUMBER_PATTERNS",
]
