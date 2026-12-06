# Known Issues and Technical Debt

**Document Purpose:** Comprehensive register of every verified code defect, dead/unused config, packaging gap, and technical-debt item discovered during our read-only codebase audit. Per Rule 1 (documentation-only), **none of these were silently altered** — they are documented accurately with exact file and line references for future engineering sprints.  
**Implementation Status:** `VERIFIED` (100% confirmed in source code)

---

## 1. Verified Functional Defects & Bugs

| ID | File & Line | Defect Description | Verified Impact |
| :---: | :--- | :--- | :--- |
| **BUG-01** | `atlas/observe/uia.py:2234` | `UiaBackend.open_combo_popup_rect()` calls `self._cached_node_at(handle, bbox)`, a method that does not exist anywhere in `UiaBackend`. | Raises `AttributeError` swallowed by `except Exception: pass` and always returns `None`, disabling the Win32 `ComboLBox` popup rect provider used by `ControlEngine.select_option` and `VisualDropdownNavigator`. |
| **BUG-02** | `atlas/universal/smart_wait.py:92` | `SmartWait.dom_change()` imports `from atlas.web.fields import form_fingerprint_js`, whereas `atlas/web/fields.py:23` defines `field_fingerprint_js`. | `ImportError` is caught inside `except Exception: return False`, causing `SmartWait.dom_change()` to silently return `False` until timeout. |
| **BUG-03** | `atlas/workflow/scroller.py:473` | `PanelScroller._drag_scroll()` sets `cx = container.rect.center[0]` instead of `bar.rect.center[0]`. | Scrollbar thumb drag begins horizontally in the center of the container panel instead of on the vertical scrollbar track. |
| **BUG-04** | `atlas/workflow/loop.py:993-1005` | In `_run_record_field_driven()`, Pass 2 completeness triggers whenever `queue.blockers()` is non-empty (which includes `FieldStatus.FILLED` = `UNKNOWN` verification), but the reset loop only resets `target.failed or target.status is FieldStatus.RETRY_PENDING`. | A `FILLED` target is never re-queued in Pass 2 yet continues blocking form submission. |
| **BUG-05** | `atlas/vision/providers.py` (`SCENE_PROMPT` vs. `_parse_scene`) | `OpenAIVisionProvider.SCENE_PROMPT` instructs VLMs to emit top-level `"x"`, `"y"`, `"width"`, `"height"` inside each element object, while `_parse_scene()` reads nested `item["bbox" \| "box" \| "bounds"]`. | Live OpenAI/DeepSeek VLM responses strictly obeying the prompt could lose element bounding boxes unless the model nests them under `"bbox"`. |
| **BUG-06** | `atlas/act/hotkeys.py:76` | Registers bare `ESC` (`vk=0x1B, modifiers=0`) as a system-wide `RegisterHotKey` pause trigger. | Programmatic `HumanKeyboard.escape()` calls (used to dismiss dropdown popups) can trigger global pause during interactive `SendInput` runs. |
| **BUG-07** | `atlas/act/models.py:24, 31, 111-118` | `ActionType.OPEN_DROPDOWN` and `ActionType.CTRL_A` have no handler branch in `ActionExecutor._dispatch()`; `ActionResult._requires_verification` omits `PASTE` and `UPLOAD_FILE` even though `VERIFYABLE_ACTIONS` includes them. | Unhandled action types fail if emitted; `ActionResult.ok` treats unverified `PASTE`/`UPLOAD_FILE` differently from `VERIFYABLE_ACTIONS`. |

---

## 2. Verified Concurrency, Config, Typing & Tooling Debt

| ID | File & Line | Technical Debt Item | Impact |
| :---: | :--- | :--- | :--- |
| **DEBT-01** | `atlas/config.py:252-253`, `atlas/overlay.py` | `OVERLAY_COMMAND_PORT=19765` and `OVERLAY_ANIMATION_FPS=30` are declared in config and `.env.example`, but `atlas/overlay.py` hardcodes a `200 ms` poll and binds no socket. | Confusing dead config for operators expecting an overlay port. |
| **DEBT-02** | `atlas/act/sandbox.py:118, 504` | `ExecutionSandbox.detach()` sets `self._state = SandboxState.STOPPED` outside `self._lock`; `self._blocked_actions` is never incremented on click/keyboard rejections. | Minor thread-safety race on teardown and under-reported blocked-action telemetry. |
| **DEBT-03** | `atlas/vision/scene.py` (`SceneAnalyzer`) | `__init__` accepts `cache_size=32`, but `_cache` only checks `cache_ttl=2.0` on reads and never evicts old entries. | Slow memory growth during very long vision-based sessions. |
| **DEBT-04** | `atlas/observe/uia.py:2678-2681` | Duplicate consecutive COM reads of `CurrentVerticalViewSize` and `CurrentVerticalScrollPercent` in `scroll_container_pattern()`. | Minor redundant COM overhead. |
| **DEBT-05** | `atlas/web/fields.py:56` | `build_locator(entry: dict[str, Any])` references `Any` without importing `typing.Any` (masked at runtime by `from __future__ import annotations`). | Fails `typing.get_type_hints()` or strict static checks. |
| **DEBT-06** | `atlas/universal/classifier.py:94-98` & `learning.py:105-108` | Dead/redundant conditional branches in `_ELECTRON_CLASSES`; `MethodLearner.record() -> MethodProfile` returns `None` when disabled. | Minor lint/type inconsistency. |
| **DEBT-07** | `requirements.txt` & `main.py:243` | `pywinauto`, `opencv-python`, `psutil`, and `openpyxl` are imported in code without being listed in `requirements.txt`; `cmd_doctor` treats optional module failures as failing overall exit code; `pydantic>=2.0.0` is listed in `requirements.txt` though core models use stdlib `@dataclass`. | Fresh installs from `requirements.txt` alone miss desktop UIA/CV/Excel packages. |
| **DEBT-08** | `scripts/validate_all.ps1:114, 129` | Both Stage 8 (benchmark) and Stage 9 (report generation) are printed with label `"8."`; 2 pre-existing tests in `tests/test_uia_flow.py` remain excluded (`test_field_driven_loop_multi_record_reset_detection`, `test_excel_export_appends_one_row_per_record`). | Minor reporting label duplication; two legacy mocked tests need refactoring. |
| **DEBT-09** | `main.py:58` & `run_mpf_test.py:177` | `--anchor` flag in `main.py` is declared but unused (desktop always calls `run_anchored`); `run_mpf_test.py` starts `Dashboard` without `target_rect_provider`, losing corner-avoidance placement. | Minor CLI / UX inconsistency. |

---

## 3. Related Documents

- [Security Limitations & Hardening](../08-SECURITY-AND-PRIVACY/security-limitations-and-hardening.md)
- [Troubleshooting](./troubleshooting.md)
- [Performance Optimization & Roadmap](./performance-optimization-and-roadmap.md)
