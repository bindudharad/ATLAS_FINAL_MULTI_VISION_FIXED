"""Python context-manager launcher for the Phase 1 dedicated LEFT source-panel simulator."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.mpf_simulator.source_panel.dataset import SourceTestCase


@dataclass
class SourceSimState:
    pid: int
    hwnd: int
    title: str
    render_mode: str
    record_index: int
    record_count: int
    current_app: str
    left_scroll_y: int
    right_scroll_y: int
    left_mouse_wheels: int
    right_mouse_wheels: int
    right_controls_touched: int
    raw: dict[str, Any]


class SourcePanelSimulator:
    """Launches and controls ``source_sim_app.ps1`` for automated desktop tests."""

    def __init__(
        self,
        records: list[SourceTestCase],
        *,
        render_mode: str = "uia_richtext",
        startup_timeout: float = 15.0,
    ) -> None:
        self._records = list(records)
        self._render_mode = render_mode
        self._startup_timeout = float(startup_timeout)
        self._tmpdir: tempfile.TemporaryDirectory | None = None
        self._proc: subprocess.Popen | None = None
        self._config_path: Path | None = None
        self._state_path: Path | None = None
        self._cmd_path: Path | None = None
        self.hwnd: int = 0
        self.title: str = ""

    def __enter__(self) -> SourcePanelSimulator:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def start(self) -> SourceSimState:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="mpf_src_sim_")
        root = Path(self._tmpdir.name)
        self._config_path = root / "config.json"
        self._state_path = root / "state.json"
        self._cmd_path = root / "command.json"

        payload = {
            "render_mode": self._render_mode,
            "records": [r.to_sim_dict() for r in self._records],
        }
        self._config_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        ps_script = Path(__file__).parent / "source_sim_app.ps1"
        self._proc = subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-STA",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ps_script),
                "-ConfigPath",
                str(self._config_path),
                "-StatePath",
                str(self._state_path),
                "-CommandPath",
                str(self._cmd_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        deadline = time.time() + self._startup_timeout
        while time.time() < deadline:
            data = self._read_state_file()
            if data and int(data.get("hwnd", 0)) > 0:
                self.hwnd = int(data["hwnd"])
                self.title = str(data.get("title", ""))
                time.sleep(0.15)
                return self._parse_state(data)
            if self._proc.poll() is not None:
                raise RuntimeError(f"SourcePanelSimulator exited early with code {self._proc.returncode}")
            time.sleep(0.08)
        raise TimeoutError(f"SourcePanelSimulator did not start within {self._startup_timeout}s")

    def stop(self) -> None:
        try:
            if self._cmd_path is not None and self._proc is not None and self._proc.poll() is None:
                self._send_command({"action": "close"}, wait_snapshot=False)
                try:
                    self._proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    self._proc.terminate()
                    try:
                        self._proc.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        self._proc.kill()
        finally:
            self._proc = None
            if self._tmpdir is not None:
                try:
                    self._tmpdir.cleanup()
                except Exception:
                    pass
                self._tmpdir = None

    def load_record(self, index: int) -> SourceSimState:
        return self._send_command({"action": "load_record", "index": int(index)}, wait_snapshot=True)

    def update_text(self, text: str) -> SourceSimState:
        return self._send_command({"action": "update_text", "text": str(text)}, wait_snapshot=True)

    def read_state(self, *, refresh: bool = True) -> SourceSimState:
        if refresh:
            return self._send_command({"action": "snapshot"}, wait_snapshot=True)
        data = self._read_state_file()
        assert data is not None
        return self._parse_state(data)

    def _safe_mtime(self) -> float:
        if self._state_path is None:
            return 0.0
        for _ in range(5):
            try:
                return self._state_path.stat().st_mtime
            except FileNotFoundError:
                time.sleep(0.01)
        return 0.0

    def _read_state_file(self) -> dict[str, Any] | None:
        if self._state_path is None:
            return None
        for _ in range(8):
            try:
                raw = self._state_path.read_text(encoding="utf-8-sig")
                if raw.strip():
                    return json.loads(raw)
            except (FileNotFoundError, PermissionError, json.JSONDecodeError):
                time.sleep(0.02)
        return None

    def _send_command(self, cmd: dict[str, Any], *, wait_snapshot: bool = True) -> SourceSimState:
        assert self._cmd_path is not None
        before = self._safe_mtime()
        tmp = self._cmd_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cmd, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._cmd_path)
        if not wait_snapshot:
            data = self._read_state_file() or {}
            return self._parse_state(data)
        deadline = time.time() + 4.0
        while time.time() < deadline:
            if not self._cmd_path.exists() and self._safe_mtime() >= before:
                time.sleep(0.04)
                data = self._read_state_file()
                if data:
                    return self._parse_state(data)
            time.sleep(0.025)
        data = self._read_state_file() or {}
        return self._parse_state(data)

    @staticmethod
    def _parse_state(data: dict[str, Any]) -> SourceSimState:
        return SourceSimState(
            pid=int(data.get("pid", 0)),
            hwnd=int(data.get("hwnd", 0)),
            title=str(data.get("title", "")),
            render_mode=str(data.get("render_mode", "")),
            record_index=int(data.get("record_index", 0)),
            record_count=int(data.get("record_count", 0)),
            current_app=str(data.get("current_app", "")),
            left_scroll_y=int(data.get("left_scroll_y", 0)),
            right_scroll_y=int(data.get("right_scroll_y", 0)),
            left_mouse_wheels=int(data.get("left_mouse_wheels", 0)),
            right_mouse_wheels=int(data.get("right_mouse_wheels", 0)),
            right_controls_touched=int(data.get("right_controls_touched", 0)),
            raw=data,
        )


__all__ = ["SourcePanelSimulator", "SourceSimState"]
