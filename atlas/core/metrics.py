"""Performance metrics and timers.

Lightweight timing utilities for logging every stage's duration and producing
per-record performance summaries.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field


class Timer:
    """Stopwatch context manager / one-shot timer."""

    def __init__(self) -> None:
        self._started: float | None = None
        self.elapsed: float = 0.0

    def start(self) -> Timer:
        self._started = time.perf_counter()
        return self

    def stop(self) -> float:
        if self._started is not None:
            self.elapsed = time.perf_counter() - self._started
            self._started = None
        return self.elapsed

    def __enter__(self) -> Timer:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()


@contextmanager
def timed(label: str, logger=None) -> Iterator[Timer]:
    """Context manager that logs the duration of a block."""
    timer = Timer().start()
    try:
        yield timer
    finally:
        timer.stop()
        if logger is not None:
            logger.debug("timed[{}] {:.3f}s", label, timer.elapsed)
        from atlas.core.logging import timing_logger

        timing_logger.debug("timed[{}] {:.3f}s", label, timer.elapsed)


@dataclass
class StageMetrics:
    """Timings per pipeline stage for one record."""

    stage_times: dict[str, float] = field(default_factory=dict)

    def record(self, stage: str, seconds: float) -> None:
        self.stage_times[stage] = self.stage_times.get(stage, 0.0) + seconds

    def total(self) -> float:
        return sum(self.stage_times.values())

    def to_dict(self) -> dict[str, float]:
        return dict(self.stage_times)


def summarize_mpf_record_performance(
    timings: list[dict],
    total_record_seconds: float,
    ocr_operations: int = 0,
    uia_scans: int = 0,
) -> dict:
    """Compute Phase 9 MPF performance KPIs from per-field timing rows.

    Returns average latency per text field, dropdown, DOB, per section,
    overall verification success rate, failed field count, OCR count, and
    UIA scan count.
    """
    text_times: list[float] = []
    dropdown_times: list[float] = []
    dob_times: list[float] = []
    section_totals: dict[str, float] = {}
    verified = 0
    failed = 0
    total_active = 0

    for row in timings:
        elapsed = float(row.get("elapsed", 0.0) or 0.0)
        kind = (row.get("kind") or "text").lower()
        section = (row.get("section") or "other").strip() or "other"
        status = (row.get("status") or "").upper()
        if status in {"VERIFIED", "ALREADY_CORRECT"}:
            verified += 1
            total_active += 1
        elif status == "FAILED":
            failed += 1
            total_active += 1
        elif status == "FILLED":
            total_active += 1

        if kind == "dob":
            dob_times.append(elapsed)
        elif kind == "dropdown":
            dropdown_times.append(elapsed)
        elif kind == "text":
            text_times.append(elapsed)

        section_totals[section] = round(section_totals.get(section, 0.0) + elapsed, 4)

    def _avg(values: list[float]) -> float:
        return round(sum(values) / len(values), 4) if values else 0.0

    return {
        "avg_text_field_s": _avg(text_times),
        "avg_dropdown_s": _avg(dropdown_times),
        "avg_dob_s": _avg(dob_times),
        "section_totals_s": section_totals,
        "total_record_s": round(float(total_record_seconds), 4),
        "verification_success_rate": round(verified / total_active, 4) if total_active else 0.0,
        "failed_fields": failed,
        "ocr_operations": int(ocr_operations),
        "uia_scans": int(uia_scans),
    }
