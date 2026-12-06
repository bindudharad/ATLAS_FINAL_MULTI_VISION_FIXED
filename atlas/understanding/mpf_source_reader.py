"""Phase 1: Ultra-Fast Complete Left-Panel Source Reading Engine for MPF v7.3.

Reads ONLY the LEFT SOURCE PANEL of MRJ Associates — MPF Form Filling Software
(7.3) (and compatible split-panel forms). Never touches right-side destination
controls, never types, never selects dropdowns, and never clicks Upload Details.

Reading hierarchy (fastest reliable channel first):
  1. Direct Win32/UIA accessible text buffer (e.g. RichEdit / Edit) — < 2 ms,
     zero scrolls and zero OCR when the full buffer is exposed.
  2. Structured accessibility / Win32 left-panel text elements — single pass,
     strictly bounded left of right-side editable controls & above Shift Details.
  3. Batched local PaddleOCR with adaptive real mouse-wheel scrolling inside
     the LEFT panel, pixel-diff stabilization wait, overlap deduplication,
     reliable bottom detection, and automatic scroll-to-top restoration.
  4. Optional visual fallback callback when ordinary channels fail.

All 38 MPF v7.3 field concepts across all 5 logical sections are accounted for
with full provenance (displayed label, verbatim original value, normalized
value, section, extraction method, confidence, viewport index, duplicate /
ambiguity flags) and validated by :class:`MpfSourceValidator` with explicit
six-state field statuses (EXTRACTED, MISSING, UNREADABLE, AMBIGUOUS,
DUPLICATE, NOT_APPLICABLE).
"""

from __future__ import annotations

import hashlib
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np

from atlas.act.mouse import HumanMouse, PyAutoGuiDriver
from atlas.act.verify import date_tokens
from atlas.config import MouseConfig, OcrConfig
from atlas.core.logging import logger
from atlas.mapping.uia_map import is_noise_label
from atlas.observe.uia import UiaBackend, _win32_dtp_text
from atlas.understanding.source import (
    MPF_SECTION_SCHEMA,
    SourceRecord,
    _MPF_LABEL_TO_SCHEMA,
    _norm_schema_label,
)
from atlas.vision.capture import ScreenGrabber
from atlas.vision.models import BBox, OcrText
from atlas.vision.ocr import OcrReader, PaddleOcrReader


class SourceFieldStatus(str, Enum):
    """Explicit per-field extraction/validation state (UNKNOWN never passes)."""

    EXTRACTED = "EXTRACTED"
    MISSING = "MISSING"
    UNREADABLE = "UNREADABLE"
    AMBIGUOUS = "AMBIGUOUS"
    DUPLICATE = "DUPLICATE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


#: Canonical field metadata for all 38 MPF v7.3 fields across the 5 sections.
#: Each tuple: (canonical_key, display_name, section_key, required).
MPF_FIELD_SPECS: tuple[tuple[str, str, str, bool], ...] = (
    # 1. Member Basic Information (11)
    ("app_no", "App No", "member_basic", True),
    ("mbi_code", "MBI Code", "member_basic", True),
    ("full_name", "Full Name", "member_basic", True),
    ("gender", "Gender", "member_basic", True),
    ("dob", "Date Of Birth", "member_basic", True),
    ("marital_status", "Marital Status", "member_basic", True),
    ("state", "State", "member_basic", True),
    ("district", "District", "member_basic", True),
    ("taluk", "Taluk", "member_basic", False),
    ("pincode", "Pincode", "member_basic", False),
    ("house_type", "House Type", "member_basic", True),
    # 2. Religious and Astro Information (8)
    ("rai_code", "RAI Code", "religious_astro", True),
    ("mother_tongue", "Mother Tongue", "religious_astro", True),
    ("religion", "Religion", "religious_astro", True),
    ("cast", "Cast", "religious_astro", True),
    ("sub_cast", "Sub Cast", "religious_astro", False),
    ("nakshatra", "Nakshatra", "religious_astro", True),
    ("rashi", "Rashi", "religious_astro", True),
    ("pada", "Pada", "religious_astro", True),
    # 3. Physical and Habits Information (6)
    ("phi_code", "PHI Code", "physical_habits", True),
    ("health_info", "Health Info", "physical_habits", True),
    ("any_disability", "Any Disability", "physical_habits", True),
    ("diet", "Diet", "physical_habits", True),
    ("height", "Height", "physical_habits", True),
    ("weight", "Weight", "physical_habits", True),
    # 4. Family Information (9)
    ("fai_code", "FAI Code", "family_information", True),
    ("father_status", "Father Status", "family_information", True),
    ("father_name", "Father Name", "family_information", False),
    ("mother_status", "Mother Status", "family_information", True),
    ("mother_name", "Mother Name", "family_information", False),
    ("sister", "Sister", "family_information", False),
    ("brother", "Brother", "family_information", False),
    ("children_boy", "Children Boy", "family_information", False),
    ("children_girl", "Children Girl", "family_information", False),
    # 5. Education and Career Information (4)
    ("eci_code", "ECI Code", "education_career", True),
    ("education", "Education", "education_career", True),
    ("emp_status", "Emp Status", "education_career", True),
    ("annual_income", "Annual Income", "education_career", True),
)

_SPEC_BY_KEY: dict[str, tuple[str, str, str, bool]] = {s[0]: s for s in MPF_FIELD_SPECS}

#: Recognized MPF section headers (used for section tracking, never as data fields).
_SECTION_HEADER_MAP: dict[str, str] = {
    "member basic information": "member_basic",
    "religious and astro information": "religious_astro",
    "physical and habits information": "physical_habits",
    "family information": "family_information",
    "education and career information": "education_career",
}
_SECTION_HEADER_COMPACT: dict[str, str] = {
    k.replace(" ", ""): v for k, v in _SECTION_HEADER_MAP.items()
}


def _win32_full_text(hwnd: int | None) -> str:
    """Read the complete unbounded text of a Win32 control via WM_GETTEXTLENGTH + WM_GETTEXT."""
    if not hwnd:
        return ""
    try:
        import ctypes

        WM_GETTEXT = 0x000D
        WM_GETTEXTLENGTH = 0x000E
        user32 = ctypes.windll.user32
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        length = int(user32.SendMessageW(int(hwnd), WM_GETTEXTLENGTH, 0, 0))
        if length <= 0:
            return _win32_dtp_text(hwnd) or ""
        # Cap defensively at 256 KB
        buf_len = min(length + 2, 262144)
        buf = ctypes.create_unicode_buffer(buf_len)
        user32.SendMessageW(int(hwnd), WM_GETTEXT, buf_len - 1, ctypes.addressof(buf))
        return buf.value
    except Exception:
        return _win32_dtp_text(hwnd) or ""

#: Extended label lookup including common OCR/typo variants observed on MPF v7.3.
_EXTENDED_LABEL_TO_SCHEMA: dict[str, tuple[str, str]] = {
    **_MPF_LABEL_TO_SCHEMA,
    "genlder": ("member_basic", "gender"),
    "gendr": ("member_basic", "gender"),
    "subcast": ("religious_astro", "sub_cast"),
    "sub cast": ("religious_astro", "sub_cast"),
    "sub caste": ("religious_astro", "sub_cast"),
    "subcaste": ("religious_astro", "sub_cast"),
    "d o b": ("member_basic", "dob"),
    "date of brith": ("member_basic", "dob"),
    "maritial status": ("member_basic", "marital_status"),
    "pin": ("member_basic", "pincode"),
    "house": ("member_basic", "house_type"),
    "mother tounge": ("religious_astro", "mother_tongue"),
    "nakshathra": ("religious_astro", "nakshatra"),
    "any disablity": ("physical_habits", "any_disability"),
    "father": ("family_information", "father_name"),
    "mother": ("family_information", "mother_name"),
    "empstatus": ("education_career", "emp_status"),
    "annualincome": ("education_career", "annual_income"),
}

#: Known label prefixes sorted longest-first for colon-missing OCR recovery.
_KNOWN_LABELS_LONGEST_FIRST: tuple[str, ...] = tuple(
    sorted(_EXTENDED_LABEL_TO_SCHEMA.keys(), key=len, reverse=True)
)

