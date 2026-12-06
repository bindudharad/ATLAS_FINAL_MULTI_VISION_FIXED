"""Phase 7: Real Windows Desktop Benchmark — Previous Source Reader vs New MpfSourceReader.

Measures real wall-clock timings on the live native .NET System.Windows.Forms
source-panel simulator across BOTH:
  1. UIA-accessible RichTextBox source panel (10 records x 38 fields = 380 fields):
     - Previous: UiaFieldMapBuilder.build() (COM descendants) + pair_source_pairs() + RecordBuilder
     - New:      MpfSourceReader (Win32 fast path + 38-field structured JSON + MpfSourceValidator)
  2. Owner-drawn Visual-OCR-Only scrolled left panel (3 records x 38 fields = 114 fields):
     - Previous: PaddleOcrReader(preprocess=True) + fixed 0.4s scroll settle + full crop OCR
     - New:      MpfSourceReader (cached PaddleOCR preprocess=False + fast stabilization wait +
                 adaptive mouse-wheel scrolling + overlap deduplication + scroll restoration)

Writes measured JSON to ``reports/final_validation/phase1_source_benchmark.json``.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from atlas.act.mouse import HumanMouse, PyAutoGuiDriver
from atlas.config import MouseConfig, OcrConfig
from atlas.core.record_builder import RecordBuilder
from atlas.mapping.uia_map import UiaFieldMapBuilder, pair_source_pairs
from atlas.observe.uia import UiaBackend
from atlas.understanding.mpf_source_reader import (
    MpfSourceReader,
    parse_source_text_lines,
    reconstruct_ocr_lines,
)
from atlas.understanding.source import MPF_SECTION_SCHEMA, structure_mpf_record
from atlas.vision.capture import ScreenGrabber, WindowGeometry
from atlas.vision.ocr import PaddleOcrReader
from tools.mpf_simulator.source_panel import (
    SourcePanelSimulator,
    generate_phase1_dataset,
    generate_phase1_special_cases,
)


def _accuracy_against_expected(expected: dict[str, dict[str, str]], actual: dict[str, dict[str, str]]) -> tuple[int, int]:
    matched = 0
    total = 0
    for sec, keys in MPF_SECTION_SCHEMA.items():
        for k in keys:
            total += 1
            if str(expected[sec].get(k, "")).strip().lower() == str(actual.get(sec, {}).get(k, "")).strip().lower():
                matched += 1
    return matched, total


def benchmark_uia_mode(records_count: int = 10) -> dict[str, Any]:
    cases = generate_phase1_dataset(count=records_count, seed=2026)
    backend = UiaBackend.instance()

    # 1) Previous implementation: UiaFieldMapBuilder.build() + pair_source_pairs + RecordBuilder
    prev_times: list[float] = []
    prev_matched = prev_total = 0
    prev_scans_before = getattr(backend, "uia_scan_count", 0)
    t_att_prev = 0.0
    with SourcePanelSimulator(cases, render_mode="uia_richtext") as sim:
        t0 = time.perf_counter()
        _ = WindowGeometry.window_info(sim.hwnd)
        t_att_prev = time.perf_counter() - t0
        builder = UiaFieldMapBuilder(backend=backend)
        rb = RecordBuilder()
        t_wall0 = time.perf_counter()
        for idx, case in enumerate(cases):
            if idx > 0:
                sim.load_record(idx)
            tr0 = time.perf_counter()
            fm = builder.build(sim.hwnd, None, light=False)
            pairs = pair_source_pairs([], fm.left_labels)
            built = rb.build(pairs, title=sim.title)
            secs = structure_mpf_record(built.record) if built.record else {}
            prev_times.append(time.perf_counter() - tr0)
            m, t = _accuracy_against_expected(case.expected_sections, secs)
            prev_matched += m
            prev_total += t
        prev_wall = time.perf_counter() - t_wall0
    prev_uia_scans = getattr(backend, "uia_scan_count", 0) - prev_scans_before

    # 2) New MpfSourceReader (Phase 1)
    new_times: list[float] = []
    new_stage_sums: dict[str, float] = {
        "panel_detect_s": 0.0,
        "uia_extract_s": 0.0,
        "reconstruct_s": 0.0,
        "validate_s": 0.0,
    }
    new_matched = new_total = 0
    new_uia_scans = 0
    new_ocr_calls = 0
    new_scrolls = 0
    t_att_new = 0.0
    with SourcePanelSimulator(cases, render_mode="uia_richtext") as sim:
        t0 = time.perf_counter()
        _ = WindowGeometry.window_info(sim.hwnd)
        t_att_new = time.perf_counter() - t0
        with MpfSourceReader(backend=backend) as reader:
            t_wall0 = time.perf_counter()
            for idx, case in enumerate(cases):
                if idx > 0:
                    sim.load_record(idx)
                res = reader.read_window(sim.hwnd, mode="auto", force=True)
                new_times.append(res.timings.total_s)
                for k in new_stage_sums:
                    new_stage_sums[k] += getattr(res.timings, k)
                new_uia_scans += res.timings.uia_tree_scans
                new_ocr_calls += res.timings.ocr_calls
                new_scrolls += res.timings.scroll_operations
                m, t = _accuracy_against_expected(case.expected_sections, res.sections)
                new_matched += m
                new_total += t
            new_wall = time.perf_counter() - t_wall0

    prev_avg = sum(prev_times) / max(1, len(prev_times))
    new_avg = sum(new_times) / max(1, len(new_times))
    return {
        "records": records_count,
        "previous_implementation": {
            "attach_s": round(t_att_prev, 5),
            "total_extract_s": round(sum(prev_times), 4),
            "wall_s": round(prev_wall, 4),
            "avg_record_s": round(prev_avg, 5),
            "avg_record_ms": round(prev_avg * 1000.0, 2),
            "uia_tree_scans": prev_uia_scans,
            "ocr_calls": 0,
            "scroll_operations": 0,
            "matched_fields": prev_matched,
            "total_fields": prev_total,
            "accuracy_pct": round((prev_matched / max(1, prev_total)) * 100.0, 2),
        },
        "new_mpf_source_reader": {
            "attach_s": round(t_att_new, 5),
            "total_extract_s": round(sum(new_times), 4),
            "wall_s": round(new_wall, 4),
            "avg_record_s": round(new_avg, 5),
            "avg_record_ms": round(new_avg * 1000.0, 2),
            "stage_avg_ms": {k: round((v / records_count) * 1000.0, 3) for k, v in new_stage_sums.items()},
            "uia_tree_scans": new_uia_scans,
            "ocr_calls": new_ocr_calls,
            "scroll_operations": new_scrolls,
            "matched_fields": new_matched,
            "total_fields": new_total,
            "accuracy_pct": round((new_matched / max(1, new_total)) * 100.0, 2),
        },
        "speedup_factor": round(prev_avg / max(1e-6, new_avg), 2),
    }


def benchmark_visual_ocr_mode(records_count: int = 3) -> dict[str, Any]:
    special = generate_phase1_special_cases(seed=9001)
    base_case = special["ocr_scroll_complete"]
    cases = [base_case for _ in range(records_count)]

    # 1) Previous OCR style: preprocess=True (CLAHE+NLM+deskew) + fixed 0.45s scroll settle + re-init per record
    prev_times: list[float] = []
    prev_ocr_init = 0.0
    prev_ocr_inf = 0.0
    prev_scrolls = 0
    prev_shots = 0
    with SourcePanelSimulator(cases, render_mode="visual_ocr_only") as sim:
        grabber = ScreenGrabber()
        grabber.set_target_hwnd(sim.hwnd)
        drv = PyAutoGuiDriver(target_hwnd=sim.hwnd)
        mouse = HumanMouse(drv, MouseConfig(fast_mode=True))
        try:
            with MpfSourceReader(grabber=grabber, mouse=mouse) as tmp_r:
                panel = tmp_r.detect_left_panel(sim.hwnd, use_cache=False)
            pb = panel.panel_bbox
            for idx in range(records_count):
                if idx > 0:
                    sim.load_record(idx)
                tr0 = time.perf_counter()
                ti0 = time.perf_counter()
                ocr_old = PaddleOcrReader(OcrConfig(engine="paddle", lang="en", preprocess=True))
                ocr_old._ensure_engine()
                prev_ocr_init += time.perf_counter() - ti0
                for step in range(4):
                    if step > 0:
                        mouse.scroll_at(pb.center[0], pb.center[1], "down", 3)
                        prev_scrolls += 1
                        time.sleep(0.45)  # legacy fixed settle sleep
                    img = grabber.grab_rect(pb.left, pb.top, max(40, pb.width - 22), pb.height)
                    prev_shots += 1
                    tf0 = time.perf_counter()
                    items = ocr_old.read_image(img)
                    prev_ocr_inf += time.perf_counter() - tf0
                    _ = parse_source_text_lines(reconstruct_ocr_lines(items), method="ocr_batch")
                prev_times.append(time.perf_counter() - tr0)
        finally:
            grabber.close()

    # 2) New MpfSourceReader (shared PaddleOCR preprocess=False + fast stabilization + frame cache)
    new_times: list[float] = []
    new_ocr_init = 0.0
    new_ocr_inf = 0.0
    new_scroll_s = 0.0
    new_scrolls = 0
    new_shots = 0
    new_ocr_calls = 0
    new_matched = new_total = 0
    with SourcePanelSimulator(cases, render_mode="visual_ocr_only") as sim:
        with MpfSourceReader(max_scrolls=10, stall_limit=2, restore_scroll=True) as reader:
            for idx, case in enumerate(cases):
                if idx > 0:
                    sim.load_record(idx)
                # Clear frame cache between records so each record runs genuine OCR inference
                reader._ocr_frame_cache.clear()
                res = reader.read_window(sim.hwnd, mode="auto", force=True)
                new_times.append(res.timings.total_s)
                new_ocr_init += res.timings.ocr_init_s
                new_ocr_inf += res.timings.ocr_inference_s
                new_scroll_s += res.timings.scroll_total_s
                new_scrolls += res.timings.scroll_operations
                new_shots += res.timings.screenshots_taken
                new_ocr_calls += res.timings.ocr_calls
                m, t = _accuracy_against_expected(case.expected_sections, res.normalized_sections)
                new_matched += m
                new_total += t

    prev_avg = sum(prev_times) / max(1, len(prev_times))
    new_avg = sum(new_times) / max(1, len(new_times))
    return {
        "records": records_count,
        "previous_ocr_pipeline": {
            "total_s": round(sum(prev_times), 3),
            "avg_record_s": round(prev_avg, 3),
            "ocr_init_s": round(prev_ocr_init, 3),
            "ocr_inference_s": round(prev_ocr_inf, 3),
            "screenshots_taken": prev_shots,
            "scroll_operations": prev_scrolls,
        },
        "new_mpf_source_reader_ocr": {
            "total_s": round(sum(new_times), 3),
            "avg_record_s": round(new_avg, 3),
            "warm_avg_record_s": round(sum(new_times[1:]) / max(1, len(new_times) - 1), 3) if len(new_times) > 1 else round(new_avg, 3),
            "ocr_init_s": round(new_ocr_init, 3),
            "ocr_inference_s": round(new_ocr_inf, 3),
            "scroll_total_s": round(new_scroll_s, 3),
            "screenshots_taken": new_shots,
            "scroll_operations": new_scrolls,
            "ocr_calls": new_ocr_calls,
            "matched_fields": new_matched,
            "total_fields": new_total,
            "accuracy_pct": round((new_matched / max(1, new_total)) * 100.0, 2),
        },
        "speedup_factor": round(prev_avg / max(1e-6, new_avg), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 1 Left-Panel Source Extraction Desktop Benchmark")
    parser.add_argument("--uia-records", type=int, default=10)
    parser.add_argument("--ocr-records", type=int, default=3)
    parser.add_argument("--output", type=Path, default=Path("reports/final_validation/phase1_source_benchmark.json"))
    args = parser.parse_args()

    payload = {
        "benchmark_target": "Native .NET System.Windows.Forms MPF v7.3 Left Source Panel Simulator",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "uia_richtext_benchmark": benchmark_uia_mode(args.uia_records),
        "visual_ocr_only_benchmark": benchmark_visual_ocr_mode(args.ocr_records),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
