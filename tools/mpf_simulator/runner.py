"""Reusable runner that drives the REAL ATLAS desktop pipeline against the live
native WinForms MPF v7.3 simulator (zero mocked UIA)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from atlas.assistant.assistant import Assistant
from atlas.config import AppConfig, load_config
from atlas.mapping.uia_map import UiaFieldMapBuilder
from atlas.observe.uia import UiaBackend
from atlas.workflow.loop import WorkflowSummary
from tools.mpf_simulator.launcher import MpfSimulator
from tools.mpf_simulator.synthetic_records import SyntheticRecord


@dataclass
class SimulatorRunResult:
    summary: WorkflowSummary
    elapsed_seconds: float
    validation_reports: list[dict[str, Any]]
    uploads: list[dict[str, Any]]
    final_controls: dict[str, str]
    final_state: dict[str, Any]
    uia_scans: int
    field_accuracies: list[dict[str, Any]] = field(default_factory=list)


def compare_record_values(expected: dict[str, str], actual: dict[str, str]) -> dict[str, Any]:
    """Compare authoritative simulator control values against expected 38-field record."""
    matched = 0
    mismatches: dict[str, dict[str, str]] = {}
    for label, exp_val in expected.items():
        got_val = actual.get(label, "")
        exp_norm = str(exp_val or "").strip().lower()
        got_norm = str(got_val or "").strip().lower()
        if exp_norm == got_norm:
            matched += 1
        else:
            mismatches[label] = {"expected": str(exp_val or ""), "actual": str(got_val or "")}
    total = len(expected)
    return {
        "matched": matched,
        "total": total,
        "accuracy_pct": round((matched / total) * 100.0, 2) if total else 100.0,
        "mismatches": mismatches,
    }


def make_fast_desktop_config(
    *,
    fast_mode: bool = True,
    require_upload_approval: bool = True,
    verify_after_action: bool = True,
) -> AppConfig:
    cfg = load_config()
    return replace(
        cfg,
        typing=replace(
            cfg.typing,
            fast_mode=fast_mode,
            min_delay=0.0 if fast_mode else 0.03,
            max_delay=0.0 if fast_mode else 0.07,
            dropdown_wait=0.05 if fast_mode else 0.45,
        ),
        mouse=replace(
            cfg.mouse,
            fast_mode=fast_mode,
        ),
        memory=replace(
            cfg.memory,
            db_path=":memory:",
        ),
        workflow=replace(
            cfg.workflow,
            verify_after_action=verify_after_action,
            field_driven=True,
            require_upload_approval=require_upload_approval,
            next_record_poll=0.08,
            next_record_timeout=8.0,
            field_timeout=15.0,
        ),
    )


def run_atlas_on_simulator(
    records: list[SyntheticRecord],
    *,
    max_records: int | None = None,
    fast_mode: bool = True,
    require_upload_approval: bool = True,
    approve_uploads: bool | Callable[[dict[str, Any]], bool] = True,
    faults: dict[str, Any] | None = None,
    submit_reset_timeout: float = 8.0,
    on_before_run: Callable[[MpfSimulator, Assistant], None] | None = None,
    report_dir: str | None = None,
    check_focus: bool | None = None,
) -> SimulatorRunResult:
    """Launch real MpfSimulator, attach real Assistant/UiaBackend, run AgentLoop."""
    cfg = make_fast_desktop_config(
        fast_mode=fast_mode,
        require_upload_approval=require_upload_approval,
    )
    target_records = len(records) if max_records is None else max_records
    reports: list[dict[str, Any]] = []

    def _approval(report: dict[str, Any]) -> bool:
        reports.append(report)
        if callable(approve_uploads):
            return bool(approve_uploads(report))
        return bool(approve_uploads)

    with MpfSimulator(records) as sim:
        if faults:
            sim.set_faults(**faults)
        backend = UiaBackend.instance()
        scans_before = getattr(backend, "uia_scan_count", 0)
        t0 = time.perf_counter()
        with Assistant(config=cfg) as asst:
            # In non-interactive / locked Windows sessions GetForegroundWindow() is 0
            # and SetForegroundWindow returns Access Denied. Disable foreground-only
            # focus gating automatically when no foreground window exists, while
            # keeping the real window-handle sandbox alive.
            auto_focus = check_focus
            if auto_focus is None:
                try:
                    import win32gui

                    auto_focus = bool(win32gui.GetForegroundWindow())
                except Exception:
                    auto_focus = False
            asst._sandbox._config.check_focus = bool(auto_focus)
            asst._sandbox._config.check_mouse = bool(auto_focus)
            asst._sandbox._config.check_keyboard = bool(auto_focus)
            asst._sandbox._config.auto_refocus = bool(auto_focus)
            asst.attach_desktop_handle(sim.hwnd, title="MPF Form Filling Software (7.3) - [SIMULATOR]")
            asst._sandbox.set_running()
            if on_before_run is not None:
                on_before_run(sim, asst)
            declared = asst._declared_fields()
            fm = UiaFieldMapBuilder(backend=backend, declared_fields=declared).build(sim.hwnd)

            def _refresh():
                return UiaFieldMapBuilder(backend=backend, declared_fields=declared).build(sim.hwnd, light=True)

            loop = asst._build_loop(
                max_records=target_records,
                field_map=fm,
                field_map_refresh=_refresh,
                scroll_container_provider=asst._scroll_session_provider(),
                scroll_regions=asst._scroll_region_provider(),
                upload_approval_callback=_approval,
                debug_dir=report_dir,
            )
            loop._submit_reset_timeout = submit_reset_timeout
            loop._scroll_settle = (0.04, 0.08) if fast_mode else (0.3, 0.5)
            summary = loop.run()
        elapsed = time.perf_counter() - t0
        scans_used = getattr(backend, "uia_scan_count", 0) - scans_before
        uploads = sim.get_uploads()
        final_controls = sim.get_control_values()
        final_state = sim.get_state()

    accuracies: list[dict[str, Any]] = []
    for idx, up in enumerate(uploads):
        app_no = str(up.get("app_no", ""))
        rec = next((r for r in records if r.app_no == app_no), records[idx] if idx < len(records) else None)
        if rec is not None:
            comp = compare_record_values(rec.to_flat_expected(), up.get("values", {}))
            comp["app_no"] = app_no
            comp["case_name"] = rec.case_name
            accuracies.append(comp)

    return SimulatorRunResult(
        summary=summary,
        elapsed_seconds=round(elapsed, 3),
        validation_reports=reports,
        uploads=uploads,
        final_controls=final_controls,
        final_state=final_state,
        uia_scans=scans_used,
        field_accuracies=accuracies,
    )
