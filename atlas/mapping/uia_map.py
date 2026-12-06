"""UI Automation field mapping.

Builds a ``UiaFieldMap`` that bridges the agent's loop to the exact UI
Automation structure of a native form:

* ``start_control`` - the first editable control the user clicked (anchor).
* ``left_labels``   - static text controls in the LEFT (source) panel.
* ``right_fields``  - editable controls in the RIGHT (form) panel.
* ``upload_button`` - the button that submits/upload the form.
* ``mappings``      - LEFT label -> RIGHT field name pairs (UIA relationships).

The map is written to ``debug/mpf/field_map.json`` and used by the loop to
synthesise scene elements so SourceReader / field discovery / mapping / the
planner never depend on the VLM for exact form geometry.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from dataclasses import field as dc_field
from pathlib import Path
from typing import Any

from atlas.core.logging import logger
from atlas.mapping.mapper import SemanticMapper, normalize_label
from atlas.observe.uia import ScrollContainer, UiaBackend, UiaNode
from atlas.vision.models import BBox, ElementType

#: Application-chrome / status text that must never be treated as a source
#: record value, no matter where it is found in the UIA tree or OCR output.
#: This is the concrete fix for source-data contamination: real runs have
#: shown strings like "Collapse", "Exit", "[F12] Debug OFF" and section
#: headers ending up as "source labels" purely because a UIA static-text node
#: happened to sit in the left panel. These never come from the record.
NOISE_LABELS_EXACT = {
    "collapse", "expand", "exit", "close", "log", "debug", "f12", "esc",
    "workflow start", "workflow", "click here", "loading", "please wait",
    "record", "ecord", "field", "menu", "toolbar", "status", "console",
    # MPF Form Filling Software (7.3) chrome & Shift/Project Details panels
    "project details", "shift details", "shift time left", "start mpf",
    "view pro", "pro no", "s date", "e date", "minimu", "minimum",
    "finish", "balance", "qty", "shift", "from", "to", "total",
    "take screenshot", "load another form", "go to main page",
    "upload details", "yes", "no", "ok", "cancel",
}

#: Section headers in the MPF-style form. These group fields; they are never
#: themselves a label/value pair.
NOISE_SECTION_HEADERS = {
    "member basic information",
    "religious and astro information",
    "physical and habits information",
    "family information",
    "education and career information",
    "upload details",
    "mpf (form filling page)",
    "mpf (uploading form)",
    "mpf (downloading form)",
    "upload member profile confirmation",
}

#: Instructional / toast / status sentences seen contaminating the source
#: panel in real runs. Matched as substrings (case-insensitive) since OCR/UIA
#: often truncates or pads them.
NOISE_PHRASE_FRAGMENTS = (
    "click the first",
    "left side refreshed",
    "form reset",
    "debug off",
    "debug on",
    "waiting for you to click",
    "anchor accepted",
    "attach mode",
    "kindly wait",
    "upload has been completed",
    "would you like to upload",
    "downloading the form",
    "uploading the form",
    "mpf form filling software",
)


def is_noise_label(label: str) -> bool:
    """True if ``label`` is application UI chrome, not a real source field.

    Applied everywhere a candidate (label, value) pair is about to enter a
    ``SourceRecord`` - this is the single choke point that keeps toolbar
    text, section headers, and status/instructional strings out of the data
    pipeline (see NOISE_LABELS_EXACT / NOISE_SECTION_HEADERS /
    NOISE_PHRASE_FRAGMENTS above).
    """
    if not label:
        return True
    norm = re.sub(r"\s+", " ", label).strip().lower()
    if not norm:
        return True
    if norm in NOISE_LABELS_EXACT:
        return True
    if norm in NOISE_SECTION_HEADERS:
        return True
    # Pure countdown timer / clock strings (e.g. "03:59:53" in Shift Details).
    if re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", norm):
        return True
    for frag in NOISE_PHRASE_FRAGMENTS:
        if frag in norm:
            return True
    # Heuristic: real field labels are short noun phrases ("Full Name",
    # "Mother Tongue", "App No"). A long run-on sentence (many words, ending
    # in punctuation typical of a status message) is UI chrome, not a label.
    words = norm.split(" ")
    if len(words) >= 6 and (norm.endswith((".", "!", "…")) or ";" in norm or "—" in label or "-- " in label):
        return True
    return False


UPLOAD_LABELS = ("upload", "submit", "save", "next", "ok", "apply", "create", "register", "done", "finish", "confirm")

#: Strong upload verbs outrank weak confirmation words like "OK"/"Done".
STRONG_UPLOAD_LABELS = {"upload", "submit", "create", "register", "finish", "confirm", "apply"}
WEAK_UPLOAD_LABELS = {"save", "next", "ok", "done", "add"}


@dataclass
class UiaFieldMap:
    """Snapshot of a native form's UIA structure plus its mapping."""

    start_control: UiaNode | None = None
    left_labels: list[UiaNode] = dc_field(default_factory=list)
    right_fields: list[UiaNode] = dc_field(default_factory=list)
    upload_button: UiaNode | None = None
    left_rect: BBox | None = None
    right_rect: BBox | None = None
    scroll_containers: list[ScrollContainer] = dc_field(default_factory=list)
    mappings: list[dict[str, str]] = dc_field(default_factory=list)
    client_origin: tuple[int, int] = (0, 0)
    client_size: tuple[int, int] = (0, 0)

    @property
    def has_form(self) -> bool:
        return bool(self.right_fields)

    @property
    def has_source(self) -> bool:
        return bool(self.left_labels)

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_control": self.start_control.to_dict() if self.start_control else None,
            "left_labels": [n.to_dict() for n in self.left_labels],
            "right_fields": [n.to_dict() for n in self.right_fields],
            "upload_button": self.upload_button.to_dict() if self.upload_button else None,
            "left_rect": self.left_rect.to_dict() if self.left_rect else None,
            "right_rect": self.right_rect.to_dict() if self.right_rect else None,
            "scroll_containers": [c.to_dict() for c in self.scroll_containers],
            "mappings": list(self.mappings),
            "client_origin": list(self.client_origin),
            "client_size": list(self.client_size),
        }

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        logger.info("field map saved to {}", path)

    @classmethod
    def load(cls, path: str | Path) -> UiaFieldMap | None:
        path = Path(path)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("field map {} unreadable: {}", path, exc)
            return None
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UiaFieldMap:
        def _node(raw: dict[str, Any] | None) -> UiaNode | None:
            if not raw:
                return None
            return UiaNode(
                name=raw.get("name", ""),
                control_type=raw.get("control_type", ""),
                automation_id=raw.get("automation_id", ""),
                class_name=raw.get("class_name", ""),
                parent=raw.get("parent"),
                handle=raw.get("handle"),
                rect=_rect(raw.get("rect")),
                value=raw.get("value"),
                enabled=raw.get("enabled", True),
                visible=raw.get("visible", True),
                password=raw.get("password", False),
                options=list(raw.get("options") or []),
                type_override=_parse_element_type(raw.get("type_override")),
            )

        def _rect(raw: dict[str, Any] | list[int] | None) -> BBox | None:
            if isinstance(raw, dict):
                return BBox.from_dict(raw)
            if isinstance(raw, (list, tuple)) and len(raw) >= 4:
                return BBox(int(raw[0]), int(raw[1]), int(raw[2]), int(raw[3]))
            return None

        return cls(
            start_control=_node(data.get("start_control")),
            left_labels=[_node(n) for n in data.get("left_labels") or []],
            right_fields=[_node(n) for n in data.get("right_fields") or []],
            upload_button=_node(data.get("upload_button")),
            left_rect=_rect(data.get("left_rect")),
            right_rect=_rect(data.get("right_rect")),
            scroll_containers=[
                ScrollContainer.from_dict(c) for c in (data.get("scroll_containers") or [])
            ],
            mappings=list(data.get("mappings") or []),
            client_origin=tuple(data.get("client_origin") or (0, 0)),
            client_size=tuple(data.get("client_size") or (0, 0)),
        )


