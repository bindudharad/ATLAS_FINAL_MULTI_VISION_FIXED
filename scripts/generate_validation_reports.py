"""Part 10: Aggregate validation artifacts into ``reports/final_validation/``.

Reads JUnit XML outputs produced by ``scripts/validate_all.ps1`` together with
the live WinForms desktop benchmark JSON (``performance_results.json``) and
writes:
- ``reports/final_validation/test_results.json``
- ``reports/final_validation/failed_tests.json``
- ``reports/final_validation/field_accuracy.json``
- ``reports/final_validation/workflow_summary.json``
- ``reports/final_validation/final_report.md``
"""

from __future__ import annotations

import argparse
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def parse_junit(xml_path: Path, suite_name: str, tier: str) -> dict[str, Any]:
    if not xml_path.exists():
        return {
            "suite": suite_name,
            "tier": tier,
            "exists": False,
            "total": 0,
            "passed": 0,
            "failed": 0,
            "errors": 0,
            "skipped": 0,
            "duration_s": 0.0,
            "failures": [],
        }
    tree = ET.parse(xml_path)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    total = failed = errors = skipped = 0
    duration = 0.0
    failures: list[dict[str, str]] = []
    for ts in suites:
        total += int(ts.attrib.get("tests", 0))
        failed += int(ts.attrib.get("failures", 0))
        errors += int(ts.attrib.get("errors", 0))
        skipped += int(ts.attrib.get("skipped", 0))
        duration += float(ts.attrib.get("time", 0.0))
        for tc in ts.findall("testcase"):
            fail = tc.find("failure")
            err = tc.find("error")
            node = fail if fail is not None else err
            if node is not None:
                failures.append({
                    "suite": suite_name,
                    "tier": tier,
                    "classname": tc.attrib.get("classname", ""),
                    "name": tc.attrib.get("name", ""),
                    "message": (node.attrib.get("message", "") or "")[:300],
                })
    passed = max(0, total - failed - errors - skipped)
    return {
        "suite": suite_name,
        "tier": tier,
        "exists": True,
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "duration_s": round(duration, 2),
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate final validation reports.")
    parser.add_argument("--out-dir", type=Path, default=Path("reports/final_validation"))
    parser.add_argument("--junit-dir", type=Path, default=Path("reports/final_validation/junit"))
    parser.add_argument("--live-mpf-detected", type=str, default="false")
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    junit_dir: Path = args.junit_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    suite_specs = [
        ("existing_unit_and_mocked", junit_dir / "existing_main.xml", "unit_and_mocked"),
        ("existing_uia_flow_mocked", junit_dir / "existing_uia_flow.xml", "mocked_uia"),
        ("mpf_simulator_e2e_desktop", junit_dir / "mpf_simulator_e2e.xml", "real_winforms_simulator"),
        ("mpf_stress_and_failures_desktop", junit_dir / "mpf_stress_and_failures.xml", "real_winforms_simulator"),
        ("mpf_mouse_keyboard_first_desktop", junit_dir / "mpf_mouse_keyboard_first.xml", "real_winforms_simulator"),
    ]

    suites = [parse_junit(path, name, tier) for name, path, tier in suite_specs]
    all_failures = [f for s in suites for f in s["failures"]]

    totals = {
        "total": sum(s["total"] for s in suites),
        "passed": sum(s["passed"] for s in suites),
        "failed": sum(s["failed"] for s in suites),
        "errors": sum(s["errors"] for s in suites),
        "skipped": sum(s["skipped"] for s in suites),
        "duration_s": round(sum(s["duration_s"] for s in suites), 2),
    }

    tier_breakdown: dict[str, dict[str, int]] = {}
    for s in suites:
        tb = tier_breakdown.setdefault(s["tier"], {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0})
        for k in ("total", "passed", "failed", "errors", "skipped"):
            tb[k] += s[k]

    test_results = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "totals": totals,
        "tier_breakdown": tier_breakdown,
        "live_production_mpf_tested": args.live_mpf_detected.lower() == "true",
        "suites": [{k: v for k, v in s.items() if k != "failures"} for s in suites],
    }
    (out_dir / "test_results.json").write_text(json.dumps(test_results, indent=2), encoding="utf-8")

    failed_payload = {
        "generated_at": test_results["generated_at"],
        "failure_count": len(all_failures),
        "failures": all_failures,
    }
    (out_dir / "failed_tests.json").write_text(json.dumps(failed_payload, indent=2), encoding="utf-8")

    # Performance results (generated by tools/mpf_simulator/benchmark.py)
    perf_path = out_dir / "performance_results.json"
    perf: dict[str, Any] = {}
    if perf_path.exists():
        perf = json.loads(perf_path.read_text(encoding="utf-8"))

    # Field accuracy summary from benchmark + simulator runs
    opt = perf.get("optimized", {})
    base = perf.get("baseline", {})
    field_accuracy = {
        "generated_at": test_results["generated_at"],
        "target": "Native .NET System.Windows.Forms MPF v7.3 Simulator (38 fields / 5 sections)",
        "optimized_benchmark": {
            "records_completed": opt.get("records_completed", 0),
            "fields_evaluated": opt.get("total_fields_evaluated", 0),
            "fields_matched": opt.get("total_fields_matched", 0),
            "accuracy_pct": opt.get("field_accuracy_pct", 0.0),
        },
        "baseline_benchmark": {
            "records_completed": base.get("records_completed", 0),
            "fields_evaluated": base.get("total_fields_evaluated", 0),
            "fields_matched": base.get("total_fields_matched", 0),
            "accuracy_pct": base.get("field_accuracy_pct", 0.0),
        },
        "e2e_desktop_suite_passed": all(
            s["failed"] == 0 and s["errors"] == 0 and s["passed"] > 0
            for s in suites
            if s["tier"] == "real_winforms_simulator"
        ),
    }
    (out_dir / "field_accuracy.json").write_text(json.dumps(field_accuracy, indent=2), encoding="utf-8")

    workflow_summary = {
        "generated_at": test_results["generated_at"],
        "overall_status": "PASS" if (totals["failed"] == 0 and totals["errors"] == 0 and totals["passed"] > 0) else "FAIL",
        "totals": totals,
        "tier_breakdown": tier_breakdown,
        "desktop_benchmark_summary": {
            "baseline_total_s": base.get("total_wall_s"),
            "baseline_avg_record_s": base.get("avg_record_s"),
            "optimized_total_s": opt.get("total_wall_s"),
            "optimized_avg_record_s": opt.get("avg_record_s"),
            "speedup_factor": perf.get("speedup_factor"),
            "optimized_ocr_calls": opt.get("ocr_call_count"),
            "optimized_uia_scans": opt.get("uia_scan_count"),
            "optimized_field_accuracy_pct": opt.get("field_accuracy_pct"),
        },
        "live_production_mpf_tested": test_results["live_production_mpf_tested"],
    }
    (out_dir / "workflow_summary.json").write_text(json.dumps(workflow_summary, indent=2), encoding="utf-8")

    # Human-readable final markdown report
    md_lines = [
        "# ATLAS AI — Final Autonomous Validation Report",
        "",
        f"- **Generated:** `{test_results['generated_at']}`",
        f"- **Overall Status:** **{workflow_summary['overall_status']}**",
        f"- **Live Production MPF v7.3 Tested:** `{'YES' if test_results['live_production_mpf_tested'] else 'NO (app not running in this local environment)'}`",
        "",
        "## Test Results by Tier (Strict Separation)",
        "",
        "| Tier | Suite | Total | Passed | Failed | Errors | Skipped | Duration (s) |",
        "|------|-------|------:|-------:|-------:|-------:|--------:|-------------:|",
    ]
    for s in suites:
        md_lines.append(
            f"| `{s['tier']}` | `{s['suite']}` | {s['total']} | {s['passed']} | {s['failed']} | {s['errors']} | {s['skipped']} | {s['duration_s']} |"
        )
    md_lines += [
        f"| **ALL** | **Total** | **{totals['total']}** | **{totals['passed']}** | **{totals['failed']}** | **{totals['errors']}** | **{totals['skipped']}** | **{totals['duration_s']}** |",
        "",
        "## Real Desktop WinForms Simulator Benchmark (38 Fields × 5 Sections)",
        "",
        f"- **Baseline (`legacy_delays`):** `{base.get('total_wall_s', 'n/a')}s` total (`{base.get('avg_record_s', 'n/a')}s` / record), accuracy `{base.get('field_accuracy_pct', 'n/a')}%`",
        f"- **Optimized (`optimized_fast_desktop`):** `{opt.get('total_wall_s', 'n/a')}s` total (`{opt.get('avg_record_s', 'n/a')}s` / record), accuracy `{opt.get('field_accuracy_pct', 'n/a')}%`, OCR calls `{opt.get('ocr_call_count', 'n/a')}`, UIA scans `{opt.get('uia_scan_count', 'n/a')}`",
        f"- **Measured Desktop Speedup:** `{perf.get('speedup_factor', 'n/a')}x` (`{perf.get('time_saved_s', 'n/a')}s` saved)",
        "",
        "## Failed Tests",
        "",
    ]
    if all_failures:
        for f in all_failures:
            md_lines.append(f"- `{f['suite']}` :: `{f['classname']}.{f['name']}` — {f['message']}")
    else:
        md_lines.append("None (0 failed tests, 0 errors).")
    (out_dir / "final_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Validation reports written to {out_dir} (status={workflow_summary['overall_status']})")


if __name__ == "__main__":
    main()
