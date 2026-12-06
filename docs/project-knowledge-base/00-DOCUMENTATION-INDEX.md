# ATLAS AI — Complete Project Knowledge Base Index

**Project:** **ATLAS AI** (`Atlas AI Computer Agent`, v`1.4.0`) — Universal Desktop/Web & MPF v7.3 High-Speed Data Entry Agent  
**Knowledge Base Location:** `docs/project-knowledge-base/`  
**Total Substantive Documents:** **67 Markdown files** (`65` technical documents across `12` categories + this index + `DOCUMENTATION-STATUS.md`)  
**Status Legend:** `VERIFIED` (confirmed in source/config) | `PARTIALLY VERIFIED` (partial/simulator-only evidence) | `IN PROGRESS` | `PLANNED` | `UNKNOWN` | `NOT APPLICABLE`

> **Protection Guarantee:** This knowledge base was created strictly read-only inside `docs/project-knowledge-base/`. All existing application code, root `README.md`, existing `docs/*.md`, configs, manifests, simulators, tests, and `memory.db` remain completely untouched.

---

## Role-Based Reading Paths

| Audience / Role | Recommended Reading Sequence |
| :--- | :--- |
| **New Developer Onboarding** | [Project Overview](./01-PROJECT-FOUNDATION/project-overview.md) → [System Architecture](./03-SYSTEM-ARCHITECTURE/system-architecture.md) → [Directory Structure](./03-SYSTEM-ARCHITECTURE/project-directory-structure.md) → [Complete Project Working](./04-WORKING-AND-WORKFLOWS/complete-project-working.md) → [Installation Guide](./10-INSTALLATION-AND-DEPLOYMENT/system-requirements-and-installation.md) → [File Reference](./06-IMPLEMENTATION/file-and-folder-reference.md) |
| **Desktop / Win32 / MPF Engineer** | [Application Initialization](./04-WORKING-AND-WORKFLOWS/application-initialization.md) → [End-to-End Workflow](./04-WORKING-AND-WORKFLOWS/end-to-end-workflow.md) → [Desktop Automation Implementation](./06-IMPLEMENTATION/desktop-automation-implementation.md) → [Workflow, Scrolling & Plugins](./06-IMPLEMENTATION/workflow-scrolling-and-plugin-implementation.md) → [Source Extraction Pipeline](./07-ALGORITHMS-AND-AI/data-processing-and-source-extraction-pipeline.md) → [Known Issues](./11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md) |
| **Web / Playwright / Universal Engineer** | [Web & Universal Implementation](./06-IMPLEMENTATION/web-and-universal-implementation.md) → [API Overview](./05-DATABASE-AND-APIS/api-overview.md) → [Frontend UI, Dashboard & Overlay](./06-IMPLEMENTATION/frontend-ui-dashboard-and-overlay.md) → [End-to-End Test Cases](./09-TESTING-AND-QUALITY/end-to-end-and-simulator-test-cases.md) |
| **Frontend / HUD / Operator UX Engineer** | [Frontend UI, Dashboard & Overlay](./06-IMPLEMENTATION/frontend-ui-dashboard-and-overlay.md) → [Use Cases & User Journeys](./02-REQUIREMENTS-AND-USERS/use-cases-and-user-journeys.md) → [Background Processes & Error Flow](./04-WORKING-AND-WORKFLOWS/background-processes-and-error-flow.md) |
| **Database & API Engineer** | [Database Architecture & Schema](./05-DATABASE-AND-APIS/database-architecture-and-schema.md) → [Data Dictionary & CRUD](./05-DATABASE-AND-APIS/database-data-dictionary-and-crud.md) → [Complete API Reference](./05-DATABASE-AND-APIS/complete-api-reference.md) → [Validation Rules](./05-DATABASE-AND-APIS/validation-rules.md) |
| **AI / Vision / OCR Engineer** | [AI/ML Vision & Reasoning Architecture](./07-ALGORITHMS-AND-AI/ai-ml-vision-and-reasoning-architecture.md) → [OCR Preprocessing & Inference](./07-ALGORITHMS-AND-AI/ocr-preprocessing-and-inference.md) → [Algorithms & Business Logic](./07-ALGORITHMS-AND-AI/algorithms-and-business-logic.md) → [Third-Party Integrations & Limitations](./07-ALGORITHMS-AND-AI/third-party-integrations-and-limitations.md) |
| **Security & Privacy Reviewer** | [Security Architecture & Sandbox](./08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md) → [Secrets & Environment Security](./08-SECURITY-AND-PRIVACY/secrets-and-environment-security.md) → [Privacy & Data Handling](./08-SECURITY-AND-PRIVACY/privacy-and-data-handling.md) → [Security Limitations & Hardening](./08-SECURITY-AND-PRIVACY/security-limitations-and-hardening.md) → [Authentication & Authorization](./05-DATABASE-AND-APIS/authentication-and-authorization.md) |
| **QA / Test Engineer** | [Testing Strategy & Simulators](./09-TESTING-AND-QUALITY/testing-strategy-and-simulators.md) → [Unit & Integration Testing](./09-TESTING-AND-QUALITY/unit-and-integration-testing.md) → [End-to-End Test Cases](./09-TESTING-AND-QUALITY/end-to-end-and-simulator-test-cases.md) → [Test Results & Quality Gates](./09-TESTING-AND-QUALITY/test-results-and-quality-gates.md) → [Performance & Scalability](./09-TESTING-AND-QUALITY/performance-and-scalability.md) |
| **DevOps / Workstation Operator** | [System Requirements & Installation](./10-INSTALLATION-AND-DEPLOYMENT/system-requirements-and-installation.md) → [Environment & DB Config](./10-INSTALLATION-AND-DEPLOYMENT/environment-and-database-configuration.md) → [Running & Packaging Guide](./10-INSTALLATION-AND-DEPLOYMENT/running-and-packaging-guide.md) → [Deployment Status](./10-INSTALLATION-AND-DEPLOYMENT/deployment-and-containerization-status.md) → [Troubleshooting](./11-MAINTENANCE-AND-OPERATIONS/troubleshooting.md) |
| **Project Evaluator / Future AI Agent** | [Project Overview](./01-PROJECT-FOUNDATION/project-overview.md) → [Features Inventory](./01-PROJECT-FOUNDATION/project-features-inventory.md) → [Module Architecture](./03-SYSTEM-ARCHITECTURE/module-architecture.md) → [ADRs](./12-REFERENCE-AND-APPENDICES/architecture-decision-records.md) → [Known Issues](./11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md) → [Open Questions & History](./12-REFERENCE-AND-APPENDICES/open-questions-history-and-doc-maintenance.md) |

