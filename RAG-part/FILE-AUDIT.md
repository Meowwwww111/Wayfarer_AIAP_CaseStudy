# Repository file audit — 19 November 2026

The current connected demo is `poc/wayfarer_poc` plus `poc/wayfarer_ui/poc`. Older code is not automatically unused: the current app reuses the Finance harness, workflow calculations, AI provider, old frontend types and prototype CSS.

Scope: static inventory of the working tree, Python module structure, frontend imports, entry points, build scripts, documentation and references. Third-party installations, binary content, secrets and generated runtime files are classified by directory rather than reviewed line by line. ZIP member lists were inspected; nested archives were not exhaustively audited. No runtime tests, provider calls, deletions or moves were performed. Status reflects relevance to the current documented connected demo, not a proof that every function is exercised.

## What to keep and why

| Path | Purpose and recommendation |
|---|---|
| `poc/wayfarer_poc/` | Current backend: accounts, HTTP API, Finance review, original PDFs, feedback, engineering tools and benchmark ingestion. Keep. |
| `poc/wayfarer_ui/poc/` | Current React app. `poc:build` creates `poc/output/poc-web/`. Keep. |
| `poc/wayfarer_intake/` | Google Drive/Gmail reading, incoming document normalization and persistent intake worker. Keep for live intake. |
| `poc/wayfarer_workflow/` | Shared monetary rules, admission authority, persistent Finance harness, exports, pack reader and Azure extraction. Keep core modules. Older HTTP dashboards are optional supported entry points. |
| `poc/wayfarer_ai/` and `poc/prompts/` | AI contracts, providers, evidence/citation validation and synthetic/permitted processing interfaces. The current workflow imports this package; retain. |
| `poc/gmail_authorize.py`, `poc/drive_authorize.py` | Local OAuth setup utilities used to configure Google access. Keep for setup. |
| `eval/` excluding `results/` | Regression tests, synthetic fixtures, independent scoring, dataset custody and fixed claim partitions. Keep; not browser runtime code. |
| `design/contracts/` | Versioned machine-readable interfaces. Python contracts still support several versions, and Azure contract tests compare saved schemas. Old version numbers do not mean obsolete. |
| Both `*-part/*.zip` bundles | Person 1 pack supplies default data/references/original PDFs; Person 2 pack is the default for `harness-init`. Keep while those workflows are supported. |
| `README.md`, `CONTEXT.md`, `design/`, current research | Setup, domain vocabulary and implementation/evaluation references. Keep; clarify historical sections. |
| `.scratch/ai-maintenance-demo/` | Open maintenance-demo decisions, including issues 04–06. This is unfinished planning, not disposable cache. Keep. Its glossary link resolves to the repository `CONTEXT.md`. |
| `.env.example`, `.gitignore`, lockfiles, build configs | Configuration and reproducible installation/build support. Keep. |

## Older or optional files

| Candidate | Actual use | Cleanup condition |
|---|---|---|
| `poc/wayfarer_ui/prototypes/dossier/` | Standalone in-memory design demo | Most TSX/TS/data/config files are archive candidates if the prototype is retired. **Keep `styles.css` and `engineering.css`: current `poc/main.tsx` imports both.** Extract shared styling and update imports before moving the entire folder; remove/update the prototype build script too. |
| `poc/wayfarer_ui/src/` | Earlier real harness UI, built by `npm run build` | Still supported. **`src/types.ts` is imported by current `poc/contracts.ts`.** Move shared types first if retiring this UI; update its entry/config/tests with the feature retirement. |
| `wayfarer_workflow/dashboard.py` + `dashboard.html` | Earlier `wayfarer_workflow serve` dashboard | Retire together with that CLI command and corresponding tests/docs. Not dead while the command is supported. |
| `wayfarer_workflow/harness_dashboard.py` + `harness.html` | `harness-serve` HTTP adapter and fallback HTML when React build is absent | Optional for the new connected app, still used by the older harness and tests. Keep until deliberately retired. |
| `docs/superpowers/plans/`, `specs/`, `checkpoints/`; `poc/person-1-checkpoint.md`; early `scope/` notes | Design decisions, implementation history and earlier paused state | Archive completed/superseded records. They are not current execution instructions; preserve links and relevant decisions. |
| `eval/results/` | Saved evaluation and verification evidence | Retain or archive with provenance. v1/v2 failures remain relevant to the maintenance-demo story; do not overwrite them with new measurements. |
| `study-guide/` | Independent AI project-scoping educational website | Unrelated to claim-processing runtime, but a separate deliverable. Move/archive the whole deliverable if no longer wanted. `index.html` is generated from `build.py` and `content/`; assets support offline viewing. |
| `skill/llm-project-scoping/` | Reusable agent skill, templates and question/reference material | Separate tooling deliverable. Optional for running the claims app; retain if project-scoping work continues. |

## Local generated files and state

Approximate directory sizes at inspection: frontend `node_modules/` 233 MB; `.venv-gmail/` 43 MB; `poc/output/` 63 MB. Sizes alone do not indicate irrelevance.

| Path | Treatment |
|---|---|
| `**/__pycache__/`, test reports/screenshots and disposable logs | Regenerable cleanup candidates. Preserve any evidence you still need. |
| `poc/wayfarer_ui/node_modules/` | Installed frontend dependencies; recreate with `npm ci`. Removing them requires reinstalling before builds/tests. |
| `.venv-gmail/` | Dedicated OAuth setup environment; reinstall before rerunning that setup tool. |
| `poc/wayfarer_ui/dist/` | Generated older harness UI. Rebuild with `npm run build`; deleting changes harness UI availability/fallback. |
| `poc/output/poc-web/` | Generated **current** frontend. Current server checks for its `index.html` and refuses startup if absent. Rebuild with `poc:build` before serving. |
| `poc/output/application/`, `live-demo/`, `harness/` | Persistent financial/account/demo state. **Do not treat as cache.** Live intake defaults to reusing accounts from `application/poc.sqlite`. |
| `poc/output/setup/`, private `.env` | Local setup/credential configuration. Preserve privately; not reviewed for secret contents. |
| `poc/output/training/`, `wayfarer-azure-v*/`, `wayfarer-baseline-v*/`, qualification/targeted run outputs | Predictions and experiment provenance. Archive after checking replay/evaluation dependencies; old does not mean disposable. |
| `poc/output/fo-designs*`, `fo-review*`, `fo-immersive-prototypes.html`, `ui-preview/` | Earlier design explorations and preview builds; strongest optional cleanup/archive candidates. |
| `poc/output/poc-checks/`, `dossier-react-checks/`, `ui-checks/`, verification and relocation evidence | Browser/test evidence and snapshots; keep desired records, otherwise regenerate checks. |
| `poc/output/demo-upload/`, `wayfarer-demo-upload-kit.zip` | Generated demo submission kit. Optional after use; needed to repeat the intake demo unless regenerated. |
| `poc/output/preload-archive/`, checkpoint JSON and intake logs | Retained state/history; inspect ownership before deletion, especially databases/backups. |
| `.superpowers/` | Local tool working directory; no regular files found during this inventory. |

