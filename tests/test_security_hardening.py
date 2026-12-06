"""Security hardening, duplicate-submission ledger, and reliability regression tests."""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

import package_zip
from atlas.act.models import Action, ActionResult, ActionType
from atlas.act.sandbox import ExecutionSandbox, SandboxConfig, TargetInfo as SandboxTarget
from atlas.assistant.controller import CommandServer, Controller
from atlas.config import load_config
from atlas.core.logging import sanitize_secrets
from atlas.core.states import AgentState
from atlas.mapping.mapper import SemanticMapper
from atlas.mapping.uia_map import UiaFieldMap
from atlas.memory.store import MemoryStore
from atlas.observe.uia import UiaNode
from atlas.target.base import TargetInfo
from atlas.understanding.source import SourceRecord
from atlas.universal.smart_wait import SmartWait
from atlas.vision.capture import ClientArea
from atlas.vision.models import BBox, SceneDescription
from atlas.vision.providers import MockVisionProvider
from atlas.vision.scene import SceneAnalyzer
from atlas.workflow.loop import AgentLoop


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _FakeAssistant:
    def __init__(self, cfg=None) -> None:
        self.target = MagicMock(info=TargetInfo(name="desktop", title="Fake", process_id=1))
        self.memory = MemoryStore(":memory:")
        self.mapper = SemanticMapper()
        self.config = cfg or load_config()
        self.state = AgentState.WATCHING.value

    def stop(self) -> None:
        pass

    def pause(self) -> None:
        pass

    def resume(self) -> None:
        pass

    def detach(self) -> None:
        self.target = None

    def close(self) -> None:
        self.memory.close()


def test_config_to_dict_redacts_api_keys_and_controller_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VISION_API_KEY", "sk-test-vision-secret-1234567890")
    monkeypatch.setenv("REASONING_API_KEY", "sk-test-reason-secret-0987654321")
    monkeypatch.setenv("CONTROLLER_API_TOKEN", "my-super-secret-controller-token")

    cfg = load_config()
    redacted = cfg.to_dict()
    assert redacted["vision"]["api_key"] == "***REDACTED***"
    assert redacted["reasoning"]["api_key"] == "***REDACTED***"
    assert redacted["controller"]["api_token"] == "***REDACTED***"

    raw = cfg.to_dict(redact_secrets=False)
    assert raw["vision"]["api_key"] == "sk-test-vision-secret-1234567890"