class UiaFieldMapBuilder:
    """Builds a :class:`UiaFieldMap` from a window handle + start control."""

    def __init__(
        self,
        backend: UiaBackend | None = None,
        declared_fields: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self._backend = backend or UiaBackend.instance()
        self._declared_fields = declared_fields or {}

    def build(self, hwnd: int, start_control: UiaNode | None = None, light: bool = False) -> UiaFieldMap:
        """Build a :class:`UiaFieldMap` from a window handle + start control.

        ``light=True`` is the position-refresh path: it re-reads editable
        fields / buttons / text labels from ONE flat descendants walk but skips
        the independent scroll-container discovery traversal. The loop's scroll
        session is discovered separately (and cached) by the scroller provider,
        so per-scroll refreshes never re-find containers; ``left_rect`` /
        ``left_labels`` stay intact for source reading.
        """
        origin = self._backend.client_origin(hwnd)
        size = self._backend.client_size(hwnd)
        mid_x = origin[0] + size[0] // 2

        # ONE flat UIA walk feeds editable / text / button discovery (they used
        # to each re-walk the full ~260-node tree, tripling the map-build cost).
        # ``descendants`` is the same pywinauto flat walk all three used, so the
        # derived sets are identical to before - only the walk count changes.
        # Backends without ``descendants`` (test fakes) fall back to the old
        # per-method walks via ``nodes=None``.
        nodes = None
        if light:
            _fast_refresh = getattr(self._backend, "refresh_win32_nodes", None)
            if callable(_fast_refresh):
                try:
                    nodes = _fast_refresh(hwnd)
                except Exception:
                    nodes = None
        if nodes is None:
            _walk = getattr(self._backend, "descendants", None)
            nodes = _walk(hwnd) if callable(_walk) else None
        if nodes is not None:
            editable = self._backend.editable_fields(hwnd, nodes=nodes)
        else:
            editable = self._backend.editable_fields(hwnd)
        # Include disabled right-side form controls (e.g. read-only App No and
        # temporarily disabled cascading dropdowns like Sub Cast By Cast) so
        # the queue verifies pre-filled read-only fields and tracks dependents.
        if nodes is not None:
            seen_ids = {id(n) for n in editable}
            for n in nodes:
                if id(n) in seen_ids or n.rect is None or n.rect.width <= 0 or n.rect.height <= 0:
                    continue
                if n.rect.center[0] < mid_x:
                    continue
                is_dtp = "sysdatetimepick32" in (n.class_name or "").lower() or "datetimepicker" in (n.class_name or "").lower()
                if n.control_type in {"Edit", "ComboBox", "Calendar"} or is_dtp:
                    editable.append(n)
                    seen_ids.add(id(n))

        # Exclude left-side read-only/rich source panels (e.g. WinForms
        # RichEdit20W "Record summary" / txtSourcePanel) from form fields.
        def _is_left_source_edit(node: UiaNode) -> bool:
            if node.rect is None or node.rect.center[0] >= mid_x:
                return False
            if node.control_type != "Edit":
                return False
            cls = (node.class_name or "").lower()
            val = node.value or ""
            return (
                "richedit" in cls
                or "source" in (node.automation_id or "").lower()
                or "record summary" in (node.name or "").lower()
                or (val.count(":") >= 3 and ("\n" in val or "\r" in val))
            )

        left_source_edits = [n for n in (nodes or []) if _is_left_source_edit(n)]
        left_source_ids = {id(n) for n in left_source_edits}

        # editable_fields already does the recursive fallback internally.
        right_fields = [
            n for n in editable
            if n.rect is not None and n.rect.center[0] >= mid_x and id(n) not in left_source_ids
        ]
        if not right_fields:
            right_fields = [n for n in editable if id(n) not in left_source_ids]
        right_fields = [self._attach_declared(n, hwnd) for n in right_fields]

        # NOTE: no scrolling happens here, on purpose. Scrolling below the fold
        # during field-map building is what caused the premature scroll seen
        # immediately after attach. The map is built from whatever the UIA tree
        # exposes; the workflow's reveal pass then scrolls the form per-viewport,
        # gated by can_scroll(), and never before the viewport is complete.

        if nodes is not None:
            text_nodes = self._backend.text_nodes(hwnd, nodes=nodes)
        else:
            text_nodes = self._backend.text_nodes(hwnd)
        # A text node sharing its parent group with an editable right-form field
        # is a FORM LABEL (e.g. "Gender Marital Status", "Religious and Astro
        # Information"), not a source-panel label - even when its x-centre lies
        # left of the window mid-line, because the right column can start well
        # past the source panel. Keeping those out of ``left_labels`` both
        # cleans the source label pool and stops them inflating ``left_rect``
        # into the right form (which leaked the OCR region across the divider).
        right_form_parents = {
            _node_parent_name(n)
            for n in right_fields
            if _node_parent_name(n)
        }
        left_labels = [
            n for n in text_nodes
            if n.rect is not None
            and n.rect.center[0] < mid_x
            and _is_meaningful_label(n.name)
            and _node_parent_name(n) not in right_form_parents
        ]
        for src_node in left_source_edits:
            if src_node not in left_labels:
                left_labels.insert(0, src_node)

        if nodes is not None:
            upload_button = self._pick_upload_button(self._backend.buttons(hwnd, nodes=nodes))
        else:
            upload_button = self._pick_upload_button(self._backend.buttons(hwnd))

        # Discover the real scrollable panels (left source list, right entry
        # form) from the UIA hierarchy - the outer window never scrolls.
        # The light refresh path skips this independent traversal: the scroll
        # session is discovered once by the scroller provider and cached, so
        # per-scroll position refreshes never re-walk the tree for containers.
        scroll_containers: list[ScrollContainer] = []
        if not light:
            try:
                client = (origin[0], origin[1], origin[0] + size[0], origin[1] + size[1])
                scroll_containers = self._backend.scroll_containers(hwnd, client)
            except Exception as exc:
                logger.debug("scroll container discovery failed: {}", exc)

        left_rect = _union_rect([n.rect for n in left_labels if n.rect is not None])
        right_rect = _union_rect([n.rect for n in right_fields if n.rect is not None])

        mappings = build_hybrid_mappings(left_labels, right_fields, client_origin=origin)

        field_map = UiaFieldMap(
            start_control=start_control,
            left_labels=left_labels,
            right_fields=right_fields,
            upload_button=upload_button,
            left_rect=left_rect,
            right_rect=right_rect,
            scroll_containers=scroll_containers,
            mappings=mappings,
            client_origin=origin,
            client_size=size,
        )
        logger.info(
            "uia map built: {} left labels, {} right fields, {} scroll containers, upload={}",
            len(left_labels),
            len(right_fields),
            len(scroll_containers),
            bool(upload_button),
        )
        return field_map

    def _attach_declared(self, node: UiaNode, hwnd: int | None = None) -> UiaNode:
        """Attach declared widget options/type by normalized label, if any.

        When the declaration carries no options (Sub Caste / Nakshatra /
        Rashi / Pada and other cascading combos have ``options: []`` in the
        field mapping), fall back to the UIA backend's per-field option cache
        filled by an earlier direct selection - reusing it avoids re-opening
        the dropdown to re-discover the list.
        """
        if not self._declared_fields:
            return node
        declared = self._declared_fields.get(normalize_label(node.name))
        if not declared:
            return node
        options = list(declared.get("options") or [])
        if not options and hwnd is not None and node.rect is not None:
            try:
                cached = self._backend.cached_options(hwnd, node.rect)
            except Exception:
                cached = None
            if cached:
                options = cached
        if options:
            node.options = options
        element_type = _parse_element_type(declared.get("type", ""))
        if element_type is not None:
            node.type_override = element_type
        return node

    @staticmethod
    def _pick_upload_button(buttons: list[UiaNode]) -> UiaNode | None:
        candidates: list[tuple[bool, float, UiaNode]] = []
        for button in buttons:
            label = normalize_label(button.name)
            if not label:
                continue
            strong = any(re.search(rf"\b{re.escape(t)}\b", label) for t in STRONG_UPLOAD_LABELS)
            score = 0.0
            for token in UPLOAD_LABELS:
                if re.search(rf"\b{re.escape(token)}\b", label):
                    score = max(score, len(token) / max(len(label), 1))
            if strong or score > 0:
                candidates.append((strong, score, button))
        if not candidates:
            return None
        # Strong verbs outrank weak ones; ties go to the bottom-most button
        # (form submits usually sit under the fields), then the right-most.
        candidates.sort(
            key=lambda pair: (
                -int(pair[0]),
                -pair[1],
                -(pair[2].rect.top if pair[2].rect else 10**9),
                -(pair[2].rect.left if pair[2].rect else 10**9),
            )
        )
        return candidates[0][2]


def pair_source_pairs(
    ocr_lines: list[Any],
    uia_labels: list[UiaNode] | None = None,
) -> list[tuple[str, str]]:
    """Pair OCR text lines from the source panel into (label, value) pairs.

    Strategy, in priority order:

    1. ``Label: value`` lines straight from OCR.
    2. Geometric pairing of UIA text nodes: the source panel renders each
       field as a label text node with its value as a sibling text node on the
       same row, so a row of two nodes is paired left -> right. This is what
       recovers real values even when OCR finds no colon lines.
    3. UIA static labels fill in any labels still missing (value falls back to
       the OCR remainder of the matching line, or an empty string).
    """
    pairs: dict[str, str] = {}
    ordered: list[str] = []
    ocr_texts = [getattr(line, "text", "") for line in ocr_lines if getattr(line, "text", "")]

    for text in ocr_texts:
        text = (text or "").strip()
        if not text:
            continue
        for subline in text.splitlines():
            subline = subline.strip()
            if not subline:
                continue
            parts = re.split(r"[:：]\s*", subline, maxsplit=1)
            if len(parts) == 2 and parts[0].strip():
                label = _clean_label(parts[0])
                if label and not is_noise_label(label) and label not in pairs and parts[1].strip():
                    pairs[label] = parts[1].strip()
                    ordered.append(label)

    consumed: set[int] = set()
    # 1b) Direct UIA colon-delimited lines (including multi-line text/document
    #     controls like MPF v7.3's left source panel: "App No:31850251").
    for node in uia_labels or []:
        raw_sources = [getattr(node, "name", "") or "", getattr(node, "value", "") or ""]
        matched_colon = False
        for raw_text in raw_sources:
            if not raw_text or (":" not in raw_text and "：" not in raw_text):
                continue
            for subline in str(raw_text).splitlines():
                subline = subline.strip()
                if not subline or is_noise_label(subline):
                    continue
                parts = re.split(r"[:：]\s*", subline, maxsplit=1)
                if len(parts) == 2 and parts[0].strip() and parts[1].strip():
                    label = _clean_label(parts[0])
                    val = parts[1].strip()
                    if label and not is_noise_label(label) and not is_noise_label(val) and label not in pairs:
                        pairs[label] = val
                        ordered.append(label)
                        matched_colon = True
        if matched_colon:
            consumed.add(id(node))

    # When a structured multi-line source document (e.g. WinForms RichTextBox
    # "Record summary") already yielded colon-delimited pairs, skip geometric
    # sibling pairing and leftover label fallbacks so sidebar chrome (Shift
    # Details / Project Details numbers) cannot contaminate the extracted record.
    colon_extracted_count = len(pairs)
    has_multiline_source = any(
        id(n) in consumed and ("\n" in (getattr(n, "value", "") or "") or "\r" in (getattr(n, "value", "") or ""))
        for n in (uia_labels or [])
    )
    if uia_labels and not (has_multiline_source and colon_extracted_count >= 5):
        rows = _group_same_row([n for n in uia_labels if n.rect is not None and id(n) not in consumed])
        for row in rows:
            # Menu/toolbar fragments and duplicate form labels that land on a
            # source row belong to other parent groups; drop them so a row
            # always pairs its true label/value siblings.
            row = _drop_outlier_parents(row)
            row.sort(key=lambda n: (n.rect.left if n.rect else 0, n.rect.top if n.rect else 0))
            i = 0
            while i < len(row) - 1:
                left_node, right_node = row[i], row[i + 1]
                gap = (right_node.rect.left - left_node.rect.right) if left_node.rect and right_node.rect else 0
                label = _clean_label(left_node.name)
                value = _clean_label(right_node.name)
                # Wide nodes are section headers (e.g. "Member Basic
                # Information"), not field labels; never pair them with a value.
                left_wide = left_node.rect is not None and left_node.rect.width > 120
                if (
                    label
                    and value
                    and label != value
                    and not is_noise_label(label)
                    and not is_noise_label(value)
                    and label not in pairs
                    and gap <= 170
                    and not left_wide
                    and _same_parent_group(left_node, right_node)
                ):
                    pairs[label] = value
                    ordered.append(label)
                    consumed.add(id(right_node))
                    i += 2
                    continue
                i += 1

    header_texts = {
        _clean_label(n.name).lower()
        for n in uia_labels or []
        if n.rect is not None and n.rect.width > 120
    }

    if not (has_multiline_source and colon_extracted_count >= 5):
        for node in uia_labels or []:
            if id(node) in consumed:
                continue
            label = _clean_label(node.name)
            if not label or label in pairs or is_noise_label(label):
                continue
            remainder = ""
            for text in ocr_texts:
                if text.lower().startswith(label.lower()) and text.lower() not in header_texts:
                    remainder = re.sub(r"^[^\w]*", "", text[len(label):]).lstrip(":： \t")
                    break
            pairs[label] = remainder
            ordered.append(label)

    return [(label, pairs[label]) for label in ordered]


def _group_same_row(nodes: list[UiaNode], y_tolerance: int = 8) -> list[list[UiaNode]]:
    """Group nodes whose vertical centres fall within ``y_tolerance`` px."""
    rows: list[list[UiaNode]] = []
    for node in sorted(nodes, key=lambda n: (n.rect.center[1], n.rect.center[0])):
        if node.rect is None:
            continue
        placed = False
        for row in rows:
            row_y = sum(n.rect.center[1] for n in row) / len(row)
            if abs(node.rect.center[1] - row_y) <= y_tolerance:
                row.append(node)
                placed = True
                break
        if not placed:
            rows.append([node])
    return rows


def _build_name_mappings(left_labels: list[UiaNode], right_fields: list[UiaNode]) -> list[dict[str, str]]:
    """Map LEFT source labels onto RIGHT form fields by semantic similarity."""
    mapper = SemanticMapper()
    left_map: dict[str, str] = {}
    for node in left_labels:
        label = _clean_label(node.name)
        if label and label not in left_map:
            left_map[label] = ""
    right_names = []
    for node in right_fields:
        name = _clean_label(node.name)
        if name and name not in right_names:
            right_names.append(name)

    mappings: list[dict[str, str]] = []
    used: set[str] = set()
    for label in left_map:
        best: tuple[float, str] | None = None
        for name in right_names:
            if name in used:
                continue
            canonical_source = mapper.aliases.resolve(label)
            canonical_target = mapper.aliases.resolve(name)
            if canonical_source and canonical_source == canonical_target:
                best = (0.99, name)
                break
            score = _fuzzy(label, name)
            if best is None or score > best[0]:
                best = (score, name)
        if best and best[0] >= 0.55:
            mappings.append({"source": label, "target": best[1], "confidence": round(best[0], 3)})
            used.add(best[1])
    return mappings


def _parent_group_key(node: UiaNode) -> tuple | None:
    """Stable key for a node's parent group, or None when the parent is unknown."""
    parent = getattr(node, "parent", None) or {}
    if not parent:
        return None
    return (parent.get("name"), parent.get("control_type"))


def _row_dominant_group(row: list[UiaNode]) -> tuple | None:
    """Most common parent group in a row, when it holds a strict majority."""
    counts: dict[tuple, int] = {}
    for node in row:
        key = _parent_group_key(node)
        if key is not None:
            counts[key] = counts.get(key, 0) + 1
    if not counts:
        return None
    top_key, top_count = max(counts.items(), key=lambda kv: kv[1])
    if top_count * 2 <= len(row):
        return None
    return top_key


def _drop_outlier_parents(row: list[UiaNode]) -> list[UiaNode]:
    """Drop nodes whose parent group differs from the row's dominant group.

    The source panel renders every field's label and value as sibling text
    nodes under a single parent group. Menu/toolbar fragments (e.g. an OCR
    slice of a tool bar) and duplicate form labels that happen to land on the
    same row belong to other groups and must not take part in geometric
    pairing - otherwise ``State`` would pair with a stray fragment instead of
    ``Tamil Nadu``.
    """
    dominant = _row_dominant_group(row)
    if dominant is None:
        return row
    return [n for n in row if _parent_group_key(n) == dominant]


def _same_parent_group(a: UiaNode, b: UiaNode) -> bool:
    """True when two nodes share a parent group (unknown == unknown)."""
    ka, kb = _parent_group_key(a), _parent_group_key(b)
    if ka is None and kb is None:
        return True
    return ka is not None and ka == kb


def _source_label_nodes(left_labels: list[UiaNode]) -> list[UiaNode]:
    """Return genuine source-panel label nodes, excluding VALUES and headers.

    The source panel renders every record field as a label text node whose
    value is a sibling text node on the same row (same parent group, small
    gap). Those right-side siblings - numeric IDs, codes, dates, names and the
    like - are VALUES, not labels, and must never become mapping candidates.
    Wide nodes are section headers (e.g. "Member Basic Information") and are
    excluded too.
    """
    candidates = [n for n in left_labels or [] if n.rect is not None]
    if not candidates:
        return []
    rows = _group_same_row(candidates)
    value_ids: set[int] = set()
    for row in rows:
        row = _drop_outlier_parents(row)
        row.sort(key=lambda n: n.rect.left)
        for i in range(len(row) - 1):
            left_node, right_node = row[i], row[i + 1]
            if id(left_node) in value_ids:
                continue
            if left_node.rect.width > 120:
                continue
            gap = right_node.rect.left - left_node.rect.right
            if gap <= 170 and _same_parent_group(left_node, right_node):
                value_ids.add(id(right_node))
    result: list[UiaNode] = []
    seen_multiline: set[str] = set()
    for node in left_labels or []:
        # Expand multi-line colon-delimited source documents (e.g. WinForms
        # RichTextBox "Record summary" with "App No:50001077\rFull Name:...")
        # into individual label candidates so hybrid mapping binds every field.
        raw_val = getattr(node, "value", None) or ""
        if raw_val and (":" in raw_val or "：" in raw_val) and ("\n" in raw_val or "\r" in raw_val):
            for idx, subline in enumerate(str(raw_val).splitlines()):
                subline = subline.strip()
                if not subline or is_noise_label(subline):
                    continue
                parts = re.split(r"[:：]\s*", subline, maxsplit=1)
                if len(parts) == 2 and parts[0].strip():
                    lbl = _clean_label(parts[0])
                    if lbl and not is_noise_label(lbl) and lbl.lower() not in seen_multiline:
                        seen_multiline.add(lbl.lower())
                        base_rect = node.rect or BBox(0, 0, 100, 20)
                        result.append(UiaNode(
                            name=lbl,
                            control_type="Text",
                            rect=BBox(base_rect.left, base_rect.top + idx * 18, min(100, base_rect.width), 16),
                            value=parts[1].strip(),
                        ))
            continue
        if node.rect is None:
            continue
        if id(node) in value_ids:
            continue
        if node.rect.width > 120:
            continue
        result.append(node)
    return result


def build_hybrid_mappings(
    left_labels: list[UiaNode],
    right_fields: list[UiaNode],
    client_origin: tuple[int, int] = (0, 0),
) -> list[dict[str, Any]]:
    """Map each RIGHT form field to its best LEFT/source label (field-first).

    The right fields are authoritative: they carry the form's own UIA names
    (e.g. "Full Name", "Gender", "State"). The left labels come from the
    source panel, where every field renders as a label/value pair of sibling
    text nodes - so a naive left-first pass treated the VALUES as labels and
    cascaded every mapping one field off (``Date Of Birth -> District``,
    ``88616739 -> Gender``, ...). This version:

    * restricts the candidate pool to genuine source labels (right-side values
      and wide section headers are excluded by :func:`_source_label_nodes`);
    * walks the right fields and picks each one's best left label with the
      priority: exact normalized name > known alias > strong fuzzy match;
    * falls back to nearest-right geometry only for fields no label matched.

    Unnamed controls (e.g. the three DOB part-combos) are never mapped.
    """
    source_pool = _source_label_nodes(left_labels)
    if not source_pool or not right_fields:
        return []

    mapper = SemanticMapper()
    used_sources: set[str] = set()
    used_fields: set[int] = set()
    mappings: list[dict[str, Any]] = []

    # Pass 1 - field-first semantic matching.
    for field in right_fields:
        fname = _clean_label(field.name)
        faid = _clean_label(field.automation_id)
        if not fname and not faid:
            continue
        targets = {t for t in (fname, faid) if t}
        best_score = 0.0
        best_source: str | None = None
        best_exact = False
        for node in source_pool:
            source = _clean_label(node.name)
            if not source or source in used_sources:
                continue
            score = 0.0
            is_exact = False
            for target in targets:
                if normalize_label(source) == normalize_label(target):
                    score = max(score, 0.99)
                    is_exact = True
                    continue
                canonical_source = mapper.aliases.resolve(source)
                canonical_target = mapper.aliases.resolve(target)
                if canonical_source and canonical_target and canonical_source == canonical_target:
                    score = max(score, 0.99)
                else:
                    score = max(score, _fuzzy(source, target))
            if score > best_score or (score == best_score and is_exact and not best_exact):
                best_score = score
                best_source = source
                best_exact = is_exact
        if best_score >= 0.55 and best_source:
            mappings.append({
                "source": best_source,
                "target": fname or faid,
                "confidence": round(best_score, 3),
                "method": "semantic",
            })
            used_sources.add(best_source)
            used_fields.add(id(field))

    # Pass 2 - nearest-right geometry ONLY for fields whose label/source are NOT
    # distinct known concepts (never map App No -> MBI Code or MBI Code -> Full
    # Name merely by visual proximity).
    known_concepts = mapper.aliases.known()
    for field in right_fields:
        if id(field) in used_fields:
            continue
        fname = _clean_label(field.name)
        faid = _clean_label(field.automation_id)
        if not fname and not faid:
            continue
        if field.rect is None:
            continue
        target_canonical = mapper.aliases.resolve(fname or faid)
        ox, oy = client_origin
        fx, fy = field.rect.center
        best_dist: float | None = None
        geo_source: str | None = None
        for node in source_pool:
            source = _clean_label(node.name)
            if not source or source in used_sources or node.rect is None:
                continue
            source_canonical = mapper.aliases.resolve(source)
            # Never cross-map two distinct known domain fields by geometry!
            if (
                source_canonical in known_concepts
                and target_canonical in known_concepts
                and source_canonical != target_canonical
            ):
                continue
            lx, ly = node.rect.center
            if fx <= lx:
                continue
            dist: float = abs(fy - ly) + abs(fx - lx)
            dist += (fy - ly) * 0.01 if (fy - ly) > 0 else 0
            if best_dist is None or dist < best_dist:
                best_dist = dist
                geo_source = source
        if geo_source:
            mappings.append({
                "source": geo_source,
                "target": fname or faid,
                "confidence": 0.82,
                "method": "geometry",
            })
            used_sources.add(geo_source)

    return mappings


def _fuzzy(a: str, b: str) -> float:
    try:
        from rapidfuzz import fuzz

        token = fuzz.token_sort_ratio(a, b) / 100.0
        ratio = fuzz.ratio(a, b) / 100.0
        return max(token, ratio)
    except Exception:
        return 0.0


def _parse_element_type(name: Any) -> ElementType | None:
    try:
        return ElementType(str(name).strip().lower())
    except (ValueError, AttributeError):
        return None


def _clean_label(text: str) -> str:
    text = re.sub(r"[:：\s]+$", "", (text or "")).strip()
    return text


def _node_parent_name(node: UiaNode) -> str:
    """Name of a node's parent group, or ``""`` when unknown.

    Right-form labels and their editable controls share the same parent Group
    (e.g. "Member Basic Information"); source-panel labels live under a
    pure-text group ("Record summary") that owns no editables. ``build`` uses
    this to separate form labels from source labels.
    """
    parent = getattr(node, "parent", None) or {}
    if isinstance(parent, dict):
        return parent.get("name") or ""
    return getattr(parent, "name", "") or ""


def _is_meaningful_label(text: str) -> bool:
    """Filter out OCR noise fragments (single letters, short fragments, etc.)."""
    label = _clean_label(text)
    if not label:
        return False
    # Reject very short fragments (1-2 chars) that are OCR noise.
    if len(label) < 3:
        return False
    # Reject fragments that are just a single letter repeated or punctuation.
    if re.fullmatch(r"[^a-zA-Z0-9]+", label):
        return False
    # Reject fragments that are just a single character repeated (e.g. "aaaa").
    if len(set(label.lower())) == 1:
        return False
    # Reject fragments that are clearly OCR noise like "ile", "ecord", "ools".
    # These are substrings of real words - require at least 2 words or a
    # recognizable word pattern.
    if re.fullmatch(r"[a-z]{2,4}", label.lower()) and not re.search(r"\s", label):
        # Short lowercase-only fragments are likely OCR noise unless they're
        # known field names.
        known_short = {
            "dob", "pan", "mbi", "rai", "mp", "f", "r", "t", "h",
            "app", "age", "sex", "city", "state", "name", "bank",
        }
        if label.lower() not in known_short:
            return False
    return True


def _union_rect(boxes: list[BBox]) -> BBox | None:
    boxes = [b for b in boxes if b is not None and b.width > 0 and b.height > 0]
    if not boxes:
        return None
    left = min(b.left for b in boxes)
    top = min(b.top for b in boxes)
    right = max(b.right for b in boxes)
    bottom = max(b.bottom for b in boxes)
    return BBox(left, top, max(0, right - left), max(0, bottom - top))


__all__ = ["UiaFieldMap", "UiaFieldMapBuilder", "pair_source_pairs", "build_hybrid_mappings", "UPLOAD_LABELS"]
