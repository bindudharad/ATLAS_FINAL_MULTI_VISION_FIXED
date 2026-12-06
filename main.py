#!/usr/bin/env python3
"""ATLAS AI - command line entry point.

Commands
--------
  run     attach to a target and run the data-entry loop once
  serve   start the localhost JSON command server
  doctor  print an environment / dependency report
  version print the version and exit

Examples
--------
  python main.py run --web --url http://localhost:5173 --max-records 3
  python main.py run --title "Customer Entry"
  python main.py serve --port 19768
  python main.py doctor
"""

from __future__ import annotations

import argparse
import json
import sys

from atlas import APP_NAME, __version__
from atlas.config import load_config
from atlas.core.logging import logger, setup_logging


def _config(args: argparse.Namespace) -> object:
    return load_config()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="atlas", description=f"{APP_NAME} v{__version__}")
    parser.add_argument("--log-level", default="", help="override LOG_LEVEL (DEBUG/INFO/WARNING/ERROR)")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="attach and run the loop")
    target = run.add_mutually_exclusive_group(required=False)
    target.add_argument("--web", action="store_true", help="attach to a web page (Playwright)")
    target.add_argument("--title", metavar="TITLE", help="attach to a desktop window by title")
    target.add_argument("--attach", action="store_true", help="click-to-attach: wait for the user to click the target window (reliable for Electron/Chrome apps)")
    run.add_argument("--mode", choices=["auto", "web", "desktop", "click"], default=None,
                     help="attach strategy: auto = universal attach-first (never relaunches an "
                          "existing browser/target); web = open a URL; desktop = attach by title; "
                          "click = user clicks the target window")
    run.add_argument("--auto", action="store_true",
                     help="alias for --mode auto (universal attach-first)")
    run.add_argument("--app-name", default="", help="auto mode: expected application name hint")
    run.add_argument("--url", default="http://localhost:5173", help="web URL (default http://localhost:5173)")
    run.add_argument("--browser", choices=["chromium", "firefox", "webkit"], default="chromium")
    run.add_argument("--headless", action="store_true", help="run the browser headless")
    run.add_argument("--max-records", type=int, default=0, help="stop after N records (0 = unlimited)")
    run.add_argument("--overlay", action="store_true", help="enable the floating debug dashboard (off by default - see --no-overlay)")
    run.add_argument("--no-overlay", action="store_true", help="disable the floating overlay (kept for backwards compatibility; overlay is already off by default)")
    run.add_argument("--json", action="store_true", help="print the summary as JSON")
    run.add_argument("--anchor", action="store_true", help="desktop: wait for your click on the first form field, build a UIA field map, then run")
    run.add_argument("--out", default="debug/mpf", help="debug/session output directory (default debug/mpf)")

    serve = sub.add_parser("serve", help="start the JSON command server")
    serve.add_argument("--port", type=int, default=0, help="port (default: CONTROLLER_COMMAND_PORT)")

    sub.add_parser("doctor", help="environment report")
    sub.add_parser("version", help="print version")

    diag = sub.add_parser("diagnose", help="dump a diagnostic snapshot of a target window")
    diag.add_argument("--title", default="MPF", help="window title to attach to (substring match)")
    diag.add_argument("--out", default="debug/mpf", help="output directory")

    mpf_read = sub.add_parser(
        "mpf-read",
        help="read-only LEFT source panel extraction (never touches right-side form or uploads)",
    )
    mpf_read.add_argument("--records", type=int, default=1, help="number of records to read (default 1)")
    mpf_read.add_argument("--title", default="MPF", help="running MPF window title substring (default MPF)")
    mpf_read.add_argument("--mode", choices=["auto", "uia", "ocr"], default="auto", help="extraction channel mode")
    mpf_read.add_argument("--out", default="debug/mpf_read", help="output directory for structured JSON & validation reports")
    mpf_read.add_argument("--json", action="store_true", help="print full structured JSON output to stdout")
    mpf_read.add_argument("--simulator", action="store_true", help="run offline against the dedicated Phase 1 source-panel simulator")
    mpf_read.add_argument(
        "--sim-render",
        choices=["uia_richtext", "visual_ocr_only", "uia_labels"],
        default="uia_richtext",
        help="simulator rendering mode when --simulator is enabled",
    )

    return parser