def test_command_server_enforces_token_auth_strict_paths_and_body_limits() -> None:
    port = _free_port()
    asst = _FakeAssistant()
    ctrl = Controller(asst)
    srv = CommandServer(ctrl, host="127.0.0.1", port=port, api_token="test-token-xyz", max_body_bytes=1024)
    srv.start()
    try:
        # 1) GET /health works and reports auth_required=True
        with urllib.request.urlopen(f"{srv.url}/health", timeout=3.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["ok"] is True
            assert data["auth_required"] is True

        # 2) POST /command without token -> 401 Unauthorized
        req = urllib.request.Request(
            f"{srv.url}/command",
            data=b'{"command":"status"}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=3.0)
        assert exc.value.code == 401

        # 3) POST /wrongpath -> 404 Not Found
        req_bad = urllib.request.Request(
            f"{srv.url}/other",
            data=b'{"command":"status"}',
            headers={"Content-Type": "application/json", "X-Atlas-Token": "test-token-xyz"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_bad, timeout=3.0)
        assert exc.value.code == 404

        # 4) POST /command with X-Atlas-Token -> 200 OK
        req_ok = urllib.request.Request(
            f"{srv.url}/command",
            data=b'{"command":"status"}',
            headers={"Content-Type": "application/json", "X-Atlas-Token": "test-token-xyz"},
            method="POST",
        )
        with urllib.request.urlopen(req_ok, timeout=3.0) as resp:
            assert resp.status == 200
            body = json.loads(resp.read().decode("utf-8"))
            assert body["ok"] is True
            assert body["command"] == "status"

        # 5) POST /command with Bearer token & oversized body -> 413
        req_big = urllib.request.Request(
            f"{srv.url}/command",
            data=b"x" * 2048,
            headers={"Content-Type": "application/json", "Authorization": "Bearer test-token-xyz"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_big, timeout=3.0)
        assert exc.value.code == 413

        # 6) POST /command with malformed JSON -> 400
        req_mal = urllib.request.Request(
            f"{srv.url}/command",
            data=b"{bad json",
            headers={"Content-Type": "application/json", "X-Atlas-Token": "test-token-xyz"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_mal, timeout=3.0)
        assert exc.value.code == 400
    finally:
        srv.stop()
        asst.close()


def test_persistent_duplicate_submission_ledger_blocks_resubmit_across_restarts(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    # Session 1 marks App No 31850251 as SUBMITTED (e.g. crash before confirmation)
    with MemoryStore(db_path) as store1:
        store1.set_record_state("31850251", "SUBMITTED", "clicked upload")

    # Session 2 restarts with a fresh MemoryStore & AgentLoop on the same DB
    with MemoryStore(db_path) as store2:
        assert store2.is_record_locked_from_resubmit("31850251") is True
        executor = MagicMock()
        fm = UiaFieldMap(
            upload_button=UiaNode(name="Upload Details", control_type="Button", rect=BBox(100, 500, 120, 32)),
        )
        loop = AgentLoop(
            target=MagicMock(),
            source_reader=MagicMock(),
            mapper=SemanticMapper(),
            planner=MagicMock(),
            executor=executor,
            memory=store2,
            field_map=fm,
        )
        rec = SourceRecord(pairs={"App No": "31850251", "Full Name": "TEST USER"}, ordered_labels=["App No", "Full Name"])
        res = loop._submit_field_driven(rec, index=1)
        assert res is not None
        assert res.success is False
        assert "duplicate submission blocked" in res.message.lower()
        executor.execute.assert_not_called()


def test_package_zip_excludes_secrets_git_db_and_excel() -> None:
    files = package_zip.iter_files()
    rel = {p.relative_to(package_zip.ROOT).as_posix() for p in files}
    assert ".env" not in rel
    assert "memory.db" not in rel
    assert not any(r.startswith(".git/") or "/.git/" in r for r in rel)
    assert not any(r.endswith((".db", ".sqlite", ".sqlite3", ".xlsx", ".log", ".mp4")) for r in rel)


def test_smart_wait_dom_change_uses_valid_field_fingerprint_js() -> None:
    class _FakePage:
        def __init__(self) -> None:
            self.calls = 0

        def evaluate(self, js: str):
            assert "querySelectorAll" in js
            self.calls += 1
            return {"fields": self.calls, "labels": [], "options": []}

    page = _FakePage()
    pred = SmartWait.dom_change(page, baseline={"fields": 1, "labels": [], "options": []})
    assert pred() is False  # calls == 1 == baseline
    assert pred() is True   # calls == 2 != baseline


def test_sandbox_increments_blocked_actions_counter() -> None:
    sbx = ExecutionSandbox(SandboxConfig(check_mouse=True, auto_refocus=False))
    # Not attached -> click blocked
    ok, _ = sbx.validate_click(10, 10)
    assert ok is False
    assert sbx._blocked_actions == 1

    # Attached pid=0 -> outside client rect blocked
    sbx.attach(SandboxTarget(handle=1234, pid=0, tid=0, class_name="Chrome", title="T", exe_name="chrome.exe", client_rect=(0, 0, 100, 100)))
    try:
        ok2, _ = sbx.validate_click(500, 500)
        assert ok2 is False
        assert sbx._blocked_actions == 1  # reset on attach(), incremented to 1 on block
    finally:
        sbx.detach()


def test_scene_analyzer_enforces_cache_size_eviction() -> None:
    provider = MockVisionProvider()
    analyzer = SceneAnalyzer(provider, cache_ttl=60.0, cache_size=3)
    for i in range(6):
        img = np.full((32, 32, 3), i * 30, dtype=np.uint8)
        analyzer.analyze(ClientArea(image=img, left=0, top=0, width=32, height=32), window_title="T")
    assert len(analyzer._cache) <= 3


def test_sanitize_secrets_redacts_tokens_and_indian_pii() -> None:
    sample = "Authorization: Bearer abc123xyz sk-1234567890abcdefghijklmnop user@example.com ABCDE1234F 1234 5678 9012"
    cleaned = sanitize_secrets(sample)
    assert "abc123xyz" not in cleaned
    assert "sk-1234567890" not in cleaned
    assert "user@example.com" not in cleaned
    assert "ABCDE1234F" not in cleaned
    assert "1234 5678 9012" not in cleaned


def test_prune_old_screenshots_enforces_retention_limit(tmp_path: Path) -> None:
    import os
    from atlas.vision.capture import prune_old_screenshots

    for i in range(7):
        f = tmp_path / f"{i:04d}-shot.png"
        f.write_bytes(b"png")
        os.utime(f, (1000 + i * 10, 1000 + i * 10))
    removed = prune_old_screenshots(tmp_path, max_files=3)
    assert removed == 4
    remaining = sorted(p.name for p in tmp_path.glob("*.png"))
    assert remaining == ["0004-shot.png", "0005-shot.png", "0006-shot.png"]


def test_mpf_source_reader_uia_mode_never_triggers_ocr() -> None:
    from atlas.understanding.mpf_source_reader import MpfSourceReader

    ocr_called = False

    class _FakeBackend:
        available = True

        def client_origin(self, _hwnd: int) -> tuple[int, int]:
            return (0, 0)

        def client_size(self, _hwnd: int) -> tuple[int, int]:
            return (1200, 800)

        def descendants(self, _hwnd: int) -> list:
            return []

    reader = MpfSourceReader(backend=_FakeBackend())  # type: ignore[arg-type]

    def _boom(*_a, **_k):
        nonlocal ocr_called
        ocr_called = True
        raise AssertionError("OCR must never be invoked when mode='uia'")

    reader._extract_ocr_scrolled_channel = _boom  # type: ignore[method-assign]
    res = reader.read_window(999999, mode="uia", force=True)
    assert ocr_called is False
    assert res.validation.extracted_count == 0