---

## Complete Document Directory (67 Files)

### Root Tracking Files (2)
- [`00-DOCUMENTATION-INDEX.md`](./00-DOCUMENTATION-INDEX.md) — Central navigation hub & role-based reading paths
- [`DOCUMENTATION-STATUS.md`](./DOCUMENTATION-STATUS.md) — Phase 0–10 execution tracker & verification log

### 01 — Project Foundation (6)
1. [`01-PROJECT-FOUNDATION/project-overview.md`](./01-PROJECT-FOUNDATION/project-overview.md) — Official identity, business/technical overview, verified metrics
2. [`01-PROJECT-FOUNDATION/project-vision-and-mission.md`](./01-PROJECT-FOUNDATION/project-vision-and-mission.md) — Vision, mission & core engineering principles
3. [`01-PROJECT-FOUNDATION/problem-statement.md`](./01-PROJECT-FOUNDATION/problem-statement.md) — Manual MPF bottlenecks & 7 technical automation obstacles solved
4. [`01-PROJECT-FOUNDATION/project-objectives.md`](./01-PROJECT-FOUNDATION/project-objectives.md) — Primary & specific objectives (`OBJ-01`..`OBJ-11`) with status
5. [`01-PROJECT-FOUNDATION/project-scope-and-boundaries.md`](./01-PROJECT-FOUNDATION/project-scope-and-boundaries.md) — In-scope, out-of-scope & safety boundaries
6. [`01-PROJECT-FOUNDATION/project-features-inventory.md`](./01-PROJECT-FOUNDATION/project-features-inventory.md) — Master catalog of all 24 implemented features (`F-01`..`F-24`)

