"""Phase 8 tests: Complete record automation, pre-upload validation report,
explicit human upload approval gate, MPF confirmation modal ("Yes"), and
post-upload "Load Another Form" transition."""

from __future__ import annotations

from atlas.act.controls import ControlInterface, ControlOutcome
from atlas.act.executor import ActionExecutor
from atlas.act.verify import FieldVerifier
from atlas.mapping.mapper import SemanticMapper
from atlas.mapping.uia_map import UiaFieldMap
from atlas.observe.uia import UiaNode
from atlas.reason.planner import ActionPlanner
from atlas.reason.recovery import RecoveryPlanner
from atlas.target.base import TargetAdapter, TargetInfo
from atlas.understanding.source import SourceReader
from atlas.vision.models import BBox, ElementType, SceneDescription, ScreenElement
from atlas.vision.scene import SceneAnalysis
from atlas.workflow.loop import AgentLoop


class _StubControls(ControlInterface):
    def __init__(self) -> None:
        self.clicks: list[BBox | None] = []
        self.typed: list[str] = []

    def focus(self, bbox, field_id=None): return ControlOutcome(ok=True)
    def click_field(self, bbox, field_id=None):
        self.clicks.append(bbox)
        return ControlOutcome(ok=True)
    def type_value(self, bbox, value, field_id=None):
        self.typed.append(value)
        return ControlOutcome(ok=True)
    def clear(self, bbox, field_id=None): return ControlOutcome(ok=True)
    def select_option(self, bbox, value, options=None, field_id=None): return ControlOutcome(ok=True)
    def toggle(self, bbox, value, field_id=None): return ControlOutcome(ok=True)
    def choose_date(self, bbox, value, date_format=None, field_id=None): return ControlOutcome(ok=True)
    def press_tab(self): return ControlOutcome(ok=True)
    def press_enter(self): return ControlOutcome(ok=True)
    def press_escape(self): return ControlOutcome(ok=True)
    def scroll(self, direction, amount=3): return ControlOutcome(ok=True)
    def paste(self, value, field_id=None): return ControlOutcome(ok=True)
    def upload_file(self, bbox, path, field_id=None): return ControlOutcome(ok=True)


class _PassVerifier(FieldVerifier):
    name = "pass"
    def verify(self, bbox, expected, field_id=None): return True, f"matched '{expected}'"


class _StubTarget(TargetAdapter):
    name = "stub"
    def __init__(self, scenes: list[SceneDescription]) -> None:
        self._scenes = list(scenes)
        self._idx = 0
        self._info = TargetInfo(name="stub", title="MPF (Form Filling Page)")

    def attach(self, hint=None): return self._info
    def detach(self): pass
    def observe(self):
        if self._idx < len(self._scenes):
            s = self._scenes[self._idx]
            self._idx += 1
            return SceneAnalysis(scene=s)
        return None
    def is_alive(self): return True
    def read_field_value(self, field_id): return None


def _build_map() -> UiaFieldMap:
    return UiaFieldMap(
        left_labels=[
            UiaNode(name="App No:31850251", control_type="Text", rect=BBox(40, 40, 200, 18)),
            UiaNode(name="Full Name:TEST MEMBER", control_type="Text", rect=BBox(40, 70, 200, 18)),
        ],
        right_fields=[
            UiaNode(name="App No", control_type="Edit", rect=BBox(400, 40, 200, 22), enabled=False, value="31850251"),
            UiaNode(name="Full Name", control_type="Edit", rect=BBox(400, 70, 200, 22), enabled=True, value=""),
        ],
        upload_button=UiaNode(name="Upload Details", control_type="Button", rect=BBox(400, 300, 160, 32)),
        mappings=[
            {"source": "App No", "target": "App No", "confidence": 0.99},
            {"source": "Full Name", "target": "Full Name", "confidence": 0.99},
        ],
    )


def _scene(uploaded: bool = False) -> SceneDescription:
    if uploaded:
        return SceneDescription(
            window_title="MPF (Uploading Form)",
            elements=[
                ScreenElement(
                    element_id="msg",
                    type=ElementType.LABEL,
                    label="The form (31850251) upload has been completed successfully.",
                    bbox=BBox(200, 200, 400, 30),
                )
            ],
        )
    return SceneDescription(
        window_title="MPF (Form Filling Page)",
        elements=[
            ScreenElement(element_id="s1", type=ElementType.LABEL, label="App No", value="31850251", section="source", bbox=BBox(40, 40, 150, 18)),
            ScreenElement(element_id="s2", type=ElementType.LABEL, label="Full Name", value="TEST MEMBER", section="source", bbox=BBox(40, 70, 150, 18)),
        ],
    )


def test_human_approval_gate_blocks_upload_when_declined() -> None:
    controls = _StubControls()
    reports: list[dict] = []
    executor = ActionExecutor(
        mouse=object(), keyboard=object(), controls=controls,
        verifier=_PassVerifier(), recovery=RecoveryPlanner(),
        verify_after_action=True, retry_delay=0.0,
    )
    loop = AgentLoop(
        target=_StubTarget([_scene()]),
        source_reader=SourceReader(),
        mapper=SemanticMapper(),
        planner=ActionPlanner(),
        executor=executor,
        field_map=_build_map(),
        field_driven=True,
        max_records=1,
        require_upload_approval=True,
        upload_approval_callback=lambda r: (reports.append(r) or False),
    )
    loop._submit_reset_timeout = 0.01
    summary = loop.run()
    assert len(reports) == 1
    assert reports[0]["ready_for_upload"] is True
    assert reports[0]["already_correct"] == 1  # read-only App No matched without failing!
    assert reports[0]["verified"] == 1
    assert reports[0]["structured_source"]["member_basic"]["app_no"] == "31850251"
    # Upload Details button (y=300) was NEVER clicked because approval was declined!
    assert all(b is None or b.top != 300 for b in controls.clicks)
    assert summary.completed == 0


def test_approved_upload_confirms_modal_and_clicks_load_another_form() -> None:
    controls = _StubControls()
    modal_clicks: list[tuple[str, ...]] = []
    executor = ActionExecutor(
        mouse=object(), keyboard=object(), controls=controls,
        verifier=_PassVerifier(), recovery=RecoveryPlanner(),
        verify_after_action=True, retry_delay=0.0,
    )
    loop = AgentLoop(
        target=_StubTarget([_scene(), _scene(uploaded=True)]),
        source_reader=SourceReader(),
        mapper=SemanticMapper(),
        planner=ActionPlanner(),
        executor=executor,
        field_map=_build_map(),
        field_driven=True,
        max_records=2,
        next_record_timeout=0.05,
        next_record_poll=0.01,
        require_upload_approval=True,
        upload_approval_callback=lambda _r: True,
        dialog_button_clicker=lambda labels: (modal_clicks.append(labels) or True),
    )
    loop._on_record = lambda _rec: loop.stop()
    loop._submit_reset_timeout = 0.01
    summary = loop.run()
    assert summary.completed == 1
    assert ("yes",) in modal_clicks
    assert ("load another form",) in modal_clicks
