"""Phases 9, 10 & 11 tests: MPF performance summary KPIs, PII-safe log
sanitization, and enhanced Dashboard telemetry + START/PAUSE/RESUME/STOP."""

from __future__ import annotations

from atlas.core.events import Event, EventType
from atlas.core.logging import sanitize_secrets
from atlas.core.metrics import summarize_mpf_record_performance
from atlas.dashboard import Dashboard


def test_mpf_performance_summary_computes_all_phase9_kpis() -> None:
    timings = [
        {"label": "App No", "kind": "text", "section": "member_basic", "status": "ALREADY_CORRECT", "elapsed": 0.01},
        {"label": "Full Name", "kind": "text", "section": "member_basic", "status": "VERIFIED", "elapsed": 0.05},
        {"label": "Date Of Birth", "kind": "dob", "section": "member_basic", "status": "VERIFIED", "elapsed": 0.12},
        {"label": "State", "kind": "dropdown", "section": "member_basic", "status": "VERIFIED", "elapsed": 0.20},
        {"label": "Cast", "kind": "dropdown", "section": "religious_astro", "status": "FAILED", "elapsed": 0.40},
        {"label": "Education", "kind": "dropdown", "section": "education_career", "status": "FILLED", "elapsed": 0.30},
    ]
    kpi = summarize_mpf_record_performance(timings, total_record_seconds=1.25, ocr_operations=2, uia_scans=4)
    assert kpi["avg_text_field_s"] == 0.03
    assert kpi["avg_dropdown_s"] == 0.3
    assert kpi["avg_dob_s"] == 0.12
    assert kpi["section_totals_s"]["member_basic"] == 0.38
    assert kpi["section_totals_s"]["religious_astro"] == 0.4
    assert kpi["failed_fields"] == 1
    # 4 confirmed (VERIFIED + ALREADY_CORRECT) out of 6 active (FILLED/UNKNOWN does NOT count as verified!)
    assert kpi["verification_success_rate"] == round(4 / 6, 4)
    assert kpi["ocr_operations"] == 2
    assert kpi["uia_scans"] == 4


def test_sanitize_secrets_redacts_tokens_and_personal_ids() -> None:
    raw = (
        "Authorization: Bearer abcdef1234567890 api_key=secret999 "
        "key=sk-test1234567890 email user.name@example.com "
        "PAN ABCDE1234F UID 1234 5678 9012"
    )
    clean = sanitize_secrets(raw)
    assert "abcdef1234567890" not in clean
    assert "secret999" not in clean
    assert "sk-test1234567890" not in clean
    assert "user.name@example.com" not in clean
    assert "ABCDE1234F" not in clean
    assert "1234 5678 9012" not in clean


def test_dashboard_controls_and_full_telemetry_snapshot() -> None:
    calls: list[str] = []
    dash = Dashboard(
        enabled=False,
        on_start=lambda: calls.append("start"),
        on_pause=lambda: calls.append("pause"),
        on_resume=lambda: calls.append("resume"),
        on_stop=lambda: calls.append("stop"),
        total_records=5,
    )
    dash.trigger_start()
    dash.trigger_pause()
    dash.trigger_resume()
    dash.trigger_stop()
    assert calls == ["start", "pause", "resume", "stop"]

    dash._handle(Event(EventType.SOURCE_READ, {"pairs": {"App No": "1", "Full Name": "X"}}))
    dash._handle(Event(EventType.MAPPING, {"mappings": [{"confidence": 0.99}], "score": 0.99}))
    dash._handle(Event(EventType.ACTION_STARTED, {"type": "type", "reason": "type Full Name"}))
    dash._handle(Event(EventType.ACTION_STARTED, {"type": "select", "reason": "select Cast"}))
    dash._handle(Event(EventType.STATE_CHANGED, {"state": "scrolling", "detail": "SCROLLING RIGHT PANEL"}))
    dash._handle(Event(EventType.VERIFICATION, {"ok": True, "status": "MATCH", "expected": "X", "observed": "X"}))
    dash._handle(Event(EventType.VERIFICATION, {"ok": False, "status": "MISMATCH", "expected": "A", "observed": "B"}))
    dash._handle(Event(EventType.RECORD_COMPLETED, {"index": 1}))
    dash._handle(Event(EventType.ERROR, {"message": "transient focus loss"}))

    snap = dash.snapshot()
    assert snap["source_status"] == "2 fields"
    assert snap["mapping_confidence"] == "99%"
    assert "Full Name" in snap["text_status"]
    assert "Cast" in snap["dropdown_status"]
    assert "SCROLLING" in snap["scroll_status"]
    assert snap["verified_fields"] == 1
    assert snap["failed_fields"] == 1
    assert snap["completed_records"] == 1
    assert snap["remaining_records"] == 4
    assert snap["error_history"] == ["transient focus loss"]