### 02 — Requirements and Users (6)
7. [`02-REQUIREMENTS-AND-USERS/functional-requirements.md`](./02-REQUIREMENTS-AND-USERS/functional-requirements.md) — Verified functional requirements (`FR-01`..`FR-20`)
8. [`02-REQUIREMENTS-AND-USERS/non-functional-requirements.md`](./02-REQUIREMENTS-AND-USERS/non-functional-requirements.md) — Performance, reliability, safety, privacy & portability NFRs
9. [`02-REQUIREMENTS-AND-USERS/user-roles-and-permissions.md`](./02-REQUIREMENTS-AND-USERS/user-roles-and-permissions.md) — Operational roles, permissions matrix & local access model
10. [`02-REQUIREMENTS-AND-USERS/user-personas.md`](./02-REQUIREMENTS-AND-USERS/user-personas.md) — Anonymized operator, QA, developer & controller personas
11. [`02-REQUIREMENTS-AND-USERS/user-data-and-profiles.md`](./02-REQUIREMENTS-AND-USERS/user-data-and-profiles.md) — 38-field MPF subject data categories (fictional examples) & storage map
12. [`02-REQUIREMENTS-AND-USERS/use-cases-and-user-journeys.md`](./02-REQUIREMENTS-AND-USERS/use-cases-and-user-journeys.md) — Use-case diagram (`UC-01`..`UC-07`), journeys & interaction sequence

### 03 — System Architecture (6)
13. [`03-SYSTEM-ARCHITECTURE/system-context.md`](./03-SYSTEM-ARCHITECTURE/system-context.md) — System context diagram & external OS/browser/API/storage interfaces
14. [`03-SYSTEM-ARCHITECTURE/system-architecture.md`](./03-SYSTEM-ARCHITECTURE/system-architecture.md) — 6-layer architecture diagram & core invariants
15. [`03-SYSTEM-ARCHITECTURE/module-architecture.md`](./03-SYSTEM-ARCHITECTURE/module-architecture.md) — Package-by-package breakdown across 13 `atlas/` subpackages + plugins/tools
16. [`03-SYSTEM-ARCHITECTURE/project-directory-structure.md`](./03-SYSTEM-ARCHITECTURE/project-directory-structure.md) — Annotated repository tree & gitignored runtime folders
17. [`03-SYSTEM-ARCHITECTURE/technology-stack.md`](./03-SYSTEM-ARCHITECTURE/technology-stack.md) — Verified languages, core/optional/unlisted libraries & tooling
18. [`03-SYSTEM-ARCHITECTURE/component-relationships-and-design-decisions.md`](./03-SYSTEM-ARCHITECTURE/component-relationships-and-design-decisions.md) — 8 abstract interfaces, wiring map & verified design decisions

