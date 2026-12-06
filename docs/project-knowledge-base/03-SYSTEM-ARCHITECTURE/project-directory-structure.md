# Project Directory Structure

**Document Purpose:** Provides an accurate, annotated map of the repository directory layout, separating tracked source modules, plugins, simulators, scripts, tests, documentation, and gitignored runtime directories.  
**Implementation Status:** `VERIFIED` (verified against workspace listing on branch `main`, commit `4765f45`)

---

## 1. Repository Tree

```text
Data-Entry-working-Agent/
├── main.py                              # Primary CLI (run, serve, doctor, version, diagnose, mpf-read)
├── run_mpf_test.py                      # Dedicated MPF test runner (dashboard on by default, --approve-upload, --excel)
├── run_universal_web.py                 # Standalone CDP attach-existing WebFormEngine benchmark
├── diagnose_mpf_attach.py               # Standalone attach-chain & PID=0 recovery diagnostic CLI
├── package_zip.py                       # Release ZIP packager -> ATLAS-AI-MPF-v1.4.0.zip
├── conftest.py                          # Pytest sys.path bootstrap
├── pyproject.toml                       # ruff (line-length 110, py310) & mypy configuration
├── requirements.txt                     # Core runtime Python dependencies (13 packages)
├── requirements-optional.txt            # Optional OCR dependencies (paddleocr, onnxruntime, pytesseract)
├── .env.example                         # Documented environment variable template (100 lines)
├── .gitignore                           # Excludes .env, logs/, screenshots/, reports/, debug/, *.db, caches
├── README.md                            # Existing root README (preserved untouched)
├── memory.db                            # Local SQLite database (gitignored; tables: aliases, meta)
├── probe_scroll.py / probe_scroll2.py   # Live MPF UIA scroll probe utility scripts
├── run_test_with_click.py               # Subprocess helper that sends a timed anchor click
├── scratch_walk.py                      # Offline UIA tree.json ancestor inspector
├── _analyze_video.py / _analyze_video2.py # OpenCV + OCR screen-recording analyzers
│
├── atlas/                               # Core Python package (version 1.4.0)
│   ├── __init__.py                      # Package metadata (__version__="1.4.0", APP_NAME, APP_TITLE)
│   ├── config.py                        # 14 typed config dataclasses / 78 env vars
│   ├── dashboard.py                     # Full Tkinter telemetry dashboard + control buttons
│   ├── overlay.py                       # Minimal borderless always-on-top status overlay
│   ├── hud_placement.py                 # Non-overlapping display corner calculator
│   ├── diagnostics.py                   # Read-only window/UIA/scene/mapping snapshotter
│   ├── act/                             # Mouse, keyboard, clipboard, controls, executor, sandbox, hotkeys, verify
│   ├── assistant/                       # Assistant facade & localhost HTTP CommandServer (127.0.0.1:19768)
│   ├── core/                            # StateMachine (39), EventBus (31), logging, metrics, RecordBuilder
│   ├── mapping/                         # SemanticMapper (rapidfuzz) & UiaFieldMapBuilder + noise filter
│   ├── memory/                          # SQLite MemoryStore (aliases, meta)
│   ├── observe/                         # UiaBackend (3,206 lines), WindowAttacher, click_hook, watcher, screen_state
│   ├── plugins/                         # Dynamic PluginManager & Plugin ABC
│   ├── reason/                          # ActionPlanner, LLMAdvisor, RecoveryPlanner, upload section detector
│   ├── target/                          # TargetAdapter ABC, DesktopTarget, WebTarget + DomControlEngine
│   ├── understanding/                   # EditableField, value_shape, SourceReader, MpfSourceReader (Phase 1)
│   ├── universal/                       # Detector, Classifier, AttachFirstManager, RestartPolicy, MethodLearner, SmartWait
│   ├── vision/                          # ScreenGrabber, VLM providers, OCR, OpenCV preprocess, SceneAnalyzer, debug
│   ├── web/                             # BrowserDiscovery, CDP client, tab discovery, DOM locators, WebFormEngine
│   └── workflow/                        # AgentLoop (3,654 lines), field_engine, scroller, scroll, viewport
│
├── plugins/
│   └── mpf/                             # Domain plugin for MRJ Associates MPF v7.3
│       ├── plugin.py                    # MpfPlugin entry point & register_plugin()
│       ├── field_mapping.json           # 6 window keywords, 56 fields, 125 aliases, 44 AutomationIds
│       ├── mpf_detector.py              # Left/right/actions tagging & widget type upgrade
│       └── mpf_workflow.py              # Upload/failure record tracker
│
├── tools/
│   └── mpf_simulator/                   # Native .NET System.Windows.Forms MPF v7.3 simulators
│       ├── mpf_sim_app.ps1              # Full 38-field interactive WinForms app with fault injection & telemetry
│       ├── synthetic_records.py         # 38-field specs, 27 realistic catalogs, batch & difficult record generators
│       ├── launcher.py                  # MpfSimulator IPC context manager
│       ├── runner.py                    # End-to-end Atlas-on-simulator runner & accuracy comparator
│       ├── benchmark.py                 # Profiled legacy vs. fast Mouse+Keyboard benchmark
│       └── source_panel/                # Phase 1 dedicated left-panel simulator (3 render modes)
│           ├── source_sim_app.ps1       # uia_richtext | visual_ocr_only | uia_labels + decoy right form
│           ├── dataset.py               # 100+ synthetic record generator & 5 special negative cases
│           ├── launcher.py              # SourcePanelSimulator context manager
│           └── benchmark_phase1.py      # Phase 1 UIA & Visual-OCR benchmark script
│
├── scripts/
│   ├── validate_all.ps1                 # 9-stage autonomous validation & benchmark runner
│   └── generate_validation_reports.py   # JUnit XML & benchmark consolidator -> reports/final_validation/
│
├── tests/                               # 66 test modules (633 tests) + bundled web test apps
│   ├── test_*.py                        # Unit, mocked UIA, web/CDP, live WinForms, stress, Phase 1 tests
│   └── web_apps/universal_form/         # Local HTTP server + Generic HTML & React-style test forms
│
├── docs/                                # Documentation
│   ├── *.md                             # Existing architecture, video analysis, audit & Phase 1 reports (preserved)
│   └── project-knowledge-base/          # THIS comprehensive knowledge base (isolated directory)
│
└── [Gitignored Runtime Folders]         # Created at runtime; excluded from Git commits
    ├── logs/                            # Rotating main, errors, and 7 category logs
    ├── screenshots/                     # Captured & annotated debug PNGs
    ├── debug/                           # Diagnostics, field maps, mpf-read JSONs, session timelines
    └── reports/                         # JUnit XML & final_validation/ JSON/MD outputs
```

---

## 2. Existing Root-Level Audit & Report Documents (Preserved Untouched)

The repository root also holds historical audit reports (`BEST_PLUS_ARCHITECTURE_AUDIT.md`, `CHANGELOG_RELIABILITY_FIX.md`, `CURRENT_BOTTLENECK_MAP.md`, `PERFORMANCE_AUDIT.md`, `PERFORMANCE_BEFORE_AFTER.md`, `UNIVERSAL_AGENT_ARCHITECTURE_AUDIT.md`, `UNIVERSAL_AUTOMATION_REPORT.md`, `UNIVERSAL_TEST_REPORT.md`) and runtime `.log` snapshots. These remain untouched per project protection rules.

---

## 3. Related Documents

- [Module Architecture](./module-architecture.md)
- [File & Folder Reference](../06-IMPLEMENTATION/file-and-folder-reference.md)
- [Dependency & Manifest Reference](../12-REFERENCE-AND-APPENDICES/dependency-and-manifest-reference.md)