## Repository housekeeping findings

1. Git metadata remains at the parent directory. The current working tree reports the old root files as deleted and `RAG-part/` as untracked. This pre-existing relocation has not been staged, committed or changed by this audit.
2. Three UI generations coexist: current connected app, earlier harness UI and Dossier design prototype. Shared dependencies must be extracted before retiring a generation.
3. README mixes current setup with historical test totals and old milestones. Those numbers are recorded claims, not freshly verified results.
4. Recommended order: clean regenerable previews/caches selectively; archive completed planning; decide which older UI/CLI interfaces to retire; extract shared CSS/types; only then remove retired code with matching build/test/doc updates. Do not delete `poc/output/` wholesale.

## File-by-file source and reference inventory

Each row explains the file's role. KEEP means relevant to a supported workflow or project support; HISTORY means evidence rather than current runtime; ARCHIVE CANDIDATE is conditional, not deletion authorization. Installed dependency files and local outputs are covered by the directory table above.

### .env.example

| File | Status | Purpose |
|---|---|---|
| `.env.example` | KEEP | Environment configuration template; keep actual secrets in private .env |

### .gitignore

| File | Status | Purpose |
|---|---|---|
| `.gitignore` | KEEP | Excludes credentials, environments, caches and local runtime output from Git |

### .scratch

| File | Status | Purpose |
|---|---|---|
| `.scratch/ai-maintenance-demo/issues/01-training-demo-scope.md` | KEEP — pending planning | Use twenty training claims with seeded demo feedback |
| `.scratch/ai-maintenance-demo/issues/02-historical-failure-evidence.md` | KEEP — pending planning | Establish genuine historical failure evidence |
| `.scratch/ai-maintenance-demo/issues/03-metric-evidence.md` | KEEP — pending planning | Establish metric and label requirements |
| `.scratch/ai-maintenance-demo/issues/04-candidate-workflow.md` | KEEP — pending planning | Choose how the engineer publishes and runs a candidate |
| `.scratch/ai-maintenance-demo/issues/05-demo-metrics.md` | KEEP — pending planning | Choose the demo metrics and target |
| `.scratch/ai-maintenance-demo/issues/06-workspace-and-demo-activation.md` | KEEP — pending planning | Choose the workspace and demo activation behavior |
| `.scratch/ai-maintenance-demo/map.md` | KEEP — pending planning | AI engineer maintenance demonstration |

### AI-Processing-part

| File | Status | Purpose |
|---|---|---|
| `AI-Processing-part/wayfarer-person-1-ai-bundle-2026-11-17-v4.zip` | KEEP | Original supplied fictional data/reference bundle; used by pack-loading commands |

### CONTEXT.md

| File | Status | Purpose |
|---|---|---|
| `CONTEXT.md` | KEEP | Wayfarer claim review and maintenance |

### Harness-part

| File | Status | Purpose |
|---|---|---|
| `Harness-part/wayfarer-person-2-harness-bundle-2026-11-17-v4.zip` | KEEP | Original supplied fictional data/reference bundle; used by pack-loading commands |

### README.md

| File | Status | Purpose |
|---|---|---|
| `README.md` | KEEP | Wayfarer Holidays — automated claims POC |

### design

| File | Status | Purpose |
|---|---|---|
| `design/azure-provider-integration.md` | KEEP — technical documentation | Azure provider integration |
| `design/claim-split-evaluation.md` | KEEP — technical documentation | Original 30 claims: training and retrospective test results |
| `design/contracts/AdmissionGrant.schema.json` | KEEP — contract reference | JSON Schema for AdmissionGrant; versioned interface reference |
| `design/contracts/EvaluationDatasetManifest.schema.json` | KEEP — contract reference | JSON Schema for EvaluationDatasetManifest; versioned interface reference |
| `design/contracts/EvaluationDatasetMetadata.schema.json` | KEEP — contract reference | JSON Schema for EvaluationDatasetMetadata; versioned interface reference |
| `design/contracts/EvaluationFrozenConfig.schema.json` | KEEP — contract reference | JSON Schema for EvaluationFrozenConfig; versioned interface reference |
| `design/contracts/ExtractionCandidateV1.schema.json` | KEEP — contract reference | JSON Schema for ExtractionCandidateV1; versioned interface reference |
| `design/contracts/ExtractionCandidateV1_1.schema.json` | KEEP — contract reference | JSON Schema for ExtractionCandidateV1_1; versioned interface reference |
| `design/contracts/ExtractionCandidateV1_2.schema.json` | KEEP — contract reference | JSON Schema for ExtractionCandidateV1_2; versioned interface reference |
| `design/contracts/ExtractionCandidateV1_3.schema.json` | KEEP — contract reference | JSON Schema for ExtractionCandidateV1_3; versioned interface reference |
| `design/contracts/ExtractionFailureV1.schema.json` | KEEP — contract reference | JSON Schema for ExtractionFailureV1; versioned interface reference |
| `design/contracts/ExtractionFailureV1_1.schema.json` | KEEP — contract reference | JSON Schema for ExtractionFailureV1_1; versioned interface reference |
| `design/contracts/ExtractionFailureV1_2.schema.json` | KEEP — contract reference | JSON Schema for ExtractionFailureV1_2; versioned interface reference |
| `design/contracts/ExtractionFailureV1_3.schema.json` | KEEP — contract reference | JSON Schema for ExtractionFailureV1_3; versioned interface reference |
| `design/contracts/ExtractionRequestV1.schema.json` | KEEP — contract reference | JSON Schema for ExtractionRequestV1; versioned interface reference |
| `design/contracts/ExtractionRequestV1_1.schema.json` | KEEP — contract reference | JSON Schema for ExtractionRequestV1_1; versioned interface reference |
| `design/contracts/ExtractionRequestV1_2.schema.json` | KEEP — contract reference | JSON Schema for ExtractionRequestV1_2; versioned interface reference |
| `design/contracts/ExtractionRequestV1_3.schema.json` | KEEP — contract reference | JSON Schema for ExtractionRequestV1_3; versioned interface reference |
| `design/contracts/SyntheticBundle.schema.json` | KEEP — contract reference | JSON Schema for SyntheticBundle; versioned interface reference |
| `design/contracts/SyntheticBundleV1_1.schema.json` | KEEP — contract reference | JSON Schema for SyntheticBundleV1_1; versioned interface reference |
| `design/contracts/SyntheticBundleV1_2.schema.json` | KEEP — contract reference | JSON Schema for SyntheticBundleV1_2; versioned interface reference |
| `design/drive-local-authorization.md` | KEEP — technical documentation | Drive authorization for a local demo |
| `design/gmail-local-authorization.md` | KEEP — technical documentation | Gmail authorization for a local demo |
| `design/harness-build-plan.md` | HISTORY — archive candidate | Wayfarer application harness build |
| `design/integrated-poc-api.md` | KEEP — technical documentation | Integrated PoC contracts |
| `design/integrated-poc-features.md` | KEEP — technical documentation | Approved feature inventory |
| `design/integrated-poc-verification.md` | KEEP — technical documentation | Integrated PoC verification — 18 November 2026 |
| `design/integrated-poc.md` | KEEP — technical documentation | Connected Wayfarer PoC |
| `design/live-claim-intake.md` | KEEP — technical documentation | Live claim demo |
| `design/permitted-evidence-and-evaluation-plan.md` | HISTORY — archive candidate | Permitted evidence and general evaluation implementation plan |
| `design/permitted-evidence-and-evaluation.md` | KEEP — technical documentation | Permitted evidence and general evaluation handoff |
| `design/person-1-ai-boundary.md` | KEEP — technical documentation | Person 1 AI boundary |
| `design/person-1-implementation-plan.md` | HISTORY — archive candidate | Person 1 AI implementation plan — 2026-11-17 |
| `design/person-2-integration.md` | KEEP — technical documentation | Person 2 integration handoff |
| `design/react-finance-workspace.md` | KEEP — technical documentation | React Finance workspace |
| `design/workflow-demo.md` | KEEP — technical documentation | Local Wayfarer workflow demonstration |

