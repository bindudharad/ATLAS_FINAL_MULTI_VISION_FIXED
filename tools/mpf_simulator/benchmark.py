"""Part 7: Real Desktop WinForms MPF v7.3 Performance Profiler & Benchmark.

Measures ACTUAL wall-clock performance of the real ATLAS desktop pipeline
against the live native .NET System.Windows.Forms MPF v7.3 simulator across
identical 38-field synthetic records. Never substitutes browser DOM timings.

Compares:
- ``baseline`` (legacy human-delay settings: ``fast_mode=False``, legacy scroll settle)
- ``optimized`` (high-speed desktop path: ``fast_mode=True``, O(1) Win32/UIA cache,
  fast scroll settle, zero redundant OCR/clipboard no-op reads)
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from atlas.assistant.assistant import Assistant
from atlas.mapping.uia_map import UiaFieldMapBuilder, pair_source_pairs
from atlas.observe.uia import UiaBackend
from tools.mpf_simulator.launcher import MpfSimulator
from tools.mpf_simulator.runner import compare_record_values, make_fast_desktop_config
from tools.mpf_simulator.synthetic_records import generate_batch


@dataclass
class ProfiledModeResult:
    mode: str
    records_target: int
    records_completed: int
    total_wall_s: float
    avg_record_s: float
    attach_and_map_s: float
    source_extraction_s: float
    total_fields_evaluated: int
    total_fields_matched: int
    field_accuracy_pct: float
    uia_scan_count: int
    ocr_call_count: int
    per_record_timings: list[dict[str, Any]] = field(default_factory=list)
    stage_breakdown_s: dict[str, float] = field(default_factory=dict)


def run_profiled_desktop_benchmark(
    *,
    mode: str,
    fast_mode: bool,
    record_count: int = 3,
    seed: int = 777,
) -> ProfiledModeResult:
    """Profile real desktop WinForms MPF automation on ``record_count`` 38-field records."""
    records = generate_batch(record_count, seed=seed)
    cfg = make_fast_desktop_config(
        fast_mode=fast_mode,
        require_upload_approval=True,
        verify_after_action=True,
    )

    ocr_calls = 0
    stage_totals: dict[str, float] = {
        "attach_and_map": 0.0,
        "source_extraction": 0.0,
        "text_entry": 0.0,
        "dropdown_selection": 0.0,
        "date_entry": 0.0,
        "scrolling_and_refresh": 0.0,
        "verification": 0.0,
        "upload_and_transition": 0.0,
    }
    per_record: list[dict[str, Any]] = []

    with MpfSimulator(records) as sim:
        backend = UiaBackend.instance()
        scans_before = getattr(backend, "uia_scan_count", 0)
        wall_t0 = time.perf_counter()

        with Assistant(config=cfg) as asst:
            # Count OCR calls without altering OCR behavior.
            orig_ocr = asst._read_region_ocr

            def _counting_ocr(bbox):
                nonlocal ocr_calls
                ocr_calls += 1
                return orig_ocr(bbox)

            asst._read_region_ocr = _counting_ocr  # type: ignore[method-assign]

            try:
                import win32gui

                auto_focus = bool(win32gui.GetForegroundWindow())
            except Exception:
                auto_focus = False
            asst._sandbox._config.check_focus = auto_focus
            asst._sandbox._config.check_mouse = auto_focus
            asst._sandbox._config.check_keyboard = auto_focus
            asst._sandbox._config.auto_refocus = auto_focus

            t_attach = time.perf_counter()
            asst.attach_desktop_handle(sim.hwnd, title="MPF Form Filling Software (7.3) - [SIMULATOR]")
            asst._sandbox.set_running()
            declared = asst._declared_fields()
            fm = UiaFieldMapBuilder(backend=backend, declared_fields=declared).build(sim.hwnd)
            attach_map_s = time.perf_counter() - t_attach
            stage_totals["attach_and_map"] = round(attach_map_s, 4)

            t_src = time.perf_counter()
            _ = pair_source_pairs([], fm.left_labels)
            source_s = time.perf_counter() - t_src
            stage_totals["source_extraction"] = round(source_s, 4)

            refresh_time = 0.0

            def _timed_refresh():
                nonlocal refresh_time
                t0 = time.perf_counter()
                if not fast_mode:
                    # Baseline: full UIA walk on every scroll refresh (pre-optimization)
                    backend._last_win32_snapshot.pop(sim.hwnd, None)
                out = UiaFieldMapBuilder(backend=backend, declared_fields=declared).build(sim.hwnd, light=True)
                refresh_time += time.perf_counter() - t0
                return out

            loop = asst._build_loop(
                max_records=record_count,
                field_map=fm,
                field_map_refresh=_timed_refresh,
                scroll_container_provider=asst._scroll_session_provider(),
                scroll_regions=asst._scroll_region_provider(),
                upload_approval_callback=lambda _r: True,
            )
            loop._submit_reset_timeout = 10.0
            loop._scroll_settle = (0.04, 0.08) if fast_mode else (0.3, 0.5)
            summary = loop.run()
            for rec_res in summary.records:
                per_record.append({
                    "record_index": rec_res.index,
                    "app_no": rec_res.record.record_key if rec_res.record else "",
                    "success": bool(rec_res.success),
                    "duration_s": round(rec_res.duration_ms / 1000.0, 3),
                    "actions": len(rec_res.actions),
                })

            # Aggregate exact per-action durations from RecordResult.actions
            for rec_res in summary.records:
                for act_res in rec_res.actions:
                    atype = getattr(act_res.action.type, "value", "")
                    dur_s = float(getattr(act_res, "duration_ms", 0.0)) / 1000.0
                    reason = (getattr(act_res.action, "reason", "") or "").lower()
                    if atype == "type":
                        stage_totals["text_entry"] += dur_s
                    elif atype == "select":
                        stage_totals["dropdown_selection"] += dur_s
                    elif atype == "choose_date":
                        stage_totals["date_entry"] += dur_s
                    elif atype in {"click", "submit"} and "submit" in reason:
                        stage_totals["upload_and_transition"] += dur_s
            fmetrics = asst._executor.field_metrics() if asst._executor is not None else {}
            for entry in fmetrics.values():
                stages = entry.get("stages", {})
                stage_totals["verification"] += float(stages.get("verify", 0.0)) + float(stages.get("noop", 0.0))
            stage_totals["scrolling_and_refresh"] = refresh_time

        total_wall_s = time.perf_counter() - wall_t0
        scans_used = getattr(backend, "uia_scan_count", 0) - scans_before
        uploads = sim.get_uploads()

    matched_total = 0
    evaluated_total = 0
    for idx, up in enumerate(uploads):
        app_no = str(up.get("app_no", ""))
        rec = next((r for r in records if r.app_no == app_no), records[idx] if idx < len(records) else None)
        if rec is not None:
            comp = compare_record_values(rec.to_flat_expected(), up.get("values", {}))
            matched_total += comp["matched"]
            evaluated_total += comp["total"]

    rounded_stages = {k: round(v, 3) for k, v in stage_totals.items()}
    avg_rec = round(total_wall_s / max(1, summary.completed), 3) if summary.completed else round(total_wall_s, 3)

    return ProfiledModeResult(
        mode=mode,
        records_target=record_count,
        records_completed=summary.completed,
        total_wall_s=round(total_wall_s, 3),
        avg_record_s=avg_rec,
        attach_and_map_s=round(attach_map_s, 3),
        source_extraction_s=round(source_s, 4),
        total_fields_evaluated=evaluated_total,
        total_fields_matched=matched_total,
        field_accuracy_pct=round((matched_total / evaluated_total) * 100.0, 2) if evaluated_total else 0.0,
        uia_scan_count=scans_used,
        ocr_call_count=ocr_calls,
        per_record_timings=per_record,
        stage_breakdown_s=rounded_stages,
    )


def run_benchmark_suite(record_count: int = 3, output_path: Path | None = None) -> dict[str, Any]:
    """Run baseline (legacy delays) vs optimized (fast desktop) comparison on live WinForms."""
    baseline = run_profiled_desktop_benchmark(
        mode="legacy_delays",
        fast_mode=False,
        record_count=record_count,
    )
    optimized = run_profiled_desktop_benchmark(
        mode="optimized_fast_desktop",
        fast_mode=True,
        record_count=record_count,
    )
    speedup = round(baseline.total_wall_s / max(0.001, optimized.total_wall_s), 2)
    payload: dict[str, Any] = {
        "benchmark_target": "Native .NET System.Windows.Forms MPF v7.3 Simulator (real desktop UIA)",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "record_count": record_count,
        "fields_per_record": 38,
        "baseline": asdict(baseline),
        "optimized": asdict(optimized),
        "speedup_factor": speedup,
        "time_saved_s": round(baseline.total_wall_s - optimized.total_wall_s, 3),
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark ATLAS desktop MPF automation on live WinForms simulator.")
    parser.add_argument("--records", type=int, default=3, help="Number of 38-field records per mode.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/final_validation/performance_results.json"),
        help="Output JSON report path.",
    )
    args = parser.parse_args()
    report = run_benchmark_suite(record_count=args.records, output_path=args.output)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