def _setup(args: argparse.Namespace) -> object:
    config = _config(args)
    level = (args.log_level or config.log.level) if getattr(config, "log", None) else args.log_level
    setup_logging(level.upper(), config.log.folder)
    return config


def _target_client_rect(assistant: object) -> tuple[int, int, int, int] | None:
    """Best-effort (left, top, right, bottom) client rect of the attached
    target, for the dashboard to position itself clear of - returns None
    (dashboard falls back to a fixed screen corner) if unavailable."""
    try:
        info = getattr(getattr(assistant, "target", None), "info", None)
        rect = getattr(info, "client_rect", None)
        if rect and len(rect) == 4:
            return tuple(int(v) for v in rect)  # type: ignore[return-value]
    except Exception:
        pass
    return None


def cmd_run(args: argparse.Namespace) -> int:
    from atlas.assistant import Assistant
    from atlas.dashboard import Dashboard
    from atlas.target.web import WebTarget

    config = _setup(args)
    # NOTE (reliability fix): the debug dashboard now defaults to OFF.
    # A real run's screen recording showed this exact window ("ATLAS AI -
    # MPF Data Entry") parked directly on top of the MPF source panel for
    # the whole session (Dashboard._run only ever set a fixed size, never a
    # position, so tkinter placed it wherever the window manager defaults
    # to - which overlapped the source panel here). Any field whose source
    # value needed an OCR read in that region came back empty and was
    # skipped as NO_SOURCE (Gender, House Type, Pada, Blood Group,
    # Complexion, Education in that run) even though the value was plainly
    # visible in the source panel underneath the dashboard. Dashboard now
    # also positions itself clear of the attached target and excludes
    # itself from screen capture on Windows (see atlas/dashboard.py), but
    # defaulting it off removes the risk entirely for anyone who doesn't
    # explicitly ask for the live view with --overlay.
    dashboard = Dashboard(enabled=args.overlay and not args.no_overlay)
    mode = args.mode or (
        "auto" if args.auto else
        "web" if args.web else
        "desktop" if args.title else
        "click"
    )
    with Assistant(config) as assistant:
        if mode == "auto":
            # Universal attach-first: DISCOVER -> CLASSIFY -> ATTACH. Uses the
            # existing window/browser/tab; only launches a fresh browser when no
            # target exists anywhere AND AUTO_LAUNCH_TARGET=true.
            print("AUTO ATTACH MODE: scanning for an existing target ...")
            target = assistant.attach_auto(
                title=args.title or None,
                url=args.url,
                app_name=args.app_name or None,
            )
        elif mode == "web":
            assistant.attach_web(url=args.url, browser=args.browser, headless=args.headless)
        elif mode == "desktop":
            assistant.attach_desktop(title=args.title)
        else:
            # Click-to-attach mode (Step 8): user clicks the target window,
            # then clicks the first editable field, then autonomous entry.
            print("ATTACH MODE: click the MPF application window to attach ...")
            assistant.attach_desktop_by_click()
        dashboard.set_controls(
            on_pause=assistant.pause,
            on_resume=assistant.resume,
            on_stop=assistant.stop,
            total_records=args.max_records,
        )
        dashboard.start(target_rect_provider=lambda: _target_client_rect(assistant))
        print(f"attached: {assistant.target.info.to_dict()}")
        if mode in {"auto", "web"} and isinstance(assistant.target, WebTarget):
            summary = assistant.run(max_records=args.max_records, out_dir=args.out)
        else:
            # Desktop targets use the interactive anchored flow by default
            # (Step 7): attach -> WAITING_FOR_START_FIELD -> user clicks the
            # first editable field -> build field map -> autonomous entry.
            print("waiting for you to click the first editable field in the form's RIGHT panel ...")
            summary = assistant.run_anchored(max_records=args.max_records, out_dir=args.out)
        dashboard.stop()
        result = summary.to_dict()
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        else:
            print(f"records: {len(result['records'])}  completed: {result['completed']}  "
                  f"failed: {result['failed']}  duration: {result['total_duration']:.1f}s")
            if result.get("stopped_reason"):
                print(f"stopped: {result['stopped_reason']}")
    return 0 if result["failed"] == 0 else 1