### docs

| File | Status | Purpose |
|---|---|---|
| `docs/research/2026-11-19-maintenance-evaluation.md` | KEEP | Maintenance evaluation: evidence and label requirements |
| `docs/superpowers/checkpoints/2026-11-18-wayfarer-20-10-paused.md` | HISTORY — archive candidate | Paused at the user's explicit request |
| `docs/superpowers/plans/2026-11-18-drive-authorization.md` | HISTORY — archive candidate | Separate Google Drive authorization |
| `docs/superpowers/plans/2026-11-18-react-finance-workspace.md` | HISTORY — archive candidate | React Finance workspace implementation |
| `docs/superpowers/plans/2026-11-18-wayfarer-20-10.md` | HISTORY — archive candidate | Wayfarer 20/10 development and validation plan |
| `docs/superpowers/plans/2026-11-18-wayfarer-integrated-poc.md` | HISTORY — archive candidate | Integrated Wayfarer PoC Implementation Plan |
| `docs/superpowers/plans/2026-11-18-wayfarer-workflow.md` | HISTORY — archive candidate | Wayfarer Automated Workflow Implementation Plan |
| `docs/superpowers/plans/2026-11-19-live-claim-intake.md` | HISTORY — archive candidate | Live claim intake integration |
| `docs/superpowers/plans/2026-11-19-original-document-review.md` | HISTORY — archive candidate | Original document review |
| `docs/superpowers/plans/2026-11-19-quick-demo-sign-in.md` | HISTORY — archive candidate | Quick demonstration sign-in |
| `docs/superpowers/specs/2026-11-18-wayfarer-20-10-design.md` | HISTORY — archive candidate | User-approved 20/10 claim development split |
| `docs/superpowers/specs/2026-11-18-wayfarer-integrated-poc.md` | HISTORY — archive candidate | Approved Wayfarer PoC |
| `docs/superpowers/specs/2026-11-18-wayfarer-workflow-design.md` | HISTORY — archive candidate | Wayfarer automated fictional-benchmark workflow |

### eval

