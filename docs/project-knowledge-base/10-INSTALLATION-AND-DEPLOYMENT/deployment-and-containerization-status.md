# Deployment Architecture and Containerization Status

**Document Purpose:** Explains how ATLAS AI is actually deployed onto Windows operator workstations, documents its ZIP packaging process, and clarifies why Docker/cloud containerization is not applicable for desktop GUI automation.  
**Implementation Status:** `VERIFIED`

---

## 1. Workstation Deployment Architecture

ATLAS AI runs **locally on the same Windows 10/11 desktop workstation** (or Windows VM with an active interactive GUI session) where **MRJ Associates — MPF Form Filling Software (7.3)** or the target web browser runs:

```mermaid
flowchart TB
    subgraph WS["Windows 10/11 Operator Workstation"]
        VENV["Python 3.10+ Virtualenv (.venv)<br/>ATLAS AI v1.4.0"]
        MPF["MPF Form Filling Software (7.3)<br/>(Local Win32 / .NET Desktop App)"]
        BR["Local Browser (Chrome / Edge)<br/>Optional --remote-debugging-port=9222"]
        DISK["Local Disk<br/>.env, memory.db, plugins/mpf/field_mapping.json,<br/>logs/, debug/, reports/, optional .xlsx"]

        VENV <-->|Win32 / COM UIA / Mouse+Keyboard| MPF
        VENV <-->|CDP 127.0.0.1:9222 / Playwright| BR
        VENV <--> DISK
    end
```

---

## 2. Production Rollout Checklist (Workstation)

1. Extract release archive (`ATLAS-AI-MPF-v1.4.0.zip` built via `python package_zip.py`) or clone the repository onto the target Windows machine.
2. Create `.venv`, install `requirements.txt`, `requirements-optional.txt`, plus `pywinauto opencv-python psutil` (and `openpyxl` if using Excel export).
3. Configure `.env` with `VISION_API_KEY=` and `REASONING_API_KEY=` empty for 100% offline privacy, `LOG_LEVEL=INFO`, `WORKFLOW_REQUIRE_UPLOAD_APPROVAL=true`, and `ATLAS_INPUT_MODE=mouse_keyboard`.
4. Run `python main.py doctor` to confirm all dependencies.
5. Open MPF v7.3 and run the read-only verification command:
   ```powershell
   python main.py mpf-read --title "MPF" --records 1 --out debug/mpf_live_check
   ```
6. Inspect `debug/mpf_live_check/record_1.json` and `validation_1.json` (`valid: true`, `completeness_pct: 100.0`).
7. Run a supervised 1-record form test with `--approve-upload`:
   ```powershell
   python run_mpf_test.py --records 1 --approve-upload
   ```

---

## 3. Build Process & Containerization Status

| Aspect | Status | Explanation / Evidence |
| :--- | :---: | :--- |
| **Build / Compilation Step** | `NOT APPLICABLE` | Pure Python runtime; no C/C++ extension compilation, Webpack/Vite build, or PyInstaller `.exe` spec exists in the repository. `package_zip.py` creates a clean source ZIP (`ATLAS-AI-MPF-v1.4.0.zip`). |
| **Docker / Containerization** | `NOT APPLICABLE` | No `Dockerfile`, `docker-compose.yml`, or Kubernetes manifests exist. Windows desktop UI automation (`Win32`, `COM UIA`, `WH_MOUSE_LL`, `PrintWindow`, `SendInput`) requires a native Windows desktop session and cannot run inside standard Linux containers. |
| **Headless Web Deployment (`WebFormEngine`)** | `PARTIALLY VERIFIED` | `run_universal_web.py` and `main.py run --web --headless` can run headless Chromium on Linux/Windows without Win32 desktop dependencies, though no container image is packaged. |

---

## 4. Related Documents

- [System Requirements & Installation](./system-requirements-and-installation.md)
- [GitHub & CI/CD Workflow](./github-and-ci-cd-workflow.md)
- [Maintenance, Logging & Monitoring](../11-MAINTENANCE-AND-OPERATIONS/maintenance-logging-and-monitoring.md)