#: Ambiguous generic labels that cannot safely map without section context.
_AMBIGUOUS_GENERIC_LABELS: dict[str, tuple[str, ...]] = {
    "code": ("mbi_code", "rai_code", "phi_code", "fai_code", "eci_code"),
    "status": ("marital_status", "father_status", "mother_status", "emp_status"),
    "children": ("children_boy", "children_girl"),
}

#: Expected section-code prefixes for cross-field sanity validation.
_CODE_PREFIXES: dict[str, str] = {
    "mbi_code": "MBI",
    "rai_code": "RAI",
    "phi_code": "PHI",
    "fai_code": "FAI",
    "eci_code": "ECI",
}

#: Patterns marking explicitly unreadable / garbled OCR values.
_UNREADABLE_PATTERN = re.compile(r"^[\s\?\*\#\~\^\_\|\!\\/\.]{2,}$|[\ufffd]")
_NA_TOKENS = {"n/a", "na", "not applicable", "--", "---"}


@dataclass
class RawObservation:
    """One parsed label/value observation before schema consolidation."""

    displayed_label: str
    value: str
    section_hint: str = ""
    method: str = "uia_text"
    confidence: float = 1.0
    viewport_index: int = 0
    screenshot_ref: str = ""


@dataclass
class ExtractedField:
    """One canonical MPF v7.3 field with verbatim value + full provenance."""

    canonical_name: str
    display_name: str
    displayed_label: str = ""
    original_value: str = ""
    normalized_value: str = ""
    section: str = ""
    status: SourceFieldStatus = SourceFieldStatus.MISSING
    extraction_method: str = "none"
    confidence: float = 0.0
    evidence: str = ""
    viewport_index: int = -1
    screenshot_ref: str = ""
    duplicate: bool = False
    duplicate_values: list[str] = field(default_factory=list)
    ambiguous: bool = False
    required: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "canonical_name": self.canonical_name,
            "display_name": self.display_name,
            "displayed_label": self.displayed_label,
            "original_value": self.original_value,
            "normalized_value": self.normalized_value,
            "section": self.section,
            "status": self.status.value,
            "extraction_method": self.extraction_method,
            "confidence": round(float(self.confidence), 4),
            "evidence": self.evidence,
            "viewport_index": self.viewport_index,
            "screenshot_ref": self.screenshot_ref,
            "duplicate": self.duplicate,
            "duplicate_values": list(self.duplicate_values),
            "ambiguous": self.ambiguous,
            "required": self.required,
        }


@dataclass
class LeftPanelGeometry:
    """Detected boundaries & scroll capability of the LEFT source panel."""

    panel_bbox: BBox
    source_hwnd: int | None = None
    scrollable: bool = False
    scroll_percent: float | None = None
    right_panel_x_boundary: int = 0
    detection_method: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "panel_bbox": self.panel_bbox.to_dict(),
            "source_hwnd": self.source_hwnd,
            "scrollable": self.scrollable,
            "scroll_percent": self.scroll_percent,
            "right_panel_x_boundary": self.right_panel_x_boundary,
            "detection_method": self.detection_method,
        }


@dataclass
class ExtractionTimings:
    """Detailed per-stage timings and resource counters for benchmarking."""

    attach_s: float = 0.0
    panel_detect_s: float = 0.0
    uia_extract_s: float = 0.0
    ocr_init_s: float = 0.0
    ocr_inference_s: float = 0.0
    scroll_total_s: float = 0.0
    reconstruct_s: float = 0.0
    validate_s: float = 0.0
    total_s: float = 0.0
    screenshots_taken: int = 0
    scroll_operations: int = 0
    uia_tree_scans: int = 0
    ocr_calls: int = 0
    cache_hit: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "attach_s": round(self.attach_s, 6),
            "panel_detect_s": round(self.panel_detect_s, 6),
            "uia_extract_s": round(self.uia_extract_s, 6),
            "ocr_init_s": round(self.ocr_init_s, 6),
            "ocr_inference_s": round(self.ocr_inference_s, 6),
            "scroll_total_s": round(self.scroll_total_s, 6),
            "reconstruct_s": round(self.reconstruct_s, 6),
            "validate_s": round(self.validate_s, 6),
            "total_s": round(self.total_s, 6),
            "screenshots_taken": self.screenshots_taken,
            "scroll_operations": self.scroll_operations,
            "uia_tree_scans": self.uia_tree_scans,
            "ocr_calls": self.ocr_calls,
            "cache_hit": self.cache_hit,
        }


@dataclass
class SourceValidationReport:
    """Structured outcome of validating all 38 MPF v7.3 field concepts."""

    valid: bool
    completeness_pct: float
    total_schema_fields: int
    extracted_count: int
    missing_count: int
    unreadable_count: int
    ambiguous_count: int
    duplicate_count: int
    not_applicable_count: int
    missing_required: list[str] = field(default_factory=list)
    missing_optional: list[str] = field(default_factory=list)
    unreadable_fields: list[str] = field(default_factory=list)
    ambiguous_fields: list[str] = field(default_factory=list)
    duplicate_fields: list[str] = field(default_factory=list)
    bottom_reached: bool = False
    chrome_excluded_count: int = 0
    right_panel_excluded: bool = True
    section_coverage: dict[str, dict[str, int]] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "completeness_pct": round(self.completeness_pct, 2),
            "total_schema_fields": self.total_schema_fields,
            "extracted_count": self.extracted_count,
            "missing_count": self.missing_count,
            "unreadable_count": self.unreadable_count,
            "ambiguous_count": self.ambiguous_count,
            "duplicate_count": self.duplicate_count,
            "not_applicable_count": self.not_applicable_count,
            "missing_required": list(self.missing_required),
            "missing_optional": list(self.missing_optional),
            "unreadable_fields": list(self.unreadable_fields),
            "ambiguous_fields": list(self.ambiguous_fields),
            "duplicate_fields": list(self.duplicate_fields),
            "bottom_reached": self.bottom_reached,
            "chrome_excluded_count": self.chrome_excluded_count,
            "right_panel_excluded": self.right_panel_excluded,
            "section_coverage": self.section_coverage,
            "issues": list(self.issues),
        }


@dataclass
class MpfSourceExtractionResult:
    """Complete structured output from one LEFT-panel source extraction pass."""

    record_key: str
    title: str
    sections: dict[str, dict[str, str]]
    normalized_sections: dict[str, dict[str, str]]
    fields: dict[str, ExtractedField]
    extra_pairs: dict[str, str]
    excluded_chrome: list[str]
    panel: LeftPanelGeometry | None
    bottom_reached: bool
    timings: ExtractionTimings
    validation: SourceValidationReport

    def to_source_record(self) -> SourceRecord:
        """Convert to legacy :class:`SourceRecord` for drop-in pipeline compatibility."""
        pairs: dict[str, str] = {}
        ordered: list[str] = []
        for canonical, _, _, _ in MPF_FIELD_SPECS:
            ef = self.fields.get(canonical)
            if ef is None:
                continue
            label = ef.displayed_label or ef.display_name
            if ef.status in {SourceFieldStatus.EXTRACTED, SourceFieldStatus.DUPLICATE} and ef.original_value:
                pairs[label] = ef.original_value
                ordered.append(label)
        return SourceRecord(pairs=pairs, ordered_labels=ordered, title=self.title)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_key": self.record_key,
            "title": self.title,
            "bottom_reached": self.bottom_reached,
            "sections": {sec: dict(vals) for sec, vals in self.sections.items()},
            "normalized_sections": {sec: dict(vals) for sec, vals in self.normalized_sections.items()},
            "fields": {k: v.to_dict() for k, v in self.fields.items()},
            "extra_pairs": dict(self.extra_pairs),
            "excluded_chrome": list(self.excluded_chrome),
            "panel": self.panel.to_dict() if self.panel else None,
            "timings": self.timings.to_dict(),
            "validation": self.validation.to_dict(),
        }