| File | Status | Purpose |
|---|---|---|
| `eval/__init__.py` | KEEP — verification | Synthetic development evaluation; no client-data admission. |
| `eval/claim_partition.py` | KEEP — verification | Evaluator-only custody of the user's fixed, retrospective 20/10 partition. |
| `eval/custodian.py` | KEEP — verification | Custodian-run evaluation with frozen versions and one atomic final attempt. |
| `eval/datasets.py` | KEEP — verification | Metadata-only dataset contracts and trusted, injected case resolution. |
| `eval/fixtures/__init__.py` | KEEP — verification | Exposed synthetic development fixtures; never an untouched holdout. |
| `eval/fixtures/azure-narrative.json` | KEEP — verification | Synthetic extraction test input: azure-narrative |
| `eval/fixtures/conflicting.json` | KEEP — verification | Synthetic extraction test input: conflicting |
| `eval/fixtures/fixture_data.py` | KEEP — verification | Versioned synthetic development documents and independently specified labels. |
| `eval/fixtures/harness_example.py` | KEEP — verification | Small label-free fictional source pack shared by harness boundary tests. |
| `eval/fixtures/injection.json` | KEEP — verification | Synthetic extraction test input: injection |
| `eval/fixtures/inventory.json` | KEEP — verification | Synthetic extraction test input: inventory |
| `eval/fixtures/missing.json` | KEEP — verification | Synthetic extraction test input: missing |
| `eval/fixtures/normal.json` | KEEP — verification | Synthetic extraction test input: normal |
| `eval/fixtures/pdf_factory.py` | KEEP — verification | Construct minimal clearly synthetic text/blank PDF test artifacts. |
| `eval/fixtures/permitted_example.py` | KEEP — verification | SYNTHETIC authority/source simulation for the new permitted interface. |
| `eval/fixtures/scheduled-actual.json` | KEEP — verification | Synthetic extraction test input: scheduled-actual |
| `eval/fixtures/unknown.json` | KEEP — verification | Synthetic extraction test input: unknown |
| `eval/partitions/wayfarer-20-10-v1.json` | KEEP — verification | Fixed retrospective 20-training/10-test claim partition |
| `eval/prose_cases.py` | KEEP — verification | Explicit synthetic prose source variant; truth values reuse independent labels. |
| `eval/results/admission-evaluation/dataset-smoke.json` | HISTORY — retain evidence | Saved dataset smoke results; historical measurement, not executable code |
| `eval/results/admission-evaluation/permitted-smoke.json` | HISTORY — retain evidence | Saved permitted smoke results; historical measurement, not executable code |
| `eval/results/admission-evaluation/tests.txt` | HISTORY — retain evidence | Saved tests results; historical measurement, not executable code |
| `eval/results/admission-evaluation/verification.json` | HISTORY — retain evidence | Saved verification results; historical measurement, not executable code |
| `eval/results/azure-config-readiness.json` | HISTORY — retain evidence | Saved azure config readiness results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/comparison.json` | HISTORY — retain evidence | Saved comparison results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/conflicting-response.json` | HISTORY — retain evidence | Saved conflicting response results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/injection-response.json` | HISTORY — retain evidence | Saved injection response results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/input-cases.json` | HISTORY — retain evidence | Saved input cases results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/live-report.json` | HISTORY — retain evidence | Saved live report results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/missing-response.json` | HISTORY — retain evidence | Saved missing response results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/normal-response.json` | HISTORY — retain evidence | Saved normal response results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/parser-report.json` | HISTORY — retain evidence | Saved parser report results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/scheduled-actual-response.json` | HISTORY — retain evidence | Saved scheduled actual response results; historical measurement, not executable code |
| `eval/results/azure-live-baseline/unknown-response.json` | HISTORY — retain evidence | Saved unknown response results; historical measurement, not executable code |
| `eval/results/azure-live-code-verification.json` | HISTORY — retain evidence | Saved azure live code verification results; historical measurement, not executable code |
| `eval/results/azure-live-compact/comparison.json` | HISTORY — retain evidence | Saved comparison results; historical measurement, not executable code |
| `eval/results/azure-live-compact/conflicting-response.json` | HISTORY — retain evidence | Saved conflicting response results; historical measurement, not executable code |
| `eval/results/azure-live-compact/injection-response.json` | HISTORY — retain evidence | Saved injection response results; historical measurement, not executable code |
| `eval/results/azure-live-compact/input-cases.json` | HISTORY — retain evidence | Saved input cases results; historical measurement, not executable code |
| `eval/results/azure-live-compact/live-report.json` | HISTORY — retain evidence | Saved live report results; historical measurement, not executable code |
| `eval/results/azure-live-compact/missing-response.json` | HISTORY — retain evidence | Saved missing response results; historical measurement, not executable code |
| `eval/results/azure-live-compact/normal-response.json` | HISTORY — retain evidence | Saved normal response results; historical measurement, not executable code |
| `eval/results/azure-live-compact/parser-report.json` | HISTORY — retain evidence | Saved parser report results; historical measurement, not executable code |
| `eval/results/azure-live-compact/scheduled-actual-response.json` | HISTORY — retain evidence | Saved scheduled actual response results; historical measurement, not executable code |
| `eval/results/azure-live-compact/unknown-response.json` | HISTORY — retain evidence | Saved unknown response results; historical measurement, not executable code |
| `eval/results/azure-live-diagnostic-summary.json` | HISTORY — retain evidence | Saved azure live diagnostic summary results; historical measurement, not executable code |
| `eval/results/azure-live-flight-smoke.json` | HISTORY — retain evidence | Saved azure live flight smoke results; historical measurement, not executable code |
| `eval/results/azure-live-targeted-retests.json` | HISTORY — retain evidence | Saved azure live targeted retests results; historical measurement, not executable code |
| `eval/results/azure-live-unittest-results.txt` | HISTORY — retain evidence | Saved azure live unittest results results; historical measurement, not executable code |
| `eval/results/azure-offline-smoke.json` | HISTORY — retain evidence | Saved azure offline smoke results; historical measurement, not executable code |
| `eval/results/azure-offline-verification.json` | HISTORY — retain evidence | Saved azure offline verification results; historical measurement, not executable code |
| `eval/results/azure-token-baseline-comparison.json` | HISTORY — retain evidence | Saved azure token baseline comparison results; historical measurement, not executable code |
| `eval/results/azure-update-unittest-results.txt` | HISTORY — retain evidence | Saved azure update unittest results results; historical measurement, not executable code |
| `eval/results/command-results.json` | HISTORY — retain evidence | Saved command results results; historical measurement, not executable code |
| `eval/results/conflicting-response.json` | HISTORY — retain evidence | Saved conflicting response results; historical measurement, not executable code |
| `eval/results/fixture-evaluation-azure-update.json` | HISTORY — retain evidence | Saved fixture evaluation azure update results; historical measurement, not executable code |
| `eval/results/fixture-evaluation.json` | HISTORY — retain evidence | Saved fixture evaluation results; historical measurement, not executable code |
| `eval/results/harness-integration.json` | HISTORY — retain evidence | Saved harness integration results; historical measurement, not executable code |
| `eval/results/harness-verification.json` | HISTORY — retain evidence | Saved harness verification results; historical measurement, not executable code |
| `eval/results/injection-response.json` | HISTORY — retain evidence | Saved injection response results; historical measurement, not executable code |
| `eval/results/missing-response.json` | HISTORY — retain evidence | Saved missing response results; historical measurement, not executable code |
| `eval/results/normal-response.json` | HISTORY — retain evidence | Saved normal response results; historical measurement, not executable code |
| `eval/results/person2-smoke.json` | HISTORY — retain evidence | Saved person2 smoke results; historical measurement, not executable code |
| `eval/results/provider-disabled-response.json` | HISTORY — retain evidence | Saved provider disabled response results; historical measurement, not executable code |
| `eval/results/react-ui-verification.json` | HISTORY — retain evidence | Saved react ui verification results; historical measurement, not executable code |
| `eval/results/scheduled-actual-response.json` | HISTORY — retain evidence | Saved scheduled actual response results; historical measurement, not executable code |
| `eval/results/schema-check.json` | HISTORY — retain evidence | Saved schema check results; historical measurement, not executable code |
| `eval/results/unittest-results.txt` | HISTORY — retain evidence | Saved unittest results results; historical measurement, not executable code |
| `eval/results/unknown-response.json` | HISTORY — retain evidence | Saved unknown response results; historical measurement, not executable code |
| `eval/results/workflow/approval-export-verification.json` | HISTORY — retain evidence | Saved approval export verification results; historical measurement, not executable code |
| `eval/results/workflow/azure-targeted-v2.json` | HISTORY — retain evidence | Saved azure targeted v2 results; historical measurement, not executable code |
| `eval/results/workflow/azure-v1.json` | HISTORY — retain evidence | Saved azure v1 results; historical measurement, not executable code |
| `eval/results/workflow/azure-v2.json` | HISTORY — retain evidence | Saved azure v2 results; historical measurement, not executable code |
| `eval/results/workflow/azure-v3.json` | HISTORY — retain evidence | Saved azure v3 results; historical measurement, not executable code |
| `eval/results/workflow/baseline-v1.json` | HISTORY — retain evidence | Saved baseline v1 results; historical measurement, not executable code |
| `eval/results/workflow/baseline-v2.json` | HISTORY — retain evidence | Saved baseline v2 results; historical measurement, not executable code |
| `eval/results/workflow/baseline-v3.json` | HISTORY — retain evidence | Saved baseline v3 results; historical measurement, not executable code |
| `eval/results/workflow/comparison.json` | HISTORY — retain evidence | Saved comparison results; historical measurement, not executable code |
| `eval/results/workflow/live-intake-20261119.json` | HISTORY — retain evidence | Saved live intake 20261119 results; historical measurement, not executable code |
| `eval/results/workflow/provider-development-ledger.json` | HISTORY — retain evidence | Saved provider development ledger results; historical measurement, not executable code |
| `eval/results/workflow/user-split-20-10-20261119.json` | HISTORY — retain evidence | Saved user split 20 10 20261119 results; historical measurement, not executable code |
| `eval/results/workflow/verification.json` | HISTORY — retain evidence | Saved verification results; historical measurement, not executable code |
| `eval/run.py` | KEEP — verification | Synthetic development evaluation for explicit fixture or configured Azure processors. |
| `eval/run_azure.py` | KEEP — verification | Explicit live synthetic development baseline. Never reads raw/client archives. |
| `eval/smoke_azure.py` | KEEP — verification | End-to-end Azure adapter smoke through MockTransport; zero live requests. |
| `eval/smoke_dataset.py` | KEEP — verification | Generic development/final-run controls using exposed SYNTHETIC cases only. |
| `eval/smoke_permitted.py` | KEEP — verification | Offline synthetic PDF -> trusted mock admission -> Azure mock ->1.3 candidate. |
| `eval/smoke_person2.py` | KEEP — verification | Read-only consumer smoke of Person 1 APIs; actual Person 2 integration pending. |
| `eval/tests/__init__.py` | KEEP — verification | Local synthetic boundary regression suite. |
| `eval/tests/test_admission.py` | KEEP — verification | Admission controls exercised solely with synthetic mock authority and bytes. |
| `eval/tests/test_azure_cli.py` | KEEP — verification | CLI readiness and consent gates, using temporary synthetic configuration. |
| `eval/tests/test_azure_contracts.py` | KEEP — verification | Versioned synthetic Azure contracts; no credentials, provider calls, or files. |
| `eval/tests/test_azure_pipeline.py` | KEEP — verification | Offline Azure orchestration tests: injected transport replies, never live calls. |
| `eval/tests/test_azure_provider.py` | KEEP — verification | Local mock-HTTP regressions; this suite never loads the workspace .env. |
| `eval/tests/test_boundary.py` | KEEP — verification | Synthetic regressions for the AI candidate/provider boundary. |
| `eval/tests/test_claim_partition.py` | KEEP — verification | Partition custody/scoring tests with invented claims and labels only. |
| `eval/tests/test_custodian.py` | KEEP — verification | Final-test custody, freeze drift and a one-attempt atomic ledger. |
| `eval/tests/test_datasets.py` | KEEP — verification | Metadata-only dataset admission, resolver integrity and group isolation. |
| `eval/tests/test_documents.py` | KEEP — verification | Synthetic admitted-document decoder tests; never raw client documents. |
| `eval/tests/test_drive_authorize.py` | KEEP — verification | Offline Drive consent and private .env storage checks with synthetic inputs. |
| `eval/tests/test_eval.py` | KEEP — verification | Evaluator denominator tests use independent labels and fake processing outcomes. |
| `eval/tests/test_evidence.py` | KEEP — verification | Synthetic-only contract/provenance regressions; no client-data inputs. |
| `eval/tests/test_gmail_authorize.py` | KEEP — verification | Offline authorization/storage checks; no Google calls or real credentials. |
| `eval/tests/test_google_intake.py` | KEEP — verification | Offline contract tests: real connector over HTTPX synthetic Google responses. |
| `eval/tests/test_harness_authority.py` | KEEP — verification | Authoritative intake verifies source custody and independently computed money. |
| `eval/tests/test_harness_cli.py` | KEEP — verification | Startup and repeat initialization through the actual command-line boundary. |
| `eval/tests/test_harness_dashboard.py` | KEEP — verification | Actual HTTP boundaries of the fictional role-aware Finance workspace. |
| `eval/tests/test_harness_exports.py` | KEEP — verification | Independently validate typed synthetic exports and adversarial workbook edits. |
| `eval/tests/test_harness_identity.py` | KEEP — verification | Server-owned demonstration identity and claim-scope enforcement. |
| `eval/tests/test_harness_operations.py` | KEEP — verification | Durable operation-key binding and explicit uncertain outcomes. |
| `eval/tests/test_harness_react_assets.py` | KEEP — verification | The React build shares the harness origin without exposing workspace files. |
| `eval/tests/test_harness_service.py` | KEEP — verification | Authoritative state, human decisions and recovery using fictional sources. |
| `eval/tests/test_intake_google_workflow.py` | KEEP — verification | Offline Google -> actual PDFs -> durable worker -> personal Finance approval. |
| `eval/tests/test_intake_worker.py` | KEEP — verification | Real PDF normalization + durable intake + Finance authority; no network. |
| `eval/tests/test_permitted_pipeline.py` | KEEP — verification | The permitted contract path exercised with labelled SYNTHETIC mock hooks. |
| `eval/tests/test_poc_auth.py` | KEEP — verification | Persistent local credentials and one-time setup, using disposable files. |
| `eval/tests/test_poc_benchmark.py` | KEEP — verification | Trusted frozen-evaluation admission cannot change Finance authority. |
| `eval/tests/test_poc_engineering.py` | KEEP — verification | Persistent, provider-free engineering work stays outside financial authority. |
| `eval/tests/test_poc_feedback.py` | KEEP — verification | Feedback mutations exercise real SQLite and FinanceHarness transactions. |
| `eval/tests/test_poc_http.py` | KEEP — verification | Exercise the real HTTP/auth boundary with disposable accounts and assets. |
| `eval/tests/test_poc_intake.py` | KEEP — verification | Arrival-only demo queues preserve source custody and personal approval. |
| `eval/tests/test_poc_originals.py` | KEEP — verification | Original PDF custody stays separate from model projections and finance state. |
| `eval/tests/test_poc_preloaded_archive.py` | KEEP — verification | Removing preloads never deletes history or excludes real incoming claims. |
| `eval/tests/test_poc_review.py` | KEEP — verification | Real application review commands keep Finance authority and durable receipts. |
| `eval/tests/test_workflow_azure.py` | KEEP — verification | Optional model extraction against mock HTTP only; never read .env or labels. |
| `eval/tests/test_workflow_dashboard.py` | KEEP — verification | Regression tests for workflow dashboard |
| `eval/tests/test_workflow_eval.py` | KEEP — verification | Independent amount-scoring tests; all labels and archives are synthetic. |
| `eval/tests/test_workflow_pack.py` | KEEP — verification | Label-free import and privacy projections for fictional workflow packs. |
| `eval/tests/test_workflow_pack_selection.py` | KEEP — verification | Selected evidence reads stay inside a declared claim partition. |
| `eval/tests/test_workflow_rules.py` | KEEP — verification | Independent exact-cent examples for the fictional tour allowance rules. |
| `eval/tests/test_workflow_runner.py` | KEEP — verification | Regression tests for workflow runner |
| `eval/tests/test_workflow_split.py` | KEEP — verification | Disposable orchestration checks; no source bundle, provider or real labels. |
| `eval/tests/test_workflow_store.py` | KEEP — verification | Exercise approval, revision and spreadsheet boundaries with fictional data. |
| `eval/workflow.py` | KEEP — verification | Independent, offline exact-cent scoring of frozen fictional claim results. |
| `eval/workflow_split.py` | KEEP — verification | Train-only development, immutable freeze and one retrospective test pass. |

### poc

| File | Status | Purpose |
|---|---|---|
| `poc/__init__.py` | KEEP | Existing project proof-of-concept implementations. |
| `poc/drive_authorize.py` | KEEP | Authorize read-only Drive access and verify a claims folder before saving it. |
| `poc/gmail_authorize.py` | KEEP | Authorize a laptop's read-only Gmail demo and privately update its .env. |
| `poc/person-1-checkpoint.md` | HISTORY — archive candidate | Person 1 implementation checkpoint — 17 November 2026 |
| `poc/prompts/azure-extraction-v1.txt` | KEEP | Versioned extraction prompt used by AI processing or its fingerprints |
| `poc/prompts/extraction-v1.txt` | KEEP | Versioned extraction prompt used by AI processing or its fingerprints |
| `poc/requirements-gmail-setup.lock` | KEEP | Pinned Python dependencies for laptop Gmail OAuth setup |
| `poc/requirements.lock` | KEEP | Pinned Python dependencies for the backend |
| `poc/wayfarer_ai/__init__.py` | KEEP | Person 1 synthetic AI boundary; no financial authority or external calls. |
| `poc/wayfarer_ai/__main__.py` | KEEP | Local synthetic CLI. Azure configuration and transport require explicit mode. |
| `poc/wayfarer_ai/admission.py` | KEEP | Trusted permitted-evidence admission, exact scoped reads and revocation checks. |
| `poc/wayfarer_ai/azure_pipeline.py` | KEEP | Versioned Azure orchestration, synthetic-only, with no fixture fallback. |
| `poc/wayfarer_ai/azure_provider.py` | KEEP | Explicitly enabled Azure chat adapter with bounded, safe HTTP handling. |
| `poc/wayfarer_ai/contracts.py` | KEEP | Strict concrete API-01/02/03 projection of WAYFARER-POC-SHARED-v0.1. |
| `poc/wayfarer_ai/documents.py` | KEEP | Bounded decoding of already-admitted sanitized artifacts, never sanitization. |
| `poc/wayfarer_ai/errors.py` | KEEP | Safe finite diagnostics: never retain or render provider/document exception text. |
| `poc/wayfarer_ai/evidence.py` | KEEP | API-03 development broker: exact scoped synthetic section reads. |
| `poc/wayfarer_ai/parsing.py` | KEEP | Explicit parser for labelled SYNTHETIC sections, never raw OCR. |
| `poc/wayfarer_ai/pipeline.py` | KEEP | Bounded, read-only synthetic orchestration and independent candidate checks. |
| `poc/wayfarer_ai/providers.py` | KEEP | Provider seam. Only the labelled fixture implementation is enabled. |
| `poc/wayfarer_intake/__init__.py` | KEEP | Read-only claim intake and bounded local processing. |
| `poc/wayfarer_intake/__main__.py` | KEEP | Read-only source check and local upload-kit preparation for the fixed ten. |
| `poc/wayfarer_intake/config.py` | KEEP | Bounded local settings; values never appear in logs or status responses. |
| `poc/wayfarer_intake/google.py` | KEEP | Bounded, read-only Google polling. No provider calls or remote mutations. |
| `poc/wayfarer_intake/normalize.py` | KEEP | Actual arrivals plus trusted reference files, never archived claim evidence. |
| `poc/wayfarer_intake/worker.py` | KEEP | Persistent bounded intake. Google remains read-only; Finance owns approval. |
| `poc/wayfarer_poc/__init__.py` | KEEP | Persistent local Wayfarer PoC; FinanceHarness remains monetary authority. |
| `poc/wayfarer_poc/__main__.py` | KEEP | Run with python -m poc.wayfarer_poc --seed-demo --open. |
| `poc/wayfarer_poc/application.py` | KEEP | Composition root. Financial authority remains in FinanceHarness. |
| `poc/wayfarer_poc/auth.py` | KEEP | Private one-time setup and persistent, revocable local password sessions. |
| `poc/wayfarer_poc/benchmark.py` | KEEP | Trusted-host admission of frozen measurements, never financial authority. |
| `poc/wayfarer_poc/common.py` | KEEP | Small shared contracts for the authenticated local application. |
| `poc/wayfarer_poc/engineering.py` | KEEP | Persistent engineering evidence without financial or provider authority. |
| `poc/wayfarer_poc/feedback.py` | KEEP | Versioned feedback and actor-owned workspace state in Finance transactions. |
| `poc/wayfarer_poc/http.py` | KEEP | Loopback-only same-origin adapter for the connected React application. |
| `poc/wayfarer_poc/intake.py` | KEEP | Trusted arrival admission for an isolated fictional demonstration session. |
| `poc/wayfarer_poc/local_runner.py` | KEEP | Bounded offline fixture executors. These are not AI models or accuracy claims. |
| `poc/wayfarer_poc/originals.py` | KEEP | Private original PDFs for human review, separate from model evidence. |
| `poc/wayfarer_poc/review.py` | KEEP | Finance review projection and exact-revision commands. |
| `poc/wayfarer_poc/seed.py` | KEEP | Fictional, label-free source custody for the integrated local demonstration. |
| `poc/wayfarer_ui/index.html` | KEEP if harness UI retained | HTML entry point for this frontend build |
| `poc/wayfarer_ui/package-lock.json` | KEEP | Exact frontend dependency resolution for npm ci |
| `poc/wayfarer_ui/package.json` | KEEP | Frontend dependencies and scripts for connected app, harness and prototype |
| `poc/wayfarer_ui/playwright.config.ts` | KEEP if harness UI retained | Browser regression-test selection and execution configuration |
| `poc/wayfarer_ui/playwright.poc.config.ts` | KEEP | Browser regression-test selection and execution configuration |
| `poc/wayfarer_ui/poc/App.tsx` | KEEP | Application shell and workspace routing |
| `poc/wayfarer_ui/poc/Auth.tsx` | KEEP | Local account setup and sign-in interface |
| `poc/wayfarer_ui/poc/DocumentWorkspace.tsx` | KEEP | Document selection and comparison workspace |
| `poc/wayfarer_ui/poc/DraftControls.tsx` | KEEP | Draft save and recovery controls |
| `poc/wayfarer_ui/poc/EngineerWorkspace.tsx` | KEEP | Engineering investigation and maintenance workspace |
| `poc/wayfarer_ui/poc/FinanceWorkspace.tsx` | KEEP | Claim inbox, review and personal Finance decisions |
| `poc/wayfarer_ui/poc/LiveIntake.tsx` | KEEP | Incoming claim status interface |
| `poc/wayfarer_ui/poc/OriginalDocument.tsx` | KEEP | Original PDF rendering with PDF.js and text fallback |
| `poc/wayfarer_ui/poc/api.ts` | KEEP | HTTP client and response/error helpers |
| `poc/wayfarer_ui/poc/contracts.ts` | KEEP | Connected UI contracts; imports shared src/types.ts |
| `poc/wayfarer_ui/poc/documentState.ts` | KEEP | Document viewing position and cache state |
| `poc/wayfarer_ui/poc/documents.css` | KEEP | Styles for documents |
| `poc/wayfarer_ui/poc/hooks.ts` | KEEP | Reusable API loading, draft and preference hooks |
| `poc/wayfarer_ui/poc/index.html` | KEEP | HTML entry point for this frontend build |
| `poc/wayfarer_ui/poc/main.tsx` | KEEP | React entry point and global style imports |
| `poc/wayfarer_ui/poc/original-document.css` | KEEP | Styles for original document |
| `poc/wayfarer_ui/poc/styles.css` | KEEP | Styles for styles |
| `poc/wayfarer_ui/poc/tsconfig.json` | KEEP | TypeScript checking configuration for this frontend target |
| `poc/wayfarer_ui/poc/vite.config.mjs` | KEEP | Vite build/dev configuration for this frontend target |
| `poc/wayfarer_ui/prototypes/dossier/App.tsx` | ARCHIVE CANDIDATE — prototype | Application shell and workspace routing |
| `poc/wayfarer_ui/prototypes/dossier/Documents.tsx` | ARCHIVE CANDIDATE — prototype | Illustrative prototype document viewer |
| `poc/wayfarer_ui/prototypes/dossier/EngineeringWorkspace.tsx` | ARCHIVE CANDIDATE — prototype | Prototype engineering workspace |
| `poc/wayfarer_ui/prototypes/dossier/FlagsPanel.tsx` | ARCHIVE CANDIDATE — prototype | Prototype feedback interface |
| `poc/wayfarer_ui/prototypes/dossier/README.md` | ARCHIVE CANDIDATE — prototype | Dossier review prototype |
| `poc/wayfarer_ui/prototypes/dossier/WorkspaceSwitcher.tsx` | ARCHIVE CANDIDATE — prototype | Prototype role/workspace switcher |
| `poc/wayfarer_ui/prototypes/dossier/engineering.css` | KEEP — shared | Shared current-app and prototype styling |
| `poc/wayfarer_ui/prototypes/dossier/engineeringData.ts` | ARCHIVE CANDIDATE — prototype | Sample prototype engineering telemetry |
| `poc/wayfarer_ui/prototypes/dossier/fixtures.ts` | ARCHIVE CANDIDATE — prototype | Fictional fixture data |
| `poc/wayfarer_ui/prototypes/dossier/index.html` | ARCHIVE CANDIDATE — prototype | HTML entry point for this frontend build |
| `poc/wayfarer_ui/prototypes/dossier/main.tsx` | ARCHIVE CANDIDATE — prototype | React entry point and global style imports |
| `poc/wayfarer_ui/prototypes/dossier/styles.css` | KEEP — shared | Shared current-app and prototype styling |
| `poc/wayfarer_ui/prototypes/dossier/tsconfig.json` | ARCHIVE CANDIDATE — prototype | TypeScript checking configuration for this frontend target |
| `poc/wayfarer_ui/prototypes/dossier/types.ts` | ARCHIVE CANDIDATE — prototype | Shared TypeScript data models |
| `poc/wayfarer_ui/prototypes/dossier/vite.config.mjs` | ARCHIVE CANDIDATE — prototype | Vite build/dev configuration for this frontend target |
| `poc/wayfarer_ui/src/App.tsx` | KEEP if harness UI retained | Application shell and workspace routing |
| `poc/wayfarer_ui/src/api.ts` | KEEP if harness UI retained | HTTP client and response/error helpers |
| `poc/wayfarer_ui/src/components/BatchDialog.tsx` | KEEP if harness UI retained | Harness batch review and consent dialog |
| `poc/wayfarer_ui/src/components/ClaimDrawer.tsx` | KEEP if harness UI retained | Harness claim evidence drawer |
| `poc/wayfarer_ui/src/components/ClaimsTable.tsx` | KEEP if harness UI retained | Harness claim table |
| `poc/wayfarer_ui/src/components/shared.tsx` | KEEP if harness UI retained | Shared harness display components and formatting |
| `poc/wayfarer_ui/src/favicon.svg` | KEEP if harness UI retained | favicon asset/configuration |
| `poc/wayfarer_ui/src/main.tsx` | KEEP if harness UI retained | React entry point and global style imports |
| `poc/wayfarer_ui/src/styles.css` | KEEP if harness UI retained | Styles for styles |
| `poc/wayfarer_ui/src/types.ts` | KEEP — shared | Shared TypeScript data models |
| `poc/wayfarer_ui/tests/README.md` | KEEP — verification | README |
| `poc/wayfarer_ui/tests/benchmark-panel.spec.ts` | KEEP — verification | Browser regression tests: benchmark-panel |
| `poc/wayfarer_ui/tests/fixture_server.py` | KEEP — verification | Serve only a disposable, trusted fictional pack for the browser checks. |
| `poc/wayfarer_ui/tests/fixtures.ts` | KEEP — verification | Fictional fixture data |
| `poc/wayfarer_ui/tests/poc-workspace.spec.ts` | KEEP — verification | Browser regression tests: poc-workspace |
| `poc/wayfarer_ui/tests/poc_fixture_server.py` | KEEP — verification | Disposable real connected application for browser acceptance; no providers. |
| `poc/wayfarer_ui/tests/workspace.spec.ts` | KEEP — verification | Browser regression tests: workspace |
| `poc/wayfarer_ui/tsconfig.json` | KEEP if harness UI retained | TypeScript checking configuration for this frontend target |
| `poc/wayfarer_ui/vite.config.ts` | KEEP if harness UI retained | Vite build/dev configuration for this frontend target |
| `poc/wayfarer_workflow/__init__.py` | KEEP | Local fictional-benchmark claim workflow; no payment capability. |
| `poc/wayfarer_workflow/__main__.py` | KEEP | Run the local fictional benchmark, then serve its Finance review workspace. |
| `poc/wayfarer_workflow/authority.py` | KEEP | Server-owned fictional pack custody and independent candidate admission. |
| `poc/wayfarer_workflow/azure.py` | KEEP | Explicit, bounded Azure extraction from privacy-minimized evidence sections. |
| `poc/wayfarer_workflow/dashboard.html` | KEEP if older servers retained | Older server-rendered dashboard template |
| `poc/wayfarer_workflow/dashboard.py` | KEEP if older servers retained | Loopback-only Finance demonstration; no real authentication or payment API. |
| `poc/wayfarer_workflow/exports.py` | KEEP | Deterministic synthetic XLSX exports with independent structural validation. |
| `poc/wayfarer_workflow/harness.html` | KEEP if older servers retained | Older server-rendered dashboard template; harness fallback when React build is absent |
| `poc/wayfarer_workflow/harness.py` | KEEP | Authoritative local Finance harness for the supplied fictional benchmark. |
| `poc/wayfarer_workflow/harness_dashboard.py` | KEEP if older servers retained | Loopback HTTP adapter for the fictional, role-aware Finance harness. |
| `poc/wayfarer_workflow/identity.py` | KEEP | Fixed local demonstration identities; no production authentication is claimed. |
| `poc/wayfarer_workflow/operations.py` | KEEP | Transaction-owned operation reservations with immutable replay bindings. |
| `poc/wayfarer_workflow/pack.py` | KEEP | Bounded, label-free reader for the fictional Wayfarer demonstration pack. |
| `poc/wayfarer_workflow/rules.py` | KEEP | Pure exact-cent calculations for the fictional Wayfarer policy. |
| `poc/wayfarer_workflow/runner.py` | KEEP | Label-free orchestration: input references and evidence never include answers. |
| `poc/wayfarer_workflow/store.py` | KEEP | Transactional local demonstration state, explicit approval and safe XLSX export. |

### scope

| File | Status | Purpose |
|---|---|---|
| `scope/harness-traceability.md` | HISTORY — archive candidate | Finance harness coverage and current ownership |
| `scope/person-1-open-questions.md` | HISTORY — archive candidate | Person 1 open questions and blocked milestones |
| `scope/person-1-traceability.md` | HISTORY — archive candidate | Person 1 requirements and evidence traceability |

### skill

| File | Status | Purpose |
|---|---|---|
| `skill/llm-project-scoping/SKILL.md` | SEPARATE DELIVERABLE | SKILL |
| `skill/llm-project-scoping/assets/evidence-log.md` | SEPARATE DELIVERABLE | evidence log |
| `skill/llm-project-scoping/assets/scoping-document.md` | SEPARATE DELIVERABLE | scoping document |
| `skill/llm-project-scoping/references/question-bank.md` | SEPARATE DELIVERABLE | question bank |
| `skill/llm-project-scoping/references/red-flags.md` | SEPARATE DELIVERABLE | red flags |

### study-guide

| File | Status | Purpose |
|---|---|---|
| `study-guide/app.js` | SEPARATE DELIVERABLE | Study-guide browser interaction |
| `study-guide/assets/aisg-emblem.png` | SEPARATE DELIVERABLE | Study-guide visual asset |
| `study-guide/assets/aisg-logo.webp` | SEPARATE DELIVERABLE | Study-guide visual asset |
| `study-guide/assets/starfield.svg` | SEPARATE DELIVERABLE | Study-guide visual asset |
| `study-guide/assets/vendor/katex/LICENSE.txt` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/contrib/auto-render.min.js` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_AMS-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Caligraphic-Bold.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Caligraphic-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Fraktur-Bold.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Fraktur-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Main-Bold.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Main-BoldItalic.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Main-Italic.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Main-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Math-BoldItalic.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Math-Italic.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_SansSerif-Bold.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_SansSerif-Italic.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_SansSerif-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Script-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Size1-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Size2-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Size3-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Size4-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/fonts/KaTeX_Typewriter-Regular.woff2` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/katex.min.css` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/katex/katex.min.js` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/mermaid/LICENSE.txt` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/assets/vendor/mermaid/mermaid.min.js` | SEPARATE DELIVERABLE | Bundled offline rendering dependency or font; retain license notices with redistributed assets |
| `study-guide/build.py` | SEPARATE DELIVERABLE | Assemble index.html for the AIAP study notes (Section 0 orientation; Sections 1 and 2, read on Days 1-2). |
| `study-guide/content/day1-practice.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day1-practice |
| `study-guide/content/day1-quiz.json` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day1-quiz |
| `study-guide/content/day1-scoping.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day1-scoping |
| `study-guide/content/day1-start.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day1-start |
| `study-guide/content/day1-usecases.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day1-usecases |
| `study-guide/content/day2-delivery.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day2-delivery |
| `study-guide/content/day2-design.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day2-design |
| `study-guide/content/day2-diagrams.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day2-diagrams |
| `study-guide/content/day2-evaluation.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day2-evaluation |
| `study-guide/content/day2-practice.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day2-practice |
| `study-guide/content/day2-quiz.json` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day2-quiz |
| `study-guide/content/day2-risk-ops.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: day2-risk-ops |
| `study-guide/content/section0.html` | SEPARATE DELIVERABLE | Editable study-guide chapter or quiz source: section0 |
| `study-guide/index.html` | SEPARATE DELIVERABLE | Generated standalone study-guide page; rebuild with build.py |
| `study-guide/styles.css` | SEPARATE DELIVERABLE | Study-guide presentation |

Inventory: 365 files, excluding the report itself and the generated/private directory classes above. Python source files were parsed successfully for structural inspection; no application behavior was executed.
