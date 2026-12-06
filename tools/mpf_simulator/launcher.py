"""Python controller & lifecycle wrapper for the native WinForms MPF simulator."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from tools.mpf_simulator.synthetic_records import (
    MPF_CATALOGS,
    MPF_FIELD_SPECS,
    SyntheticRecord,
    generate_batch,
)


class MpfSimulator:
    """Launches and controls the live native .NET WinForms MPF v7.3 simulator.

    Exposes the real Windows HWND (for pywinauto/UIA/Win32 automation) plus an
    authoritative file-based STA-safe IPC bridge to inspect exact runtime
    control values, upload history, scroll positions, and inject failures.
    """

    def __init__(
        self,
        records: list[SyntheticRecord] | None = None,
        *,
        confirm_delay_ms: int = 0,
        upload_delay_ms: int = 120,
        download_delay_ms: int = 100,
        upload_error: bool = False,
        stick_previous_record: bool = False,
        dependent_delay_ms: int = 0,
    ) -> None:
        self.records = list(records) if records is not None else generate_batch(3)
        self._init_faults = {
            "confirm_delay_ms": int(confirm_delay_ms),
            "upload_delay_ms": int(upload_delay_ms),
            "download_delay_ms": int(download_delay_ms),
            "upload_error": bool(upload_error),
            "stick_previous_record": bool(stick_previous_record),
            "dependent_delay_ms": int(dependent_delay_ms),
        }
        self._tmpdir: tempfile.TemporaryDirectory | None = None
        self._proc: subprocess.Popen | None = None
        self._state_path: Path | None = None
        self._cmd_path: Path | None = None
        self.hwnd: int = 0

    def start(self, timeout: float = 15.0) -> MpfSimulator:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="atlas_mpf_sim_")
        root = Path(self._tmpdir.name)
        cfg_path = root / "config.json"
        self._state_path = root / "state.json"
        self._cmd_path = root / "cmd.json"

        payload = {
            "records": [r.to_simulator_payload() for r in self.records],
            "catalogs": MPF_CATALOGS,
            "field_specs": [
                {
                    "section": sec,
                    "left_label": left_lbl,
                    "right_label": right_lbl,
                    "schema_key": key,
                    "widget_type": wtype,
                }
                for sec, left_lbl, right_lbl, key, wtype in MPF_FIELD_SPECS
            ],
            **self._init_faults,
        }
        cfg_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        ps1 = Path(__file__).with_name("mpf_sim_app.ps1")
        self._proc = subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-STA",
                "-File",
                str(ps1),
                "-ConfigPath",
                str(cfg_path),
                "-StatePath",
                str(self._state_path),
                "-CommandPath",
                str(self._cmd_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        deadline = time.time() + timeout
        while time.time() < deadline:
            if self._proc.poll() is not None:
                err = (self._proc.stderr.read() or b"").decode("utf-8", errors="replace") if self._proc.stderr else ""
                raise RuntimeError(f"MPF simulator exited early (code={self._proc.returncode}): {err}")
            if self._state_path.exists():
                state = self._read_state_file()
                if state and state.get("hwnd"):
                    self.hwnd = int(state["hwnd"])
                    return self
            time.sleep(0.1)
        self.close()
        raise TimeoutError(f"MPF simulator did not initialize within {timeout}s")

    def _safe_state_mtime(self) -> float:
        if self._state_path is None:
            return 0.0
        try:
            return self._state_path.stat().st_mtime
        except OSError:
            return 0.0

    def _send_cmd(self, payload: dict[str, Any], wait_sync: bool = True) -> None:
        if self._cmd_path is None:
            return
        before_mtime = self._safe_state_mtime()
        tmp = self._cmd_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(self._cmd_path)
        if not wait_sync:
            return
        deadline = time.time() + 3.0
        while time.time() < deadline:
            if not self._cmd_path.exists():
                cur_mtime = self._safe_state_mtime()
                if cur_mtime > 0.0 and cur_mtime >= before_mtime:
                    time.sleep(0.04)
                    return
            time.sleep(0.03)

    def _read_state_file(self) -> dict[str, Any]:
        if self._state_path is None:
            return {}
        for _ in range(10):
            try:
                return json.loads(self._state_path.read_text(encoding="utf-8-sig"))
            except Exception:
                time.sleep(0.03)
        return {}

    def get_state(self, refresh: bool = True) -> dict[str, Any]:
        if refresh:
            self._send_cmd({"action": "snapshot"}, wait_sync=True)
        return self._read_state_file()

    def get_control_values(self) -> dict[str, str]:
        return dict(self.get_state(refresh=True).get("values") or {})

    def get_uploads(self) -> list[dict[str, Any]]:
        return list(self.get_state(refresh=True).get("uploads") or [])

    def set_faults(self, **faults: Any) -> None:
        self._send_cmd({"action": "set_faults", "faults": faults}, wait_sync=True)

    def load_record(self, index: int) -> None:
        self._send_cmd({"action": "load_record", "index": int(index)}, wait_sync=True)

    def steal_focus(self, duration_ms: int = 300) -> None:
        self._send_cmd({"action": "steal_focus", "duration_ms": int(duration_ms)}, wait_sync=False)

    def close(self) -> None:
        if self._proc is not None:
            try:
                self._send_cmd({"action": "close"}, wait_sync=False)
                self._proc.wait(timeout=3.0)
            except Exception:
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=2.0)
                except Exception:
                    self._proc.kill()
            self._proc = None
        if self._tmpdir is not None:
            try:
                self._tmpdir.cleanup()
            except Exception:
                pass
            self._tmpdir = None

    def __enter__(self) -> MpfSimulator:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.close()