def cmd_serve(args: argparse.Namespace) -> int:
    from atlas.assistant import Assistant, CommandServer, Controller

    config = _setup(args)
    with Assistant(config) as assistant:
        controller = Controller(assistant)
        port = args.port or config.controller.command_port
        server = CommandServer(
            controller,
            host="127.0.0.1",
            port=port,
            api_token=config.controller.api_token or None,
        )
        server.start()
        token_mode = "configured CONTROLLER_API_TOKEN" if config.controller.api_token else "ephemeral session token"
        print(f"ATLAS AI command server: {server.url}  (auth: {token_mode}, Ctrl+C to stop)")
        if not config.controller.api_token:
            print(f"X-Atlas-Token: {server.api_token}")
        try:
            import time

            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
        finally:
            server.stop()
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    _setup(args)
    required_checks: list[tuple[str, bool, str]] = []
    optional_checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str, *, optional: bool = False) -> None:
        (optional_checks if optional else required_checks).append((name, ok, detail))

    check("python >= 3.10", sys.version_info[:2] >= (3, 10), sys.version.split()[0])

    for module in (
        "numpy", "PIL", "mss", "loguru", "rapidfuzz", "requests",
        "dotenv", "win32gui", "pywinauto", "cv2", "psutil", "pyautogui", "pyperclip",
    ):
        try:
            __import__(module)
            check(module, True, "ok")
        except Exception as exc:
            check(module, False, str(exc))

    for optional in ("paddleocr", "playwright", "openpyxl"):
        try:
            __import__(optional)
            check(optional, True, "ok", optional=True)
        except Exception as exc:
            check(optional, False, str(exc), optional=True)

    try:
        import pyautogui

        check("screen size", True, str(pyautogui.size()))
    except Exception as exc:
        check("screen size", False, str(exc))

    ok = True
    for name, passed, detail in required_checks:
        flag = "ok " if passed else "MISS"
        print(f"[{flag}] {name:16s} {detail}")
        ok = ok and passed
    for name, passed, detail in optional_checks:
        flag = "ok " if passed else "OPT "
        print(f"[{flag}] {name:16s} {detail} (optional)")
    print(f"version: {APP_NAME} {__version__}")
    return 0 if ok else 1


def cmd_version(args: argparse.Namespace) -> int:
    print(f"{APP_NAME} {__version__}")
    return 0


def cmd_diagnose(args: argparse.Namespace) -> int:
    from atlas.diagnostics import Diagnostics
    from atlas.observe.window import AttachError

    _setup(args)
    diag = Diagnostics()
    try:
        folder = diag.run(out_dir=args.out, title=args.title)
    except AttachError as exc:
        print(
            f"error: {exc}\n"
            f"Open the MPF (Download and Upload Form) window first, then re-run:\n"
            f"  python main.py diagnose --title \"{args.title}\"",
            file=sys.stderr,
        )
        return 1
    finally:
        diag.close()
    print(f"diagnostics written to {folder}")
    return 0


