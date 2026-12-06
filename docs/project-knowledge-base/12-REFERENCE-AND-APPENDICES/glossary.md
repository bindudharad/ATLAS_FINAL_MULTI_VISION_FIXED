# Glossary

**Document Purpose:** Defines domain-specific MPF terms, Windows automation concepts, and ATLAS AI internal terminology used throughout the knowledge base.  
**Implementation Status:** `VERIFIED`

---

| Term | Definition in ATLAS AI Context |
| :--- | :--- |
| **ATLAS AI** | *Automated Task Learning & Action System* (`v1.4.0`, `atlas/__init__.py`) — Windows desktop & web data-entry automation agent. |
| **Attach-First** | Universal discovery philosophy (`DISCOVER → CLASSIFY → ATTACH → VERIFY → AUTOMATE`) in `atlas/universal/attach.py` that attaches to existing windows/browser tabs rather than launching duplicate processes (`AUTO_LAUNCH_TARGET=false`). |
| **CDP (Chrome DevTools Protocol)** | Local HTTP/WebSocket debugging interface on Chromium/Edge/Electron ports (`9222`, `9229`, `9230`) queried via `/json/version` and `/json/list` (`atlas/web/cdp.py`, `tabs.py`). |
| **Chrome / Noise Labels** | Non-record UI interface text (`Project Details`, `Shift Details`, countdown timers `01:45:22`, buttons, section banners) filtered by `is_noise_label()` in `atlas/mapping/uia_map.py`. |
| **ComboLBox** | Native Windows dropdown popup listbox window class composited during mixed-DPI `PrintWindow` capture (`atlas/vision/capture.py`) and hit-tested by `PyAutoGuiDriver` (`atlas/act/mouse.py`). |
| **DateGroupTarget** | Logical wrapper in `atlas/workflow/field_engine.py` that collapses 3 adjacent Day/Month/Year comboboxes on one visual row into a single verifiable date unit. |
| **Field-Driven Loop** | Primary desktop workflow (`WORKFLOW_FIELD_DRIVEN=true`) iterating through a pre-built `PendingFieldQueue` from `UiaFieldMap`, scrolling the right panel only for off-viewport controls. |
| **HWND** | Windows OS Handle to a Window (`int`), used as the primary stable identifier for top-level targets and child Win32 controls. |
| **MPF v7.3** | **MRJ Associates — MPF Form Filling Software (7.3)** — the primary split-pane Windows desktop form-filling application targeted by `plugins/mpf/` and `MpfSourceReader` (38 fields across 5 sections). |
| **Mouse+Keyboard-First** | Default desktop input mode (`ATLAS_INPUT_MODE=mouse_keyboard`) where `ControlEngine` disables direct UIA/Win32 mutation callbacks and operates controls via mouse clicks, scrolling, typing, and clipboard paste. |
| **NO SCROLL RULE** | Authoritative invariant in `atlas/workflow/viewport.py` (`ViewportModel`): in viewport-driven mode, never scroll downward while any currently visible field remains unfilled or unverified. |
| **Phase 1 Source Reader** | Standalone read-only left-panel extraction engine (`atlas/understanding/mpf_source_reader.py`, CLI `python main.py mpf-read`) implementing a 4-tier channel hierarchy and 10-point `MpfSourceValidator`. |
| **PrintWindow Fallback** | Win32 `PrintWindow(..., flag=2)` capture fallback in `ScreenGrabber` activated automatically when `mss` returns an all-black frame (e.g., locked desktop), with mixed-DPI scaling and `ComboLBox` compositing. |
| **Section Codes** | The 5 structured 13-character alphanumeric MPF record identifiers: `MBI Code` (Member Basic), `RAI Code` (Religious/Astro), `PHI Code` (Physical/Habits), `FAI Code` (Family), and `ECI Code` (Education/Career). |
| **Sensitive Dropdowns** | 22 domain-critical dropdown tokens (`SENSITIVE_DROPDOWN_TOKENS` in `atlas/act/controls.py`: `cast`, `sub_cast`, `religion`, `education`, `district`, `state`, etc.) where fuzzy/substring guessing is strictly forbidden. |
| **UIA (UI Automation)** | Microsoft Windows COM accessibility tree framework accessed via `pywinauto` and `comtypes` inside `UiaBackend` (`atlas/observe/uia.py`). |
| **UIPI** | Windows *User Interface Privilege Isolation* — OS security boundary preventing lower-privilege processes from sending input messages to elevated applications. |
| **UNKNOWN Verification** | Explicit `VerificationStatus.UNKNOWN` outcome (`atlas/act/verification.py`) indicating read-back failed/returned empty rather than reading a wrong value; triggers read-only recovery instead of destructive write retries. |
| **VLM** | Vision-Language Model (`OpenAIVisionProvider`, `GeminiVisionProvider`) optionally converting screenshots into structured `SceneDescription` JSON (`atlas/vision/providers.py`). |
| **WH_MOUSE_LL** | Windows low-level mouse hook (`14`) run in `atlas/observe/click_hook.py` to capture operator anchor/attach clicks without blocking UIA COM threads. |

---

## Related Documents

- [00-DOCUMENTATION-INDEX.md](../00-DOCUMENTATION-INDEX.md)
- [Configuration Reference](./configuration-reference.md)