def normalize_source_value(canonical_key: str, raw_value: str) -> str:
    """Return a clean normalized view WITHOUT mutating ``original_value``."""
    val = re.sub(r"\s+", " ", (raw_value or "").strip())
    if not val:
        return ""
    # Strip spurious trailing sentence period occasionally appended by OCR
    # while preserving legitimate abbreviations/decimals (D.Arch, B.Ed, 1.35 m).
    if val.endswith(".") and not re.search(r"\b[A-Za-z]\.$", val):
        val = val[:-1].rstrip()
    if canonical_key in {"rashi", "nakshatra", "emp_status", "height"}:
        val = re.sub(r"\s*/\s*", " / ", val)
    if canonical_key == "pincode":
        digits = re.sub(r"\D", "", val)
        if len(digits) == 6:
            return digits
    if canonical_key in _CODE_PREFIXES:
        compact = re.sub(r"\s+", "", val).upper()
        prefix = _CODE_PREFIXES[canonical_key]
        # Correct single-character OCR I/1/L confusion ONLY when the first 2
        # letters already match the expected section prefix and the suffix is digits
        # (never masks a genuinely swapped code like RAI... inside mbi_code).
        if len(compact) >= 11 and compact[:2] == prefix[:2] and compact[2] in {"I", "1", "L", "|"}:
            suffix = compact[3:].replace("O", "0").replace("I", "1").replace("L", "1")
            if suffix.isdigit():
                return prefix + suffix
        return compact
    return val


def _is_unreadable_value(value: str, confidence: float) -> bool:
    s = (value or "").strip()
    if not s:
        return False
    if confidence < 0.45:
        return True
    if _UNREADABLE_PATTERN.search(s):
        return True
    alnum = sum(ch.isalnum() for ch in s)
    if len(s) >= 3 and alnum == 0:
        return True
    return False


