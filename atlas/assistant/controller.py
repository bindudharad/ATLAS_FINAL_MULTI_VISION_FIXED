"""Assistant controller.

A thin command layer over :class:`~atlas.assistant.assistant.Assistant` so the
agent can be driven from the CLI, tests or any JSON client. The ``CommandServer``
exposes the same commands over a localhost HTTP endpoint.
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from atlas.core.logging import logger

ALLOWED_COMMANDS: frozenset[str] = frozenset({
    "status",
    "attach",
    "detach",
    "run",
    "stop",
    "pause",
    "resume",
    "aliases",
    "learn_alias",
    "config",
    "close",
})


class Controller:
    """Handles JSON commands for an :class:`Assistant`."""

    def __init__(self, assistant: Any) -> None:
        self._assistant = assistant

    @property
    def assistant(self) -> Any:
        return self._assistant

    def handle(self, command: dict) -> dict:
        """Dispatch a validated command dict and return a result dict."""
        if not isinstance(command, dict):
            return {"ok": False, "error": "command payload must be a JSON object"}
        name = str(command.get("command") or command.get("action") or "").strip().lower()
        if name not in ALLOWED_COMMANDS:
            return {"ok": False, "error": f"unknown command {name!r}"}
        handler = getattr(self, f"cmd_{name}", None)
        if handler is None:
            return {"ok": False, "error": f"unknown command {name!r}"}
        try:
            return handler(command)
        except Exception as exc:
            logger.warning("command {} failed: {}", name, exc)
            return {"ok": False, "command": name, "error": str(exc)}

    # -- commands ------------------------------------------------------------

    def cmd_status(self, command: dict) -> dict:
        target = self._assistant.target
        info = None
        if target is not None and getattr(target, "info", None) is not None:
            info = target.info.to_dict()
        return {
            "ok": True,
            "command": "status",
            "attached": target is not None,
            "target": info,
            "state": self._assistant.state,
        }

    def cmd_attach(self, command: dict) -> dict:
        mode = str(command.get("mode", command.get("target", "desktop"))).lower()
        if mode in {"web", "browser", "page"}:
            target = self._assistant.attach_web(
                url=command.get("url"),
                browser=str(command.get("browser", "chromium")),
                headless=bool(command.get("headless", False)),
            )
        else:
            target = self._assistant.attach_desktop(title=command.get("title"))
        return {"ok": True, "command": "attach", "target": target.info.to_dict() if target.info else {}}

    def cmd_detach(self, command: dict) -> dict:
        self._assistant.detach()
        return {"ok": True, "command": "detach"}

    def cmd_run(self, command: dict) -> dict:
        raw_max = command.get("max_records", 0)
        try:
            max_records = int(raw_max)
        except (TypeError, ValueError):
            return {"ok": False, "command": "run", "error": "max_records must be a non-negative integer"}
        if max_records < 0:
            return {"ok": False, "command": "run", "error": "max_records must be >= 0"}
        summary = self._assistant.run(max_records=max_records)
        return {"ok": True, "command": "run", "summary": summary.to_dict()}

    def cmd_stop(self, command: dict) -> dict:
        self._assistant.stop()
        return {"ok": True, "command": "stop"}

    def cmd_pause(self, command: dict) -> dict:
        self._assistant.pause()
        return {"ok": True, "command": "pause"}

    def cmd_resume(self, command: dict) -> dict:
        self._assistant.resume()
        return {"ok": True, "command": "resume"}

    def cmd_aliases(self, command: dict) -> dict:
        return {"ok": True, "command": "aliases", "aliases": self._assistant.memory.all_aliases()}

    def cmd_learn_alias(self, command: dict) -> dict:
        variant = str(command.get("variant", ""))
        canonical = str(command.get("canonical", ""))
        if not variant or not canonical:
            return {"ok": False, "command": "learn_alias", "error": "variant and canonical required"}
        self._assistant.memory.learn_alias(variant, canonical)
        self._assistant.mapper.aliases.learn(variant, canonical)
        return {"ok": True, "command": "learn_alias"}

    def cmd_config(self, command: dict) -> dict:
        cfg = self._assistant.config
        try:
            data = cfg.to_dict(redact_secrets=True)
        except TypeError:
            data = cfg.to_dict()
        return {"ok": True, "command": "config", "config": data}

    def cmd_close(self, command: dict) -> dict:
        self._assistant.close()
        return {"ok": True, "command": "close"}


class _Handler(BaseHTTPRequestHandler):
    server: Any  # ThreadingHTTPServer with attached controller/auth attributes

    def _send_json(self, status: int, data: dict) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _is_authorized(self) -> bool:
        expected = getattr(self.server, "api_token", "") or ""
        if not expected:
            return True
        provided = (self.headers.get("X-Atlas-Token") or "").strip()
        if not provided:
            auth = (self.headers.get("Authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                provided = auth[7:].strip()
        if not provided:
            return False
        return hmac.compare_digest(provided, expected)

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        path = (self.path or "").split("?", 1)[0].rstrip("/") or "/"
        if path != "/command":
            self._send_json(404, {"ok": False, "error": f"unknown endpoint {path!r}; use /command"})
            return
        if not self._is_authorized():
            self._send_json(401, {"ok": False, "error": "unauthorized: valid X-Atlas-Token or Bearer token required"})
            return
        max_bytes = int(getattr(self.server, "max_body_bytes", 65536))
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            self._send_json(400, {"ok": False, "error": "invalid Content-Length"})
            return
        if length < 0 or length > max_bytes:
            self._send_json(413, {"ok": False, "error": f"request body exceeds limit ({max_bytes} bytes)"})
            return
        body = self.rfile.read(length) if length else b"{}"
        try:
            command = json.loads(body.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "error": "invalid JSON payload"})
            return
        result = self.server.controller.handle(command)
        self._send_json(200, result)

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        path = (self.path or "").split("?", 1)[0].rstrip("/") or "/"
        if path not in {"/", "/health", "/command"}:
            self._send_json(404, {"ok": False, "error": f"unknown endpoint {path!r}"})
            return
        self._send_json(
            200,
            {
                "ok": True,
                "endpoint": "/command",
                "auth_required": bool(getattr(self.server, "api_token", "")),
            },
        )

    def log_message(self, fmt: str, *args: Any) -> None:  # silence request logging
        pass


class CommandServer:
    """Localhost HTTP server exposing the controller's commands with token auth."""

    def __init__(
        self,
        controller: Controller,
        host: str = "127.0.0.1",
        port: int = 19768,
        *,
        api_token: str | None = None,
        require_auth: bool = True,
        max_body_bytes: int = 65536,
    ) -> None:
        self._controller = controller
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._host = host
        self._port = port
        self._max_body_bytes = max(1024, int(max_body_bytes))
        if not require_auth:
            self._api_token = ""
        elif api_token:
            self._api_token = str(api_token).strip()
        else:
            cfg = getattr(getattr(controller, "assistant", None), "config", None)
            cfg_tok = str(getattr(getattr(cfg, "controller", None), "api_token", "") or "").strip()
            self._api_token = cfg_tok or secrets.token_urlsafe(24)

    def start(self) -> None:
        if self._server is not None:
            return
        self._server = ThreadingHTTPServer((self._host, self._port), _Handler)
        self._server.controller = self._controller  # type: ignore[attr-defined]
        self._server.api_token = self._api_token  # type: ignore[attr-defined]
        self._server.max_body_bytes = self._max_body_bytes  # type: ignore[attr-defined]
        self._thread = threading.Thread(target=self._server.serve_forever, name="atlas-controller", daemon=True)
        self._thread.start()
        logger.info(
            "command server listening on {}:{} (auth={})",
            self._host, self._port, "token" if self._api_token else "disabled",
        )

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    @property
    def controller(self) -> Controller:
        return self._controller

    @property
    def api_token(self) -> str:
        return self._api_token

    @property
    def url(self) -> str:
        return f"http://{self._host}:{self._port}"


__all__ = ["ALLOWED_COMMANDS", "Controller", "CommandServer"]