def cmd_mpf_read(args: argparse.Namespace) -> int:
    """Read-only LEFT source panel extraction (never touches right-side form or uploads)."""
    import time
    from pathlib import Path

    from atlas.understanding.mpf_source_reader import MpfSourceReader
    from atlas.vision.capture import WindowGeometry

    _setup(args)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target_records = max(1, int(args.records))
    results_payload: list[dict] = []

    if args.simulator:
        from tools.mpf_simulator.source_panel import SourcePanelSimulator, generate_phase1_dataset

        cases = generate_phase1_dataset(count=target_records, seed=2026)
        with SourcePanelSimulator(cases, render_mode=args.sim_render) as sim:
            with MpfSourceReader() as reader:
                for idx in range(target_records):
                    if idx > 0:
                        sim.load_record(idx)
                    res = reader.read_window(sim.hwnd, mode=args.mode, force=True, title=sim.title)
                    rec_path = out_dir / f"record_{idx + 1}.json"
                    val_path = out_dir / f"validation_{idx + 1}.json"
                    rec_path.write_text(json.dumps(res.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
                    val_path.write_text(
                        json.dumps(res.validation.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    results_payload.append(res.to_dict())
                    if not args.json:
                        v = res.validation
                        print(
                            f"[mpf-read {idx + 1}/{target_records}] app_no={res.record_key or '?'} "
                            f"valid={v.valid} completeness={v.completeness_pct:.1f}% "
                            f"extracted={v.extracted_count}/{v.total_schema_fields} "
                            f"time={res.timings.total_s * 1000:.1f}ms "
                            f"scrolls={res.timings.scroll_operations} ocr={res.timings.ocr_calls}"
                        )
    else:
        t_att = time.perf_counter()
        best = WindowGeometry.best_window_by_title(args.title)
        attach_s = time.perf_counter() - t_att
        if best is None or not best.get("handle"):
            print(
                f"error: no running window matching {args.title!r} found.\n"
                f"Open MPF Form Filling Software (7.3) or run with --simulator for offline testing:\n"
                f"  python main.py mpf-read --simulator --records {target_records}",
                file=sys.stderr,
            )
            return 1
        hwnd = int(best["handle"])
        win_title = str(best.get("title", ""))
        with MpfSourceReader() as reader:
            seen_keys: set[str] = set()
            for idx in range(target_records):
                res = reader.read_window(hwnd, mode=args.mode, force=True, title=win_title)
                res.timings.attach_s = attach_s if idx == 0 else 0.0
                rec_path = out_dir / f"record_{idx + 1}.json"
                val_path = out_dir / f"validation_{idx + 1}.json"
                rec_path.write_text(json.dumps(res.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
                val_path.write_text(
                    json.dumps(res.validation.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
                )
                results_payload.append(res.to_dict())
                if res.record_key:
                    seen_keys.add(res.record_key)
                if not args.json:
                    v = res.validation
                    print(
                        f"[mpf-read {idx + 1}/{target_records}] app_no={res.record_key or '?'} "
                        f"valid={v.valid} completeness={v.completeness_pct:.1f}% "
                        f"extracted={v.extracted_count}/{v.total_schema_fields} "
                        f"time={res.timings.total_s * 1000:.1f}ms "
                        f"scrolls={res.timings.scroll_operations} ocr={res.timings.ocr_calls}"
                    )

    if args.json:
        print(json.dumps(results_payload[0] if len(results_payload) == 1 else results_payload, ensure_ascii=False, indent=2))
    else:
        print(f"read-only extraction complete -> {out_dir}")
    all_valid = all(r["validation"]["valid"] for r in results_payload)
    return 0 if all_valid else 1


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    handlers = {
        "run": cmd_run,
        "serve": cmd_serve,
        "doctor": cmd_doctor,
        "version": cmd_version,
        "diagnose": cmd_diagnose,
        "mpf-read": cmd_mpf_read,
    }
    handler = handlers.get(args.command)
    if handler is None:
        print(f"unknown command: {args.command}", file=sys.stderr)
        return 2
    try:
        return handler(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        logger.exception("command {} failed", args.command)
        return 1


if __name__ == "__main__":
    sys.exit(main())