### 04 — Working and Workflows (7)
19. [`04-WORKING-AND-WORKFLOWS/complete-project-working.md`](./04-WORKING-AND-WORKFLOWS/complete-project-working.md) — End-to-end internal working across all operating modes
20. [`04-WORKING-AND-WORKFLOWS/application-initialization.md`](./04-WORKING-AND-WORKFLOWS/application-initialization.md) — Exact startup & teardown sequences for all 5 entry points
21. [`04-WORKING-AND-WORKFLOWS/end-to-end-workflow.md`](./04-WORKING-AND-WORKFLOWS/end-to-end-workflow.md) — Field-driven, viewport-driven, Phase 1 read-only & Web DOM workflows
22. [`04-WORKING-AND-WORKFLOWS/data-flow.md`](./04-WORKING-AND-WORKFLOWS/data-flow.md) — Complete data transformation pipeline, dual-value provenance & retention
23. [`04-WORKING-AND-WORKFLOWS/module-wise-working.md`](./04-WORKING-AND-WORKFLOWS/module-wise-working.md) — Concise internal mechanics of every `atlas/` package
24. [`04-WORKING-AND-WORKFLOWS/feature-wise-working.md`](./04-WORKING-AND-WORKFLOWS/feature-wise-working.md) — Deep trace of left-panel reading, attach-first, dropdowns, dates, scroll, verification & submit
25. [`04-WORKING-AND-WORKFLOWS/background-processes-and-error-flow.md`](./04-WORKING-AND-WORKFLOWS/background-processes-and-error-flow.md) — All 8 concurrent workers/watchdogs, 39-state FSM & error recovery ladder

### 05 — Database and APIs (6)
26. [`05-DATABASE-AND-APIS/database-architecture-and-schema.md`](./05-DATABASE-AND-APIS/database-architecture-and-schema.md) — SQLite `memory.db` ER diagram, DDL & non-SQLite caches
27. [`05-DATABASE-AND-APIS/database-data-dictionary-and-crud.md`](./05-DATABASE-AND-APIS/database-data-dictionary-and-crud.md) — Column dictionary & exact parameterized SQL CRUD operations
28. [`05-DATABASE-AND-APIS/api-overview.md`](./05-DATABASE-AND-APIS/api-overview.md) — Inbound `CommandServer`, CDP, outbound VLM/LLM APIs & unused port `19765`
29. [`05-DATABASE-AND-APIS/complete-api-reference.md`](./05-DATABASE-AND-APIS/complete-api-reference.md) — Full schemas for all 11 HTTP commands, CDP, OpenAI/Gemini & CLI subcommands
30. [`05-DATABASE-AND-APIS/authentication-and-authorization.md`](./05-DATABASE-AND-APIS/authentication-and-authorization.md) — Auth boundary matrix, outbound headers & Windows UIPI
31. [`05-DATABASE-AND-APIS/validation-rules.md`](./05-DATABASE-AND-APIS/validation-rules.md) — Config, `value_shape`, mapper gates, 10-point `MpfSourceValidator` & submit gates

### 06 — Implementation (6)
32. [`06-IMPLEMENTATION/frontend-ui-dashboard-and-overlay.md`](./06-IMPLEMENTATION/frontend-ui-dashboard-and-overlay.md) — Tkinter `Dashboard`, `Overlay`, `hud_placement.py` & bundled web test apps
33. [`06-IMPLEMENTATION/desktop-automation-implementation.md`](./06-IMPLEMENTATION/desktop-automation-implementation.md) — `atlas/act/` & `atlas/observe/` (`PyAutoGuiDriver`, `ControlEngine`, `UiaBackend`, `ExecutionSandbox`)
34. [`06-IMPLEMENTATION/web-and-universal-implementation.md`](./06-IMPLEMENTATION/web-and-universal-implementation.md) — `atlas/web/`, `atlas/target/web.py` & `atlas/universal/` (Cases A–H, `WebFormEngine`, `MethodLearner`)
35. [`06-IMPLEMENTATION/workflow-scrolling-and-plugin-implementation.md`](./06-IMPLEMENTATION/workflow-scrolling-and-plugin-implementation.md) — `atlas/workflow/` (`AgentLoop`, `PendingFieldQueue`, `PanelScroller`) & `plugins/mpf/`
36. [`06-IMPLEMENTATION/core-infrastructure-implementation.md`](./06-IMPLEMENTATION/core-infrastructure-implementation.md) — `atlas/core/`, `config.py`, `diagnostics.py` & `assistant/`
37. [`06-IMPLEMENTATION/file-and-folder-reference.md`](./06-IMPLEMENTATION/file-and-folder-reference.md) — Complete source-file symbol & caller lookup table

