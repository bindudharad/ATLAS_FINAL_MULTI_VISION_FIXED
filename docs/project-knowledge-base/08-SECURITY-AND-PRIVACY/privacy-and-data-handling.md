# Privacy and Data Handling

**Document Purpose:** Explains how personal and sensitive subject data (MPF member profiles) flows through memory, disk artifacts, logs, clipboard, and optional external APIs, and how operators can run ATLAS AI strictly offline.  
**Implementation Status:** `VERIFIED`

---

## 1. Sensitive Data Processed at Runtime

During MPF v7.3 execution, ATLAS processes highly sensitive personal fields across 5 sections (`atlas/understanding/source.py`, `mpf_source_reader.py`):
- **Identity & Demographics:** `Full Name`, `Gender`, `Date Of Birth`, `Marital Status`, `State`, `District`, `Taluk`, `Pincode`, `House Type`.
- **Cultural / Religious:** `Mother Tongue`, `Religion`, `Cast`, `Sub Cast`, `Nakshatra`, `Rashi`, `Pada`.
- **Health & Physical:** `Health Info`, `Any Disability`, `Diet`, `Height`, `Weight`.
- **Family & Financial:** `Father Name`, `Mother Name`, `Father/Mother Status`, siblings/children counts, `Education`, `Emp Status`, `Annual Income`.

---

## 2. Offline vs. Cloud Transmission Matrix

| Configuration | External Network Transmission? | Where Data Resides |
| :--- | :---: | :--- |
| **Default Offline Mode (`VISION_PROVIDER=auto`, `REASONING_PROVIDER=auto`, API keys empty)** | **ZERO** external transmission | Strictly local workstation memory, logs, and optional debug/export folders |
| **Phase 1 Read-Only Mode (`python main.py mpf-read`)** | **ZERO** external transmission | Local Win32/PaddleOCR + `--out` JSON files (`record_N.json`, `validation_N.json`) |
| **Cloud VLM Enabled (`VISION_API_KEY` set)** | **YES** — Full window/page PNG screenshots (`base64`) sent to `VISION_API_BASE` or Gemini | Remote API provider + local workstation |
| **Cloud LLM Advisor Enabled (`REASONING_API_KEY` set)** | **YES** — Failure context JSON (field IDs, values, scene metadata) sent to `REASONING_API_BASE` or Gemini | Remote API provider + local workstation |

> **Privacy Recommendation:** For regulated or confidential MPF production data, leave `VISION_API_KEY` and `REASONING_API_KEY` **empty** so ATLAS runs 100% locally via Win32, UIA, Mouse+Keyboard, and local PaddleOCR.

---

## 3. Local Artifact & Clipboard Privacy Considerations

1. **Debug Screenshots & JSON Dumps (`WORKFLOW_LOG_SCREENSHOTS=true`):** By default, desktop runs save screenshots (`screenshots/`, `debug/mpf/left_panel.png`, `right_panel.png`, `diag-*/`) and JSON artifacts (`session/record.json`, `validation_report_N.json`, `debug/mpf_read/record_N.json`) containing plaintext subject values. Set `WORKFLOW_LOG_SCREENSHOTS=false` and purge `debug/` + `screenshots/` after troubleshooting on production machines.
2. **Clipboard Usage (`TYPING_USE_CLIPBOARD_FOR_LONG=true`):** `ClipboardEngine` (`atlas/act/clipboard.py`) uses the Windows system clipboard for strings `>= 25` characters and for `ClipboardVerifier.read_focused()` (leaving either the last pasted value or `_SENTINEL` on the clipboard).
3. **SQLite `memory.db`:** Stores **only** field label aliases (`variant → canonical`) and metadata — **never** member names, DOBs, health values, or section codes.
4. **Logs (`logs/`):** Automatically rotated (`10 MB`, `30 days`). Callers passing text through `sanitize_secrets()` redact emails, PAN, Aadhaar, and API tokens; raw `DEBUG` action logs may still log field values unless `LOG_LEVEL=INFO` or `WARNING` is configured.

---

## 4. Related Documents

- [User Data & Profiles](../02-REQUIREMENTS-AND-USERS/user-data-and-profiles.md)
- [Secrets & Environment Security](./secrets-and-environment-security.md)
- [Security Limitations & Hardening](./security-limitations-and-hardening.md)