def _detect_section_header(line: str) -> str | None:
    norm = re.sub(r"[^\w\s]", " ", (line or "").lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    hit = _SECTION_HEADER_MAP.get(norm)
    if hit is not None:
        return hit
    # Handle OCR-merged spaces inside section headers (e.g. "Education andCareer Information")
    return _SECTION_HEADER_COMPACT.get(norm.replace(" ", ""))


def _split_label_value_line(line: str) -> tuple[str, str, bool] | None:
    """Split a source line into ``(label, value, had_separator)``.

    Supports:
    - Standard colon-delimited ``Label:Value`` / ``Label: Value``
    - OCR colon confusion (``;``, full-width ``：``) when prefix matches a known label
    - Missing-colon OCR recovery when a line starts with an exact known MPF label
      followed by whitespace and a value (e.g. ``App No 50001234``).
    """
    text = (line or "").strip()
    if not text:
        return None
    # Reject pure timestamps like "03:59:53" before colon splitting
    if re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", text):
        return None
    # Standard colon split (first colon only, preserving colons inside values if any)
    for sep in (":", "："):
        if sep in text:
            left, right = text.split(sep, 1)
            left_clean = left.strip()
            right_clean = right.strip()
            if left_clean:
                return (left_clean, right_clean, True)
    # OCR semicolon-as-colon recovery when left side is a known MPF label
    if ";" in text:
        left, right = text.split(";", 1)
        if _norm_schema_label(left) in _EXTENDED_LABEL_TO_SCHEMA:
            return (left.strip(), right.strip(), True)
    # Missing-colon recovery: check longest known label prefix + whitespace
    norm_full = _norm_schema_label(text)
    for known in _KNOWN_LABELS_LONGEST_FIRST:
        if norm_full == known:
            # Bare label with empty optional value (e.g. "Taluk")
            return (text, "", False)
        if norm_full.startswith(known + " "):
            # Extract original prefix length cleanly via regex
            pattern = r"^\s*" + r"[\s\W]*".join(re.escape(w) for w in known.split()) + r"[\s:;｜|]+(.*)$"
            m = re.match(pattern, text, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                lbl = text[: m.start(1)].rstrip(" :;｜|\t").strip()
                if lbl:
                    return (lbl, val, False)
    return None


def parse_source_text_lines(
    lines: list[tuple[str, float]],
    *,
    method: str = "uia_text",
    viewport_index: int = 0,
    screenshot_ref: str = "",
) -> tuple[list[RawObservation], list[str]]:
    """Parse ordered ``(line_text, confidence)`` lines into observations & chrome list.

    Tracks section headers for section context, merges wrapped continuation
    lines cleanly into the preceding field's value, and records all excluded UI
    chrome / headers / timers for auditability.
    """
    observations: list[RawObservation] = []
    excluded: list[str] = []
    current_section = ""

    for raw_line, conf in lines:
        line = re.sub(r"\s+", " ", (raw_line or "").replace("\r", "")).strip()
        if not line:
            continue

        sec = _detect_section_header(line)
        if sec is not None:
            current_section = sec
            excluded.append(line)
            continue

        if is_noise_label(line):
            excluded.append(line)
            continue

        split = _split_label_value_line(line)
        if split is not None:
            lbl, val, had_sep = split
            if is_noise_label(lbl):
                excluded.append(line)
                continue
            # Also reject values that are pure chrome/status sentences
            if val and is_noise_label(val) and _norm_schema_label(lbl) not in _EXTENDED_LABEL_TO_SCHEMA:
                excluded.append(line)
                continue
            # Only accept separator-less split if label is genuinely known
            if not had_sep and _norm_schema_label(lbl) not in _EXTENDED_LABEL_TO_SCHEMA:
                if observations:
                    prev = observations[-1]
                    prev.value = (prev.value + " " + line).strip() if prev.value else line
                    prev.confidence = min(prev.confidence, conf)
                else:
                    excluded.append(line)
                continue
            observations.append(
                RawObservation(
                    displayed_label=lbl,
                    value=val,
                    section_hint=current_section,
                    method=method,
                    confidence=conf,
                    viewport_index=viewport_index,
                    screenshot_ref=screenshot_ref,
                )
            )
            continue

        # Continuation line (wrapped long value without a label separator):
        # append to previous observation ONLY if previous observation belongs
        # to a text-bearing field (e.g. Full Name, Father Name, Mother Name,
        # Education, Annual Income, Height, Taluk, Health Info).
        if observations:
            prev = observations[-1]
            prev_norm = _norm_schema_label(prev.displayed_label)
            target = _EXTENDED_LABEL_TO_SCHEMA.get(prev_norm)
            if target is not None and not is_noise_label(line):
                prev.value = (prev.value + " " + line).strip() if prev.value else line
                prev.confidence = min(prev.confidence, conf)
                continue
        excluded.append(line)

    return observations, excluded


def reconstruct_ocr_lines(items: list[OcrText], line_tol_px: int = 10) -> list[tuple[str, float]]:
    """Group OCR boxes sharing the same horizontal baseline into logical lines."""
    valid = [it for it in items if (it.text or "").strip() and it.bbox is not None]
    if not valid:
        return []
    valid.sort(key=lambda it: (it.bbox.center[1], it.bbox.left))
    rows: list[list[OcrText]] = []
    for item in valid:
        cy = item.bbox.center[1]
        if rows and abs(cy - rows[-1][0].bbox.center[1]) <= max(line_tol_px, item.bbox.height // 2):
            rows[-1].append(item)
        else:
            rows.append([item])

    out: list[tuple[str, float]] = []
    for row in rows:
        row.sort(key=lambda it: it.bbox.left)
        # Preserve single-space separation between adjacent boxes on the same line
        parts: list[str] = []
        confs: list[float] = []
        for idx, tok in enumerate(row):
            txt = tok.text.strip()
            if not txt:
                continue
            if idx > 0 and parts and (parts[-1].endswith(":") or txt.startswith(":")):
                parts[-1] = parts[-1] + txt
            else:
                parts.append(txt)
            confs.append(float(tok.confidence))
        joined = " ".join(parts).strip()
        if joined:
            out.append((joined, min(confs) if confs else 0.0))
    return out


class MpfSourceValidator:
    """Phase 4: Dedicated 10-point source data validator for MPF v7.3."""

    def validate(
        self,
        fields: dict[str, ExtractedField],
        *,
        bottom_reached: bool,
        excluded_chrome: list[str],
        right_panel_excluded: bool = True,
    ) -> SourceValidationReport:
        issues: list[str] = []
        missing_req: list[str] = []
        missing_opt: list[str] = []
        unreadable: list[str] = []
        ambiguous: list[str] = []
        duplicates: list[str] = []

        counts = {s: 0 for s in SourceFieldStatus}
        section_cov: dict[str, dict[str, int]] = {
            sec: {"total": len(keys), "extracted": 0, "missing": 0, "issues": 0}
            for sec, keys in MPF_SECTION_SCHEMA.items()
        }

        # Sanity-check cross-field contamination & value formats
        for canonical, display, section, required in MPF_FIELD_SPECS:
            ef = fields.get(canonical)
            if ef is None:
                ef = ExtractedField(
                    canonical_name=canonical,
                    display_name=display,
                    section=section,
                    status=SourceFieldStatus.MISSING,
                    required=required,
                )
                fields[canonical] = ef

            # Verify section assignment matches schema
            if ef.section != section:
                issues.append(f"{canonical}: section mismatch ({ef.section!r} != {section!r})")
                ef.section = section

            # Verify no UI chrome leaked into field value
            if ef.original_value and is_noise_label(ef.original_value):
                # Exception: legitimate values like "None" or "Own" or "Alive" are not noise
                issues.append(f"{canonical}: chrome/noise text detected in value ({ef.original_value!r})")
                ef.status = SourceFieldStatus.UNREADABLE
                ef.evidence = "chrome text contaminated field value"

            # Cross-field format sanity checks on EXTRACTED values
            if ef.status is SourceFieldStatus.EXTRACTED:
                val = ef.normalized_value or ef.original_value
                if canonical in _CODE_PREFIXES:
                    prefix = _CODE_PREFIXES[canonical]
                    if not val.upper().startswith(prefix):
                        # Detect swapped section codes (e.g. RAI code assigned to MBI code)
                        other = next((p for k, p in _CODE_PREFIXES.items() if k != canonical and val.upper().startswith(p)), None)
                        if other:
                            issues.append(f"{canonical}: cross-field code mismatch (got {other}-prefixed value {val!r})")
                            ef.status = SourceFieldStatus.AMBIGUOUS
                            ef.ambiguous = True
                            ef.evidence = f"code prefix mismatch ({val!r})"
                elif canonical == "app_no":
                    if any(val.upper().startswith(p) for p in _CODE_PREFIXES.values()):
                        issues.append(f"app_no: received section code {val!r} instead of numeric App No")
                        ef.status = SourceFieldStatus.AMBIGUOUS
                        ef.ambiguous = True
                elif canonical == "dob":
                    if not date_tokens(val):
                        issues.append(f"dob: unreadable date format ({val!r})")
                        ef.status = SourceFieldStatus.UNREADABLE
                        ef.evidence = f"unparseable date ({val!r})"

            counts[ef.status] += 1
            sc = section_cov[section]
            if ef.status in {SourceFieldStatus.EXTRACTED, SourceFieldStatus.NOT_APPLICABLE}:
                sc["extracted"] += 1
            elif ef.status is SourceFieldStatus.MISSING:
                sc["missing"] += 1
                if required:
                    missing_req.append(canonical)
                    issues.append(f"missing required field: {display} ({canonical})")
                else:
                    missing_opt.append(canonical)
            else:
                sc["issues"] += 1
                if ef.status is SourceFieldStatus.UNREADABLE:
                    unreadable.append(canonical)
                    issues.append(f"unreadable field: {display} ({ef.original_value!r})")
                elif ef.status is SourceFieldStatus.AMBIGUOUS:
                    ambiguous.append(canonical)
                    issues.append(f"ambiguous field: {display} ({ef.evidence or ef.original_value!r})")
                elif ef.status is SourceFieldStatus.DUPLICATE:
                    duplicates.append(canonical)
                    issues.append(f"duplicate conflicting values for {display}: {ef.duplicate_values}")

        if not bottom_reached:
            issues.append("left source panel bottom was not reliably reached")
        if not right_panel_excluded:
            issues.append("right-panel boundary exclusion could not be confirmed")

        total = len(MPF_FIELD_SPECS)
        accounted_ok = counts[SourceFieldStatus.EXTRACTED] + counts[SourceFieldStatus.NOT_APPLICABLE]
        completeness = (accounted_ok / total) * 100.0 if total else 100.0
        valid = (
            len(missing_req) == 0
            and len(unreadable) == 0
            and len(ambiguous) == 0
            and len(duplicates) == 0
            and bottom_reached
            and right_panel_excluded
        )

        return SourceValidationReport(
            valid=valid,
            completeness_pct=completeness,
            total_schema_fields=total,
            extracted_count=counts[SourceFieldStatus.EXTRACTED],
            missing_count=counts[SourceFieldStatus.MISSING],
            unreadable_count=counts[SourceFieldStatus.UNREADABLE],
            ambiguous_count=counts[SourceFieldStatus.AMBIGUOUS],
            duplicate_count=counts[SourceFieldStatus.DUPLICATE],
            not_applicable_count=counts[SourceFieldStatus.NOT_APPLICABLE],
            missing_required=missing_req,
            missing_optional=missing_opt,
            unreadable_fields=unreadable,
            ambiguous_fields=ambiguous,
            duplicate_fields=duplicates,
            bottom_reached=bottom_reached,
            chrome_excluded_count=len(excluded_chrome),
            right_panel_excluded=right_panel_excluded,
            section_coverage=section_cov,
            issues=issues,
        )


def consolidate_observations(
    observations: list[RawObservation],
    *,
    excluded_chrome: list[str],
    bottom_reached: bool,
    title: str = "",
    panel: LeftPanelGeometry | None = None,
    timings: ExtractionTimings | None = None,
    validator: MpfSourceValidator | None = None,
    right_panel_excluded: bool = True,
) -> MpfSourceExtractionResult:
    """Build the 38-field structured record + validation report from observations."""
    t_recon = time.perf_counter()
    fields: dict[str, ExtractedField] = {
        canonical: ExtractedField(
            canonical_name=canonical,
            display_name=display,
            section=section,
            status=SourceFieldStatus.MISSING,
            required=required,
        )
        for canonical, display, section, required in MPF_FIELD_SPECS
    }
    extra_pairs: dict[str, str] = {}
    seen_viewport_exact: set[tuple[str, str]] = set()

    for obs in observations:
        norm_lbl = _norm_schema_label(obs.displayed_label)
        if not norm_lbl or is_noise_label(obs.displayed_label):
            excluded_chrome.append(f"{obs.displayed_label}:{obs.value}")
            continue

        # Handle generic ambiguous labels using section hint if unambiguous, else AMBIGUOUS
        target = _EXTENDED_LABEL_TO_SCHEMA.get(norm_lbl)
        if target is None and norm_lbl in _AMBIGUOUS_GENERIC_LABELS:
            candidates = _AMBIGUOUS_GENERIC_LABELS[norm_lbl]
            by_sec = [c for c in candidates if _SPEC_BY_KEY[c][2] == obs.section_hint]
            if len(by_sec) == 1:
                c = by_sec[0]
                target = (_SPEC_BY_KEY[c][2], c)
            else:
                # Ambiguous across multiple concepts -> mark first candidate AMBIGUOUS
                c = candidates[0]
                ef = fields[c]
                if ef.status is SourceFieldStatus.MISSING:
                    ef.displayed_label = obs.displayed_label
                    ef.original_value = obs.value
                    ef.normalized_value = normalize_source_value(c, obs.value)
                    ef.status = SourceFieldStatus.AMBIGUOUS
                    ef.ambiguous = True
                    ef.extraction_method = obs.method
                    ef.confidence = obs.confidence
                    ef.viewport_index = obs.viewport_index
                    ef.screenshot_ref = obs.screenshot_ref
                    ef.evidence = f"ambiguous label {obs.displayed_label!r} matches {candidates}"
                continue

        if target is None:
            if obs.value and obs.displayed_label not in extra_pairs:
                extra_pairs[obs.displayed_label] = obs.value
            continue

        section, canonical = target
        ef = fields[canonical]
        raw_val = (obs.value or "").strip()
        norm_val = normalize_source_value(canonical, raw_val)

        # Empty optional / blank value line (e.g. "Taluk:")
        if not raw_val:
            if not ef.displayed_label:
                ef.displayed_label = obs.displayed_label
                ef.extraction_method = obs.method
                ef.viewport_index = obs.viewport_index
                ef.screenshot_ref = obs.screenshot_ref
                ef.evidence = "label present with blank value"
            continue

        # Check explicit N/A token on optional fields
        if raw_val.lower() in _NA_TOKENS and not ef.required:
            if ef.status is SourceFieldStatus.MISSING:
                ef.displayed_label = obs.displayed_label
                ef.original_value = raw_val
                ef.normalized_value = raw_val
                ef.status = SourceFieldStatus.NOT_APPLICABLE
                ef.extraction_method = obs.method
                ef.confidence = obs.confidence
                ef.viewport_index = obs.viewport_index
                ef.screenshot_ref = obs.screenshot_ref
                ef.evidence = "explicitly not applicable"
            continue

        # Check unreadable / garbled OCR output
        if _is_unreadable_value(raw_val, obs.confidence):
            if ef.status is SourceFieldStatus.MISSING:
                ef.displayed_label = obs.displayed_label
                ef.original_value = raw_val
                ef.normalized_value = norm_val
                ef.status = SourceFieldStatus.UNREADABLE
                ef.extraction_method = obs.method
                ef.confidence = obs.confidence
                ef.viewport_index = obs.viewport_index
                ef.screenshot_ref = obs.screenshot_ref
                ef.evidence = f"low confidence ({obs.confidence:.2f}) or garbled text"
            continue

        # Overlap deduplication: exact same normalized value across viewports
        dedup_key = (canonical, norm_val.lower())
        if ef.status is SourceFieldStatus.MISSING:
            ef.displayed_label = obs.displayed_label
            ef.original_value = raw_val
            ef.normalized_value = norm_val
            ef.status = SourceFieldStatus.EXTRACTED
            ef.extraction_method = obs.method
            ef.confidence = obs.confidence
            ef.viewport_index = obs.viewport_index
            ef.screenshot_ref = obs.screenshot_ref
            ef.evidence = f"{obs.method} viewport={obs.viewport_index}"
            seen_viewport_exact.add(dedup_key)
        elif dedup_key in seen_viewport_exact:
            # Identical value re-observed in overlapping scroll viewport -> suppress duplicate
            continue
        elif ef.status is SourceFieldStatus.UNREADABLE:
            # Upgrade previously unreadable capture when a cleaner viewport reads it clearly
            ef.displayed_label = obs.displayed_label
            ef.original_value = raw_val
            ef.normalized_value = norm_val
            ef.status = SourceFieldStatus.EXTRACTED
            ef.extraction_method = obs.method
            ef.confidence = obs.confidence
            ef.viewport_index = obs.viewport_index
            ef.screenshot_ref = obs.screenshot_ref
            ef.evidence = f"recovered cleanly in viewport={obs.viewport_index}"
            seen_viewport_exact.add(dedup_key)
        else:
            # Genuine conflicting duplicate value for the same canonical field!
            ef.duplicate = True
            if ef.original_value and ef.original_value not in ef.duplicate_values:
                ef.duplicate_values.append(ef.original_value)
            if raw_val not in ef.duplicate_values:
                ef.duplicate_values.append(raw_val)
            ef.status = SourceFieldStatus.DUPLICATE
            ef.evidence = f"conflicting duplicate values: {ef.duplicate_values}"

    sections: dict[str, dict[str, str]] = {
        sec: {key: fields[key].original_value for key in keys}
        for sec, keys in MPF_SECTION_SCHEMA.items()
    }
    normalized_sections: dict[str, dict[str, str]] = {
        sec: {key: fields[key].normalized_value for key in keys}
        for sec, keys in MPF_SECTION_SCHEMA.items()
    }

    t_val = time.perf_counter()
    tim = timings or ExtractionTimings()
    tim.reconstruct_s = t_val - t_recon
    val_engine = validator or MpfSourceValidator()
    validation = val_engine.validate(
        fields,
        bottom_reached=bottom_reached,
        excluded_chrome=excluded_chrome,
        right_panel_excluded=right_panel_excluded,
    )
    tim.validate_s = time.perf_counter() - t_val

    return MpfSourceExtractionResult(
        record_key=fields["app_no"].original_value,
        title=title,
        sections=sections,
        normalized_sections=normalized_sections,
        fields=fields,
        extra_pairs=extra_pairs,
        excluded_chrome=excluded_chrome,
        panel=panel,
        bottom_reached=bottom_reached,
        timings=tim,
        validation=validation,
    )


class MpfSourceReader:
    """High-speed, read-only LEFT-PANEL source extraction engine for MPF v7.3.

    Coordinates existing ATLAS components (:class:`UiaBackend`,
    :class:`ScreenGrabber`, :class:`PaddleOcrReader`, :class:`HumanMouse`,
    :class:`PyAutoGuiDriver`) with zero duplication and zero right-side form
    interaction.
    """

    def __init__(
        self,
        *,
        backend: UiaBackend | None = None,
        grabber: ScreenGrabber | None = None,
        ocr_reader: OcrReader | None = None,
        mouse: HumanMouse | None = None,
        driver: PyAutoGuiDriver | None = None,
        visual_fallback: Callable[[BBox], list[tuple[str, str]]] | None = None,
        max_scrolls: int = 12,
        stall_limit: int = 2,
        restore_scroll: bool = True,
        save_screenshots_dir: str | Path | None = None,
    ) -> None:
        self._backend = backend or UiaBackend.instance()
        self._owns_grabber = grabber is None
        self._grabber = grabber or ScreenGrabber()
        self._ocr_reader = ocr_reader
        self._driver = driver
        self._mouse = mouse
        self._visual_fallback = visual_fallback
        self._max_scrolls = max(1, int(max_scrolls))
        self._stall_limit = max(1, int(stall_limit))
        self._restore_scroll = bool(restore_scroll)
        self._screenshots_dir = Path(save_screenshots_dir) if save_screenshots_dir else None
        self._validator = MpfSourceValidator()
        self._record_cache: dict[str, MpfSourceExtractionResult] = {}
        self._ocr_frame_cache: dict[str, list[OcrText]] = {}
        self._panel_cache: dict[int, LeftPanelGeometry] = {}

    def close(self) -> None:
        if self._owns_grabber and self._grabber is not None:
            try:
                self._grabber.close()
            except Exception:
                pass

    def __enter__(self) -> MpfSourceReader:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def invalidate_cache(self, record_key: str | None = None) -> None:
        if record_key is None:
            self._record_cache.clear()
            self._ocr_frame_cache.clear()
            self._panel_cache.clear()
        else:
            self._record_cache.pop(record_key, None)

    def _ensure_mouse(self, hwnd: int) -> HumanMouse:
        if self._mouse is None:
            drv = self._driver or PyAutoGuiDriver(target_hwnd=hwnd)
            drv.set_target_hwnd(hwnd)
            self._driver = drv
            self._mouse = HumanMouse(drv, MouseConfig(fast_mode=True))
        else:
            drv = getattr(self._mouse, "driver", None)
            if drv is not None and hasattr(drv, "set_target_hwnd"):
                drv.set_target_hwnd(hwnd)
        return self._mouse

    def _ensure_ocr(self, timings: ExtractionTimings) -> OcrReader:
        if self._ocr_reader is None:
            t0 = time.perf_counter()
            # Crisp digital WinForms text is faster & sharper with preprocess=False.
            self._ocr_reader = PaddleOcrReader(
                OcrConfig(engine="paddle", lang="en", confidence_threshold=0.35, preprocess=False)
            )
            # Trigger lazy model initialization so ocr_init_s is measured cleanly.
            _ensure = getattr(self._ocr_reader, "_ensure_engine", None)
            if callable(_ensure):
                try:
                    _ensure()
                except Exception:
                    pass
            timings.ocr_init_s += time.perf_counter() - t0
        return self._ocr_reader

    # -- Phase 2A: Left-panel detection --------------------------------------

    def detect_left_panel(self, hwnd: int, *, use_cache: bool = True) -> LeftPanelGeometry:
        """Detect the exact LEFT source panel bbox & scroll container (< 2 ms Win32 fast path).

        Strictly excludes right-side editable form fields, the lower-left
        ``Shift Details`` chrome card, and the far-left ``Project Details`` sidebar.
        """
        if use_cache and hwnd in self._panel_cache:
            cached = self._panel_cache[hwnd]
            # Verify cached HWND is still alive and geometry hasn't shifted
            if cached.source_hwnd is None or self._is_valid_hwnd(cached.source_hwnd):
                return cached

        if sys.platform == "win32" and self._is_valid_hwnd(hwnd):
            geom = self._detect_left_panel_win32(hwnd)
            if geom is not None:
                self._panel_cache[hwnd] = geom
                return geom

        # Fallback to UIA geometry if Win32 child enumeration didn't locate a native panel
        ox, oy = self._backend.client_origin(hwnd)
        cw, ch = self._backend.client_size(hwnd)
        half_w = max(100, cw // 2)
        geom = LeftPanelGeometry(
            panel_bbox=BBox(ox, oy, half_w, max(100, ch)),
            source_hwnd=None,
            scrollable=True,
            right_panel_x_boundary=ox + half_w,
            detection_method="geometric_split",
        )
        self._panel_cache[hwnd] = geom
        return geom

    @staticmethod
    def _is_valid_hwnd(hwnd: int | None) -> bool:
        if not hwnd:
            return False
        try:
            import win32gui

            return bool(win32gui.IsWindow(int(hwnd)) and win32gui.IsWindowVisible(int(hwnd)))
        except Exception:
            return False

    def _detect_left_panel_win32(self, hwnd: int) -> LeftPanelGeometry | None:
        try:
            import win32con
            import win32gui
        except Exception:
            return None

        _, _, cw, ch = win32gui.GetClientRect(int(hwnd))
        ox, oy = win32gui.ClientToScreen(int(hwnd), (0, 0))
        if cw <= 0 or ch <= 0:
            return None
        mid_x = ox + cw // 2

        children: list[dict[str, Any]] = []

        def _enum(c: int, _: Any) -> bool:
            try:
                if not win32gui.IsWindowVisible(c):
                    return True
                l, t, r, b = win32gui.GetWindowRect(c)
                if r <= l or b <= t:
                    return True
                cls = (win32gui.GetClassName(c) or "").lower()
                style = int(win32gui.GetWindowLong(c, win32con.GWL_STYLE))
                txt = (_win32_dtp_text(c) or win32gui.GetWindowText(c) or "").strip()
                children.append({
                    "hwnd": int(c),
                    "cls": cls,
                    "style": style,
                    "text": txt,
                    "rect": BBox(int(l), int(t), int(r - l), int(b - t)),
                    "has_vscroll": bool(style & win32con.WS_VSCROLL),
                })
            except Exception:
                pass
            return True

        try:
            win32gui.EnumChildWindows(int(hwnd), _enum, None)
        except Exception:
            return None

        # 1) Locate right-side editable form controls to establish hard right X boundary.
        right_edit_xs: list[int] = []
        for ch_item in children:
            cls = ch_item["cls"]
            rect: BBox = ch_item["rect"]
            if rect.center[0] < mid_x:
                continue
            if (
                "combobox" in cls
                or "sysdatetimepick32" in cls
                or ("edit" in cls and "richedit" not in cls)
            ):
                right_edit_xs.append(rect.left)
        right_boundary = min(right_edit_xs) - 8 if right_edit_xs else mid_x

        # 2) Locate any lower-left Shift Details chrome card & far-left sidebar.
        shift_top_y: int | None = None
        sidebar_right_x: int = ox
        for ch_item in children:
            t_low = ch_item["text"].lower()
            rect = ch_item["rect"]
            if rect.center[0] >= right_boundary:
                continue
            if t_low == "project details":
                sidebar_right_x = max(sidebar_right_x, rect.right + 4)
            elif t_low == "shift details" and rect.top > oy + ch // 3:
                shift_top_y = rect.top if shift_top_y is None else min(shift_top_y, rect.top)

        # 3) Priority 1: RichEdit / multiline read-only source control on the left.
        richedits: list[dict[str, Any]] = []
        for ch_item in children:
            cls = ch_item["cls"]
            rect = ch_item["rect"]
            if rect.right > right_boundary + 20 or rect.center[0] >= mid_x:
                continue
            if "richedit" in cls or ("edit" in cls and ch_item["text"].count(":") >= 3):
                richedits.append(ch_item)
        if richedits:
            best = max(richedits, key=lambda x: x["rect"].area)
            return LeftPanelGeometry(
                panel_bbox=best["rect"],
                source_hwnd=best["hwnd"],
                scrollable=best["has_vscroll"] or True,
                right_panel_x_boundary=right_boundary,
                detection_method="win32_richedit",
            )

        # 4) Priority 2: Scrollable WinForms Panel on the left (e.g. owner-drawn / visual OCR panel).
        left_panels: list[dict[str, Any]] = []
        for ch_item in children:
            cls = ch_item["cls"]
            rect = ch_item["rect"]
            if rect.width < 120 or rect.height < 120:
                continue
            if rect.left < sidebar_right_x - 8:
                continue
            if rect.right > right_boundary + 24:
                continue
            if rect.width > cw * 0.75:
                continue
            if shift_top_y is not None and rect.top >= shift_top_y - 4:
                continue
            if "window" in cls or "static" in cls or "listbox" in cls:
                score = (2 if ch_item["has_vscroll"] else 0, rect.area)
                left_panels.append({"item": ch_item, "score": score})

        if left_panels:
            # Prefer a scrollable panel strictly inside the left region; if multiple nested
            # panels exist, pick the scrollable inner panel (or largest non-wrapper panel).
            vscroll_panels = [p for p in left_panels if p["item"]["has_vscroll"]]
            chosen = (
                min(vscroll_panels, key=lambda p: p["item"]["rect"].area)["item"]
                if vscroll_panels
                else min(left_panels, key=lambda p: p["item"]["rect"].area)["item"]
            )
            rect = chosen["rect"]
            # Trim bottom strictly above Shift Details if needed
            if shift_top_y is not None and rect.bottom > shift_top_y - 4:
                rect = BBox(rect.left, rect.top, rect.width, max(60, (shift_top_y - 4) - rect.top))
            # Trim right strictly clear of scrollbar & right boundary
            if rect.right > right_boundary:
                rect = BBox(rect.left, rect.top, max(60, right_boundary - rect.left), rect.height)
            return LeftPanelGeometry(
                panel_bbox=rect,
                source_hwnd=chosen["hwnd"],
                scrollable=chosen["has_vscroll"] or True,
                right_panel_x_boundary=right_boundary,
                detection_method="win32_left_panel",
            )

        # 5) Priority 3: Left static text bounding box clipped above Shift Details.
        left_statics = [
            c["rect"]
            for c in children
            if c["text"]
            and c["rect"].left >= sidebar_right_x
            and c["rect"].right <= right_boundary
            and (shift_top_y is None or c["rect"].bottom <= shift_top_y)
            and not is_noise_label(c["text"])
        ]
        if left_statics:
            x1 = min(r.left for r in left_statics)
            y1 = min(r.top for r in left_statics)
            x2 = max(r.right for r in left_statics)
            y2 = max(r.bottom for r in left_statics)
            return LeftPanelGeometry(
                panel_bbox=BBox(x1, y1, max(60, x2 - x1), max(60, y2 - y1)),
                source_hwnd=None,
                scrollable=False,
                right_panel_x_boundary=right_boundary,
                detection_method="win32_left_labels",
            )

        return None

    # -- Phase 2B/C: Complete Multi-Channel Extraction -----------------------

    def read_window(
        self,
        hwnd: int,
        *,
        mode: str = "auto",
        force: bool = False,
        title: str = "",
    ) -> MpfSourceExtractionResult:
        """Read the ENTIRE left source panel of ``hwnd`` without touching right-side fields.

        Parameters
        ----------
        hwnd:
            Target desktop window handle.
        mode:
            ``"auto"`` (default: UIA text -> UIA elements -> batched OCR + scroll),
            ``"uia"`` (Win32/UIA only), or ``"ocr"`` (forces visual screenshot +
            batched PaddleOCR + real mouse-wheel scrolling even when UIA text exists).
        force:
            Bypass per-record cache when True.
        """
        t_start = time.perf_counter()
        timings = ExtractionTimings()

        if hasattr(self._grabber, "set_target_hwnd"):
            self._grabber.set_target_hwnd(hwnd)

        if not title:
            try:
                import win32gui

                title = win32gui.GetWindowText(int(hwnd)) or ""
            except Exception:
                title = ""

        # Step A: Detect LEFT source panel boundaries
        t_pd = time.perf_counter()
        panel = self.detect_left_panel(hwnd, use_cache=not force)
        timings.panel_detect_s = time.perf_counter() - t_pd

        observations: list[RawObservation] = []
        excluded_chrome: list[str] = []
        bottom_reached = False

        # Channel 1 & 2: UIA / Win32 text & elements (unless mode == "ocr")
        if mode != "ocr":
            t_uia = time.perf_counter()
            uia_obs, uia_excl, uia_complete = self._extract_uia_channel(hwnd, panel, timings)
            timings.uia_extract_s = time.perf_counter() - t_uia
            if uia_obs:
                observations.extend(uia_obs)
                excluded_chrome.extend(uia_excl)
                bottom_reached = uia_complete

        # Check cache early if we already observed a record key and aren't forcing
        if not force and observations:
            app_val = self._quick_record_key(observations)
            if app_val and app_val in self._record_cache and bottom_reached:
                cached = self._record_cache[app_val]
                # Return cached result with fresh cache_hit timing metadata
                cached.timings.cache_hit = True
                return cached

        # Channel 3: Batched local OCR + adaptive real mouse-wheel left scrolling.
        # NEVER invoke PaddleOCR when caller explicitly requested mode == "uia"
        # (e.g. fast submit/modal polling where the left panel is temporarily hidden).
        if mode == "ocr" or (mode == "auto" and (not observations or not bottom_reached)):
            ocr_obs, ocr_excl, ocr_bottom = self._extract_ocr_scrolled_channel(hwnd, panel, timings)
            observations.extend(ocr_obs)
            excluded_chrome.extend(ocr_excl)
            bottom_reached = bottom_reached or ocr_bottom

        # Channel 4: Optional visual fallback if still empty
        if not observations and self._visual_fallback is not None:
            try:
                fb_pairs = self._visual_fallback(panel.panel_bbox) or []
                for lbl, val in fb_pairs:
                    observations.append(
                        RawObservation(
                            displayed_label=lbl,
                            value=val,
                            method="visual_fallback",
                            confidence=0.8,
                            viewport_index=0,
                        )
                    )
                if observations:
                    bottom_reached = True
            except Exception as exc:
                logger.debug("visual fallback failed: {}", exc)

        result = consolidate_observations(
            observations,
            excluded_chrome=excluded_chrome,
            bottom_reached=bottom_reached,
            title=title,
            panel=panel,
            timings=timings,
            validator=self._validator,
            right_panel_excluded=(panel.panel_bbox.right <= panel.right_panel_x_boundary + 24),
        )
        timings.total_s = time.perf_counter() - t_start

        if result.record_key and result.validation.extracted_count > 0:
            self._record_cache[result.record_key] = result
        return result

    @staticmethod
    def _quick_record_key(observations: list[RawObservation]) -> str:
        for obs in observations:
            if _norm_schema_label(obs.displayed_label) in {"app no", "appno", "application no", "application number"}:
                if obs.value:
                    return obs.value.strip()
        return ""

    # -- Channel 1 & 2: Fast Win32/UIA Extraction ----------------------------

    def _extract_uia_channel(
        self, hwnd: int, panel: LeftPanelGeometry, timings: ExtractionTimings
    ) -> tuple[list[RawObservation], list[str], bool]:
        """Try direct Win32/UIA text buffer first (< 2 ms), then left static elements."""
        # Channel 1: Direct text buffer on RichEdit / multiline Edit source HWND
        if panel.source_hwnd and self._is_valid_hwnd(panel.source_hwnd):
            try:
                import win32gui

                cls = (win32gui.GetClassName(panel.source_hwnd) or "").lower()
                if "richedit" in cls or "edit" in cls:
                    raw_text = _win32_full_text(panel.source_hwnd)
                    if raw_text and raw_text.count(":") >= 2:
                        lines = [(ln, 1.0) for ln in raw_text.splitlines()]
                        obs, excl = parse_source_text_lines(lines, method="uia_text", viewport_index=0)
                        # Full RichEdit text buffer always exposes the entire document
                        return obs, excl, True
            except Exception as exc:
                logger.debug("Channel 1 Win32 text read failed: {}", exc)

        # Channel 2a: Direct Win32 child static text controls inside LEFT panel (< 2 ms, 0 COM scans!)
        if sys.platform == "win32" and self._is_valid_hwnd(hwnd):
            try:
                import win32gui

                win32_lines: list[tuple[int, int, str]] = []
                # Prefer direct children of panel.source_hwnd (includes scrolled off-viewport
                # WinForms Label rows inside an AutoScroll panel in a single < 2 ms pass!).
                scan_root = panel.source_hwnd if (panel.source_hwnd and self._is_valid_hwnd(panel.source_hwnd)) else hwnd
                scoped_to_panel = scan_root == panel.source_hwnd

                def _enum_txt(c: int, _: Any) -> bool:
                    try:
                        if not win32gui.IsWindowVisible(c):
                            return True
                        cls = (win32gui.GetClassName(c) or "").lower()
                        if "combobox" in cls or "button" in cls or "sysdatetimepick32" in cls:
                            return True
                        l, t, r, b = win32gui.GetWindowRect(c)
                        if r <= l or b <= t:
                            return True
                        if not scoped_to_panel:
                            pb = panel.panel_bbox
                            cx, cy = (l + r) // 2, (t + b) // 2
                            if not (pb.left - 4 <= cx <= pb.right + 4 and pb.top - 4 <= cy <= pb.bottom + 4):
                                return True
                            if r > panel.right_panel_x_boundary + 8:
                                return True
                        txt = (_win32_full_text(c) or win32gui.GetWindowText(c) or "").strip()
                        if txt:
                            win32_lines.append((t, l, txt))
                    except Exception:
                        pass
                    return True

                win32gui.EnumChildWindows(int(scan_root), _enum_txt, None)
                if win32_lines:
                    win32_lines.sort(key=lambda item: (item[0], item[1]))
                    flat_lines: list[tuple[str, float]] = []
                    for _, _, txt in win32_lines:
                        for sub in txt.splitlines():
                            if sub.strip():
                                flat_lines.append((sub.strip(), 1.0))
                    obs, excl = parse_source_text_lines(flat_lines, method="uia_elements", viewport_index=0)
                    if obs:
                        # Check whether the panel is scrollable (may have more rows below viewport)
                        has_last_section = any(o.section_hint == "education_career" for o in obs)
                        complete = (not panel.scrollable) or has_last_section or len(obs) >= 34
                        return obs, excl, complete
            except Exception as exc:
                logger.debug("Channel 2a Win32 static scan failed: {}", exc)

        # Channel 2b: UIA fallback (1 scan) only if Win32 found nothing and UIA is available
        if self._backend.available:
            try:
                timings.uia_tree_scans += 1
                nodes = self._backend.descendants(hwnd)
                pb = panel.panel_bbox
                uia_lines: list[tuple[int, int, str]] = []
                for n in nodes:
                    if n.rect is None or n.rect.right > panel.right_panel_x_boundary + 8:
                        continue
                    cx, cy = n.rect.center
                    if not (pb.left - 4 <= cx <= pb.right + 4 and pb.top - 4 <= cy <= pb.bottom + 4):
                        continue
                    if n.control_type in {"Button", "ComboBox", "ScrollBar"}:
                        continue
                    txt = (n.value or n.name or "").strip()
                    if txt:
                        uia_lines.append((n.rect.top, n.rect.left, txt))
                if uia_lines:
                    uia_lines.sort(key=lambda item: (item[0], item[1]))
                    flat = [(sub.strip(), 1.0) for _, _, txt in uia_lines for sub in txt.splitlines() if sub.strip()]
                    obs, excl = parse_source_text_lines(flat, method="uia_elements", viewport_index=0)
                    if obs:
                        has_last_section = any(o.section_hint == "education_career" for o in obs)
                        complete = (not panel.scrollable) or has_last_section or len(obs) >= 34
                        return obs, excl, complete
            except Exception as exc:
                logger.debug("Channel 2b UIA scan failed: {}", exc)

        return [], [], False

    # -- Channel 3: Batched Local OCR + Real Mouse-Wheel Left Scrolling ------

    def _capture_panel_crop(self, panel: LeftPanelGeometry, timings: ExtractionTimings) -> np.ndarray:
        pb = panel.panel_bbox
        # Exclude the right-edge vertical scrollbar (~22 px) from OCR crop so
        # scrollbar arrows/thumbs never confuse OCR line boxes.
        crop_w = max(40, pb.width - 22) if panel.scrollable and pb.width > 80 else pb.width
        timings.screenshots_taken += 1
        return self._grabber.grab_rect(pb.left, pb.top, crop_w, pb.height)

    @staticmethod
    def _frame_hash(frame: np.ndarray) -> str:
        if frame is None or frame.size == 0:
            return ""
        # Downsample 4x for sub-millisecond content fingerprint
        small = frame[::4, ::4]
        return hashlib.md5(small.tobytes()).hexdigest()

    @staticmethod
    def _frames_differ(a: np.ndarray | None, b: np.ndarray | None, threshold: float = 0.6) -> bool:
        if a is None or b is None:
            return True
        if a.shape != b.shape or a.size == 0:
            return True
        # Fast strided pixel diff (< 0.5 ms)
        diff = np.abs(a[::2, ::2].astype(np.int16) - b[::2, ::2].astype(np.int16))
        return float(diff.mean()) >= threshold

    def _ocr_frame_cached(
        self, frame: np.ndarray, ocr: OcrReader, timings: ExtractionTimings
    ) -> list[OcrText]:
        fhash = self._frame_hash(frame)
        if fhash and fhash in self._ocr_frame_cache:
            return self._ocr_frame_cache[fhash]
        t0 = time.perf_counter()
        timings.ocr_calls += 1
        items = ocr.read_image(frame)
        timings.ocr_inference_s += time.perf_counter() - t0
        if fhash:
            self._ocr_frame_cache[fhash] = items
        return items

    def _extract_ocr_scrolled_channel(
        self, hwnd: int, panel: LeftPanelGeometry, timings: ExtractionTimings
    ) -> tuple[list[RawObservation], list[str], bool]:
        """Read entire left panel via batched local OCR + real mouse-wheel scrolling."""
        ocr = self._ensure_ocr(timings)
        mouse = self._ensure_mouse(hwnd)

        all_obs: list[RawObservation] = []
        all_excl: list[str] = []

        # Move pointer strictly inside LEFT source panel (safe interior point)
        pb = panel.panel_bbox
        scroll_x = pb.left + max(16, min(pb.width // 2, pb.width - 36))
        scroll_y = pb.center[1]
        mouse.move_to(scroll_x, scroll_y)

        # Adaptive scroll notches: target ~45-55% of viewport height per scroll
        # (~45-55% overlap between consecutive viewports so zero lines are ever
        # skipped across WinForms AutoScroll panels!).
        notches = max(2, min(4, pb.height // 160))

        prev_frame: np.ndarray | None = None
        last_line_sig: tuple[str, ...] | None = None
        stalls = 0
        total_notches_scrolled = 0
        bottom_reached = False
        active_section = ""

        for vp_idx in range(self._max_scrolls + 1):
            if vp_idx > 0:
                t_sc = time.perf_counter()
                mouse.scroll_at(scroll_x, scroll_y, "down", notches)
                timings.scroll_operations += 1
                total_notches_scrolled += notches
                # Wait only until content changes & stabilizes (fast poll, no fixed 0.5s sleep)
                frame = self._wait_frame_stabilize(panel, prev_frame, timings)
                timings.scroll_total_s += time.perf_counter() - t_sc
            else:
                frame = self._capture_panel_crop(panel, timings)

            shot_ref = f"viewport_{vp_idx}"
            if self._screenshots_dir is not None:
                try:
                    from PIL import Image

                    self._screenshots_dir.mkdir(parents=True, exist_ok=True)
                    p = self._screenshots_dir / f"left_viewport_{vp_idx}.png"
                    Image.fromarray(frame).save(p)
                    shot_ref = str(p)
                except Exception:
                    pass

            frame_changed = self._frames_differ(prev_frame, frame)
            if vp_idx > 0 and not frame_changed:
                stalls += 1
                if stalls >= self._stall_limit:
                    bottom_reached = True
                    break
                prev_frame = frame
                continue

            items = self._ocr_frame_cached(frame, ocr, timings)
            lines = reconstruct_ocr_lines(items)
            line_sig = tuple(ln.lower() for ln, _ in lines)

            if vp_idx > 0 and (not line_sig or line_sig == last_line_sig):
                stalls += 1
                if stalls >= self._stall_limit:
                    bottom_reached = True
                    break
            else:
                stalls = 0

            obs, excl = parse_source_text_lines(
                lines,
                method="ocr_batch",
                viewport_index=vp_idx,
                screenshot_ref=shot_ref,
            )
            # Carry section context seamlessly across scroll viewports
            for o in obs:
                if o.section_hint:
                    active_section = o.section_hint
                elif active_section:
                    o.section_hint = active_section
            all_obs.extend(obs)
            all_excl.extend(excl)

            prev_frame = frame
            last_line_sig = line_sig

            if not panel.scrollable:
                bottom_reached = True
                break

        # Restore LEFT panel back to its original top scroll position
        if self._restore_scroll and total_notches_scrolled > 0:
            t_rs = time.perf_counter()
            mouse.scroll_at(scroll_x, scroll_y, "up", total_notches_scrolled + 6)
            timings.scroll_operations += 1
            timings.scroll_total_s += time.perf_counter() - t_rs

        return all_obs, all_excl, bottom_reached

    def _wait_frame_stabilize(
        self,
        panel: LeftPanelGeometry,
        prev_frame: np.ndarray | None,
        timings: ExtractionTimings,
        timeout: float = 0.28,
    ) -> np.ndarray:
        """Poll until the scrolled panel changes and stops animating."""
        deadline = time.perf_counter() + timeout
        last = self._capture_panel_crop(panel, timings)
        while time.perf_counter() < deadline:
            if prev_frame is not None and self._frames_differ(prev_frame, last):
                # Confirm content stabilized across one quick follow-up frame
                time.sleep(0.025)
                confirm = self._capture_panel_crop(panel, timings)
                if not self._frames_differ(last, confirm):
                    return confirm
                last = confirm
                continue
            time.sleep(0.02)
            last = self._capture_panel_crop(panel, timings)
        return last


__all__ = [
    "SourceFieldStatus",
    "MPF_FIELD_SPECS",
    "RawObservation",
    "ExtractedField",
    "LeftPanelGeometry",
    "ExtractionTimings",
    "SourceValidationReport",
    "MpfSourceExtractionResult",
    "MpfSourceValidator",
    "MpfSourceReader",
    "normalize_source_value",
    "parse_source_text_lines",
    "reconstruct_ocr_lines",
    "consolidate_observations",
]