### 07 — Algorithms and AI/ML (5)
38. [`07-ALGORITHMS-AND-AI/algorithms-and-business-logic.md`](./07-ALGORITHMS-AND-AI/algorithms-and-business-logic.md) — Semantic/hybrid mapping math, target scoring, date triplets, leap-day entry & HUD geometry
39. [`07-ALGORITHMS-AND-AI/data-processing-and-source-extraction-pipeline.md`](./07-ALGORITHMS-AND-AI/data-processing-and-source-extraction-pipeline.md) — Phase 1 4-tier `MpfSourceReader`, OCR line reconstruction & value normalization
40. [`07-ALGORITHMS-AND-AI/ai-ml-vision-and-reasoning-architecture.md`](./07-ALGORITHMS-AND-AI/ai-ml-vision-and-reasoning-architecture.md) — VLM providers, OpenCV `RuleVisionProvider`, `LLMAdvisor` & training/dataset status
41. [`07-ALGORITHMS-AND-AI/ocr-preprocessing-and-inference.md`](./07-ALGORITHMS-AND-AI/ocr-preprocessing-and-inference.md) — PaddleOCR/Tesseract wrappers, OpenCV preprocessing & visual OCR dropdowns
42. [`07-ALGORITHMS-AND-AI/third-party-integrations-and-limitations.md`](./07-ALGORITHMS-AND-AI/third-party-integrations-and-limitations.md) — External SDK/API catalog & honest simulator vs. production evaluation limits

### 08 — Security and Privacy (4)
43. [`08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md`](./08-SECURITY-AND-PRIVACY/security-architecture-and-execution-sandbox.md) — 6 defense-in-depth layers, `ExecutionSandbox` & hotkeys
44. [`08-SECURITY-AND-PRIVACY/secrets-and-environment-security.md`](./08-SECURITY-AND-PRIVACY/secrets-and-environment-security.md) — `.env` handling, `sanitize_secrets()` regex redaction & `.gitignore`
45. [`08-SECURITY-AND-PRIVACY/privacy-and-data-handling.md`](./08-SECURITY-AND-PRIVACY/privacy-and-data-handling.md) — Sensitive MPF data flow, offline vs. cloud matrix & local artifact cleanup
46. [`08-SECURITY-AND-PRIVACY/security-limitations-and-hardening.md`](./08-SECURITY-AND-PRIVACY/security-limitations-and-hardening.md) — Verified findings (`SEC-01`..`SEC-08`) & hardening recommendations

### 09 — Testing and Quality (5)
47. [`09-TESTING-AND-QUALITY/testing-strategy-and-simulators.md`](./09-TESTING-AND-QUALITY/testing-strategy-and-simulators.md) — 3-tier pyramid, full & Phase 1 WinForms simulators & bundled web apps
48. [`09-TESTING-AND-QUALITY/unit-and-integration-testing.md`](./09-TESTING-AND-QUALITY/unit-and-integration-testing.md) — Complete 66-file / 633-test catalog across 8 categories
49. [`09-TESTING-AND-QUALITY/end-to-end-and-simulator-test-cases.md`](./09-TESTING-AND-QUALITY/end-to-end-and-simulator-test-cases.md) — Live desktop E2E, fault injection, Mouse+Keyboard, Phase 1 & web E2E cases
50. [`09-TESTING-AND-QUALITY/test-results-and-quality-gates.md`](./09-TESTING-AND-QUALITY/test-results-and-quality-gates.md) — Exact verified test executions, exclusions & `ruff`/`mypy` gates
51. [`09-TESTING-AND-QUALITY/performance-and-scalability.md`](./09-TESTING-AND-QUALITY/performance-and-scalability.md) — Measured benchmarks (`159.94×` UIA, `8.02×` workflow, `~40–55 ms` web) & scaling limits

### 10 — Installation and Deployment (5)
52. [`10-INSTALLATION-AND-DEPLOYMENT/system-requirements-and-installation.md`](./10-INSTALLATION-AND-DEPLOYMENT/system-requirements-and-installation.md) — OS/Python prerequisites, full `pip` + Playwright install & `doctor`
53. [`10-INSTALLATION-AND-DEPLOYMENT/environment-and-database-configuration.md`](./10-INSTALLATION-AND-DEPLOYMENT/environment-and-database-configuration.md) — Offline & cloud `.env` templates, `memory.db` & `field_mapping.json`
54. [`10-INSTALLATION-AND-DEPLOYMENT/running-and-packaging-guide.md`](./10-INSTALLATION-AND-DEPLOYMENT/running-and-packaging-guide.md) — Exact commands for every CLI workflow, HTTP server, benchmark & ZIP packager
55. [`10-INSTALLATION-AND-DEPLOYMENT/deployment-and-containerization-status.md`](./10-INSTALLATION-AND-DEPLOYMENT/deployment-and-containerization-status.md) — Workstation rollout checklist & Docker/build status (`NOT APPLICABLE`)
56. [`10-INSTALLATION-AND-DEPLOYMENT/github-and-ci-cd-workflow.md`](./10-INSTALLATION-AND-DEPLOYMENT/github-and-ci-cd-workflow.md) — Git remotes, 9-stage local `validate_all.ps1` gate & CI status

### 11 — Maintenance and Operations (4)
57. [`11-MAINTENANCE-AND-OPERATIONS/troubleshooting.md`](./11-MAINTENANCE-AND-OPERATIONS/troubleshooting.md) — Symptom → Root Cause → Resolution runbook
58. [`11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md`](./11-MAINTENANCE-AND-OPERATIONS/known-issues-and-technical-debt.md) — Verified bugs (`BUG-01`..`BUG-07`) & technical debt (`DEBT-01`..`DEBT-09`)
59. [`11-MAINTENANCE-AND-OPERATIONS/maintenance-logging-and-monitoring.md`](./11-MAINTENANCE-AND-OPERATIONS/maintenance-logging-and-monitoring.md) — 9 rotating logs, live telemetry, routine cleanup & backup/recovery
60. [`11-MAINTENANCE-AND-OPERATIONS/performance-optimization-and-roadmap.md`](./11-MAINTENANCE-AND-OPERATIONS/performance-optimization-and-roadmap.md) — Optimization opportunities, Milestones A–D roadmap & contribution guide

### 12 — Reference and Appendices (5)
61. [`12-REFERENCE-AND-APPENDICES/glossary.md`](./12-REFERENCE-AND-APPENDICES/glossary.md) — Domain, Windows automation & ATLAS terminology
62. [`12-REFERENCE-AND-APPENDICES/configuration-reference.md`](./12-REFERENCE-AND-APPENDICES/configuration-reference.md) — Complete 78-variable environment configuration table
63. [`12-REFERENCE-AND-APPENDICES/dependency-and-manifest-reference.md`](./12-REFERENCE-AND-APPENDICES/dependency-and-manifest-reference.md) — `requirements.txt`, optional/unlisted imports & `pyproject.toml`
64. [`12-REFERENCE-AND-APPENDICES/architecture-decision-records.md`](./12-REFERENCE-AND-APPENDICES/architecture-decision-records.md) — `ADR-001` through `ADR-007`
65. [`12-REFERENCE-AND-APPENDICES/open-questions-history-and-doc-maintenance.md`](./12-REFERENCE-AND-APPENDICES/open-questions-history-and-doc-maintenance.md) — Git history, open questions (`OQ-01`..`OQ-05`), root README suggestions & maintenance guide
