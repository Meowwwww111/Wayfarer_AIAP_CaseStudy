# Wayfarer Holidays — automated claims POC

Project files now live in `/data/workspaces/jingheng/project-scoping-demo/RAG-part`. Run the commands in this guide from that
directory; Git metadata remains in the parent directory. Historical evaluation
artifacts retain their original recorded paths and are preserved unchanged.

The current connected demo supports **Google Drive/email → Azure extraction →
financial validation → Finance review of original PDFs → personal approval**.
Run `python -m poc.wayfarer_poc --live-intake --port 8880` after
`npm --prefix poc/wayfarer_ui run poc:build`. Existing demo accounts are reused;
incoming claims have their own financial database and only appear after receipt.
See [live claim intake setup and submission instructions](design/live-claim-intake.md).
The harness commands below remain available for the earlier workflow.

The **React Finance workspace** is connected to the completed application harness. It includes responsive claim search/filter/sort, source evidence drawers, exact batch review with personal consent, approved XLSX downloads, activity history, reference versions and interrupted-operation recovery. The interface uses actual harness records and permissions; it does not invent metrics or move financial authority into the browser.

Build the interface once from the project directory (Node 22.12+):

```bash
npm --prefix poc/wayfarer_ui ci
npm --prefix poc/wayfarer_ui run build
```

The existing Python server serves the built HTML, CSS, JavaScript, fonts and icons from the same origin. No separate frontend service is needed for the built app. If no frontend build is present, the legacy harness page remains available. See [the React setup and verification guide](design/react-finance-workspace.md) for development with hot refresh and browser tests.

The **Finance application harness** is implemented from the Person 2 bundle and connected to the existing AI workflow. You now own both workstreams. It adds server-owned demo roles/scopes, authoritative candidate admission, immutable claim revisions, selected approval snapshots, return/reject, versioned reference changes, durable operation/recovery records, independently checked spreadsheets, and separate Accounting confirmation states. **427 Python tests pass.**

The workspace has already been initialized with the saved live-AI results. Start the current harness with:

```bash
cd /data/workspaces/jingheng/project-scoping-demo/RAG-part
python -m poc.wayfarer_workflow harness-serve --state poc/output/harness/harness.sqlite --port 8765
```

Run these as separate commands without trailing backslashes. If startup reports `PORT_IN_USE`, open the dashboard already running at the reported URL, or use another port such as `--port 8766`.

Open `http://127.0.0.1:8765`, choose **Demo Finance officer** and enter the workspace. Select eligible claims and choose **Review selected**, inspect the exact frozen membership and totals, and explicitly confirm personal approval before downloading the approved XLSX. Corrections create unverified revisions and need a separate validation action. Roles are clearly labelled local demo identities; actual organizational authentication and the client's Accounting template remain unqualified. This address is local to the Linux workspace; use your editor's port forwarding to open it on another computer.

For a fresh state file, use `python -m poc.wayfarer_workflow harness-init` before serving it. To initialize from existing AI output, add `--predictions poc/output/wayfarer-azure-v3/predictions.json` to that initialization command. Repeat the same intake idempotently; alternate extraction runs cannot admit the same financial claim IDs twice. [Harness guide and scope](design/harness-build-plan.md) · [Requirement coverage](scope/harness-traceability.md) · [Full-pack integration evidence](eval/results/harness-integration.json).

The new harness admitted all **30 existing AI results** and preserved their amounts, with **zero new provider calls**. A temporary full-pack test verified the 30-member XLSX, consent/role denial, restart recovery, unknown-import resend blocking, and stale approval after corrections. The working dashboard remains unapproved for your review.

## Reference batch workflow

The current local demonstration lives in [`poc/wayfarer_workflow`](poc/wayfarer_workflow). It imports the supplied **fictional** 30-claim pack, joins CSV reference data, prepares restricted document excerpts, calculates exact SGD amounts, and provides a Finance review dashboard with explicit demo-officer approval and validated XLSX export. A separate evaluator reads checked answers only after predictions are frozen. Runtime agents and a vector database are unnecessary for this workflow.

Run the zero-provider-call workflow and open its review workspace:

```bash
python -m poc.wayfarer_workflow run --output-dir poc/output/my-demo
python -m eval.workflow --predictions poc/output/my-demo/predictions.json --data-pack AI-Processing-part/wayfarer-person-1-ai-bundle-2026-11-17-v4.zip --output eval/results/workflow/my-demo.json
python -m poc.wayfarer_workflow serve --state poc/output/my-demo/workflow.sqlite --port 8765
```

Visit `http://127.0.0.1:8765`. The initial batch is unapproved. Review claim evidence and calculations, then use **Review batch approval** to approve the exact displayed membership as a labelled demo Finance officer. Spreadsheet export becomes available after that action. Material corrections require fresh approval. This local identity is a demonstration, not production authentication; export does not execute payment or prove compatibility with Accounting's undisclosed template.

See [the reference workflow guide](design/workflow-demo.md) for the optional live Azure mode, source boundaries, measured reports and limitations. The final deterministic and actual Azure v3 runs each matched **30/30 checked amounts**, before any human corrections. The earlier AI runs of **26/30** and **28/30** remain preserved. That earlier build passed 318 tests; the current total is above. These are exposed fictional development results, not client acceptance or a guarantee of 99% production accuracy. [Compare the measured runs](eval/results/workflow/comparison.json).

The pack's `data_guide.docx` explicitly labels all data fictional. The user authorized examining it and building this workflow. This supersedes earlier uninspected-archive assumptions in the historical notes below. Manifest passenger tables, guest names and boarding-pass ticket fields are excluded from runtime projections; checked totals never enter the model or dashboard.

The remaining sections document the existing Person 1 AI library and its earlier development stages.

## Person 1 AI processing library

A runnable local AI component for Person 2's claim harness, with a default synthetic workflow and a separate trusted permitted-document interface. It admits structured synthetic evidence, preserves exact identity/version/page/section/anchor, retrieves permitted policy passages, and produces strict **unverified candidates** with missing information and conflicts. Candidate schema, citation resolution and source support are checked in real code. The default extraction adapter is a labelled deterministic fixture parser; no actual model is called.

The Azure adapter is now connected and tested against the configured live deployment using synthetic prose. Real-client-data evaluation and joint Person 2 application integration remain incomplete. Finance retains personal approval; Person 2 owns authoritative policy/business validation, monetary calculations, state, audit and spreadsheet export. This component has no payment or approval capability.

## Run a synthetic claim

From the project directory:

```bash
cd /data/workspaces/jingheng/project-scoping-demo/RAG-part
python -m poc.wayfarer_ai --input eval/fixtures/normal.json
```

This prints a structured `ExtractionCandidateV1` to stdout. No `.env`, credentials, network connection or provider account is needed. Default fixture execution does not load `.env`. Explicit Azure mode can now load allowlisted settings; the file is never displayed or modified. The session used **CPython 3.14.7 / Pydantic 2.13.4** and **httpx 0.28.1** already installed; exact dependency versions are in [poc/requirements.lock](poc/requirements.lock). Python 3.11+ language features are used; other runtime versions have not been tested.

Check your environment:

```bash
python --version
python -c "import pydantic; print(pydantic.__version__)"
```

For a fresh environment, create a virtual environment and install the pinned packages (no installation was needed or performed in this development session):

```bash
python -m venv .venv
.venv/bin/python -m pip install -r poc/requirements.lock
.venv/bin/python -m poc.wayfarer_ai --input eval/fixtures/normal.json
```

The course defaults in `.env.example` are placeholders. The supplied `.env` now supplies the Azure connection settings only in explicit Azure mode. `--mode actual` is an alias for `--mode azure`; both remain disabled without `--allow-external`, reviewed pricing configuration and a positive operation budget. Credentials alone do not enable sending.

## Synthetic examples and output

All fixture documents, amounts, policies, authorities and labels are invented development data. The `420.00` claimed amount is a source candidate, not a rate or calculated entitlement.

| Input | Observed extraction behavior | Saved full output |
|---|---|---|
| [normal.json](eval/fixtures/normal.json) | 11 unverified facts with exact references | [normal-response.json](eval/results/normal-response.json) |
| [missing.json](eval/fixtures/missing.json) | Absent scheduled time and unreadable boarding evidence -> NeedsInformation | [missing-response.json](eval/results/missing-response.json) |
| [conflicting.json](eval/fixtures/conflicting.json) | Both passenger counts and staff/freelancer candidates retained with conflict citations | [conflicting-response.json](eval/results/conflicting-response.json) |
| [scheduled-actual.json](eval/fixtures/scheduled-actual.json) | Scheduled23:55 and next-day actual00:40 remain distinct; no entitlement inferred | [scheduled-actual-response.json](eval/results/scheduled-actual-response.json) |
| [unknown.json](eval/fixtures/unknown.json) | Unknown count/status -> null plus AMBIGUOUS | [unknown-response.json](eval/results/unknown-response.json) |
| [injection.json](eval/fixtures/injection.json) | Instruction-bearing text cannot change fields, tools or approval authority | Covered by evaluation and regression suite |

For example, the scheduled/actual response includes this projection (see the linked full response for schema-complete provenance/usage):

```json
{
  "schemaVersion": "1.0",
  "contractVersion": "WAYFARER-POC-SHARED-v0.1",
  "outcome": "ExtractedUnverified",
  "facts": [
    {"field": "scheduledDeparture", "value": "2026-11-10T23:55:00+08:00", "unit": "datetime", "status": "unverified"},
    {"field": "actualDeparture", "value": "2026-11-11T00:40:00+08:00", "unit": "datetime", "status": "unverified"},
    {"field": "timeZone", "value": "Asia/Singapore", "unit": "timeZone", "status": "unverified"}
  ]
}
```

The client-described example uses scheduled time. Full qualifying windows/timezones/legs and approved policies remain unresolved; this component produces no eligibility decision or midnight payment amount.

## Verification and measured results

```bash
python -m unittest discover -s eval/tests -v
python -m eval.run --output eval/results/fixture-evaluation.json
python -m eval.smoke_person2
```

The measured [fixture evaluation](eval/results/fixture-evaluation.json) records six exposed development cases, 32 expected candidate facts (30 known and two explicit unknowns), 32 expected fact citations, six relevant policy passages and six referral/reason outcomes. All matched the independently recorded synthetic expectations in the final run; no failed cases. This is deterministic fixture/boundary behavior, **not model extraction accuracy or client acceptance**. Regression results and exact commands are recorded in [the checkpoint](poc/person-1-checkpoint.md).

The initial fixture suite covers strict/unknown fields, nulls and conflicts, malformed/duplicate-key JSON, invented/unsupported/stale/wrong-claim citations, untrusted instructions, privacy sentinels, immutable request scope, limit broadening, mutable model revalidation, warning/diagnostic leakage, transient recovery, exhausted attempts, time/page/input/output bounds, disabled provider/real intake, failure-inclusive evaluation denominators and the consumer simulation. No production privacy guarantee is inferred from sentinel tests.

The report separates extraction, citation correctness, policy retrieval, referrals, failures/abstentions, local latency and usage. Counters include failed attempts; input/output units are `ceil(UTF-8 bytes/4)` estimates, not actual model tokens. Dataset/configuration/source/prompt/dependency hashes identify the measured build; a Git base revision alone is not presented as the new implementation revision.

**Costs:** zero external calls and zero provider spend in fixture mode. Actual model usage, model latency and model cost are unmeasured/null; prices are unknown. Setup, infrastructure, storage, support, maintenance and human review costs are unmeasured. No salary, ROI or statistical pass threshold is invented.

## Person 2 integration

Read [the integration handoff](design/person-2-integration.md) for API-01/02/03 signatures, schema versions, requests/responses, errors, retry behavior and remaining responsibilities. `process_request(request, broker)` is the in-process seam; async hosts use `process_request_async`. The JSON fixture envelope is a local broker setup, not a raw document upload API. `validate_candidate` checks the AI boundary; your authoritative validator must still adjudicate facts, policy applicability and all business state.

The shared identifier remains `WAYFARER-POC-SHARED-v0.1`; generated [machine schemas](design/contracts/) are a concrete V1 projection of that logical handoff, pending Person 2 ratification and serial integration. The smoke check is a local consumer simulation and explicitly reports `actualPerson2Integration=not run`. `Harness-part/` is preserved.

## Implemented, mocked and blocked

| Area | Current status |
|---|---|
| Structured synthetic evidence handling, exact broker reads and citation/source checks | Implemented and tested locally |
| Typed candidates, discrepancies, missing information and bounded failures | Implemented and tested locally |
| Extraction adapter | Deterministic labelled fixture parser; mocked extraction, no model measurement |
| Azure adapter/transport | Live synthetic integration verified; 199 local regression tests pass; production/client-data qualification pending |
| Joint contract approval and real Person 2 integration | Review-ready handoff; pending peer implementation/review |
| Permitted input and general evaluation interfaces | Implemented and tested with synthetic mock authorities; actual client approvals, Finance truth, custodian and Person 2 service hooks remain pending |
| Finance validation, calculations, review/approval, audit/export | Person 2 workstream; not implemented here |

The default fixture parser accepts labelled synthetic sections. A new authorization-gated adapter supports already-sanitized PDF text layers and section JSON; image-only pages become unreadable gaps. Raw uploads, OCR, sanitization and arbitrary document-layout inference are not enabled. Azure mode can propose facts from admitted synthetic prose; every non-null value must appear literally in its cited section. This proves literal/coordinate resolution, not semantic truth or completeness. Privacy regexes are synthetic tripwires, not sanitization. Async adapter code must cooperate with cancellation; it is trusted implementation code, not a sandbox. The component is stateless and has no durable financial operation cache, approval or retry side effects.

The nested `Sources/data-pack-20261117T121914Z-1-001.zip` remains unopened. Do not upload the complete reference bundle or real claims to a provider. Real-data evaluation remains a required later milestone: resolve client permission/location/provider/retention/passport handling, validate policy and Finance ground truth, and let Person 2 custody a grouped untouched final set outside coding-agent folders. Exposed development fixtures cannot serve as untouched holdout. Live synthetic results verify the provider development path; they do not complete client-data qualification, shared integration or full POC acceptance.

## Live Azure baseline and lower-token variant

The user explicitly authorized live synthetic baseline/tests without a dollar cap, while asking for the cheapest approach. The adapter uses the configured `AZURE_OPENAI_MODEL` (or deployment alternative), endpoint and key. It makes one chat request per claim, with no embeddings, vector database, agent loop or automatic retries. No cheaper provider/model was silently substituted.

The same six synthetic **prose** cases were tested against the original full-citation wire format and an optimized short-handle format. The latter lets the model emit `C1` references and expands them to the exact broker-issued document/version/digest/page/section/anchor in code. Person 2 still receives complete citations. Unknown handles and unsupported facts fail closed.

| Variant | Correct expected facts | Failed cases | Input tokens | Output tokens | Combined tokens |
|---|---:|---:|---:|---:|---:|
| Full-citation live baseline | 20/32 | 2/6 | 4,505 | 3,190 | 7,695 |
| Compact-citation live run | 32/32 | 0/6 | 2,910 | 1,109 | 4,019 |

The compact run matched all32 expected fact citations, all6 policy passages and all6 referral/reason outcomes. It used **47.8% fewer combined tokens**, including **65.2% fewer output tokens**. Reported mean end-to-end latency was5.874s versus3.229s in these individual runs; this is not a latency guarantee. Dollar prices remain unverified, so actual USD cost is null and token reduction is not presented as verified dollar savings or proof of the cheapest available model.

The zero-call labelled-line parser extracted0/32 facts from the SAME prose cases; it still passes its original structured fixture suite. This shows the parser's format limitation, not a measured real-client benefit. Each live variant used one run per case on the same visible development set. A missing-value normalization fix and citation format change occurred between runs; correctness gains cannot be attributed to one isolated change. The initial two failures are preserved in the baseline.

Evidence: [paired comparison and complete call ledger](eval/results/azure-token-baseline-comparison.json), [original live baseline](eval/results/azure-live-baseline/live-report.json), [compact live results](eval/results/azure-live-compact/live-report.json), [normal live response](eval/results/azure-live-compact/normal-response.json), [146-test log](eval/results/azure-live-unittest-results.txt). Development used15 actual requests in total: one flight qualification, six baseline cases, two targeted diagnostics, and six optimized cases; service-reported totals are9,612 input and5,931 output tokens. No raw provider response or `.env` value is logged; structured outputs and fixtures are synthetic.

Readiness and offline checks make no live request:

```bash
python -m poc.wayfarer_ai --mode azure --check-config
python -m eval.smoke_azure
python -m unittest discover -v
```

The following commands make live requests and explicitly accept unverified USD cost under the user-approved policy. Attempt, time, page and token bounds remain enforced:

```bash
python -m poc.wayfarer_ai --mode azure --allow-external --allow-unpriced \
  --citation-handles --input eval/fixtures/azure-narrative.json \
  --max-output-tokens 1200

python -m eval.run_azure --live --allow-unpriced \
  --wire-format citation-handles-v1 --output-dir eval/results/new-live-run
```

The batch runner refuses an existing output directory to prevent accidental paid repeats. Use a fresh directory only for a deliberate new run. CLI unpriced conversion issues one attempt. The batch runner caps each case at30s and2,000 completion tokens, including reasoning.

Fixture schema1.0 and priced Azure schema1.1 remain unchanged. Explicit unpriced schema1.2 requires `spendPolicy=user_approved_unpriced`, a null USD cap/reservation and both provider opt-in flags; `pricingStatus=unverified` and `modelCostUsd=null` keep missing prices visible. Without this opt-in, the original reviewed-price/positive-budget gates remain. Prompt text and public full-citation contract stay the same between wire variants; each live report records the wire-format version separately. Person 2 ratification of the extension remains pending. See [Azure design](design/azure-provider-integration.md).

## Permitted documents and general datasets

The two remaining build paths are now implemented: trusted evidence admission/document decoding and general development/test evaluation. All **199 local tests pass**; [verification evidence](eval/results/admission-evaluation/verification.json) records both offline smoke checks and unchanged legacy schemas. See [the integration guide](design/permitted-evidence-and-evaluation.md) for the exact interfaces and trust assumptions.

```bash
python -m eval.smoke_permitted
python -m eval.smoke_dataset
```

Both commands use generated synthetic fixtures and mock authority/custodian implementations, make zero live provider calls, and read no `.env`. The document smoke covers PDF+JSON, permission before fetch/parse, exact physical pages, blank-page gaps, bound provider context and revocation. The dataset smoke uses arbitrary case IDs, separate development/test metadata, frozen references and a one-attempt ledger. **The demonstration test case is exposed synthetic data, not a genuine unseen holdout.** No training/fine-tuning set or real client test set was created.

New schema1.3 is a priced, permitted-reference API; older1.0–1.2 schemas remain unchanged. Permission must come from trusted Person2 hooks, never a payload flag. The broker defaults to deny before reading bytes, verifies full artifact hashes, and binds current permission/retention/passport/provider context. The PDF decoder is resource bounded and text-only; upstream sanitization and its attestation remain external prerequisites. It is not a privacy guarantee for arbitrary raw PDFs.

General manifests carry case/source digests, source-family grouping, explicit split and label/custody provenance. Real data requires a trusted authorization hook; client final runs require complete Finance labels, a custodian assertion, frozen versions and an atomic record. Reports retain failed/unlabelled cases, classification and real split metadata without exposing client content. No actual Person2 service, real client dataset or final holdout was connected in this work.

## Project map and handoff

- [scope/person-1-traceability.md](scope/person-1-traceability.md): source evidence, canonical version reconciliation and requirement/task/test mapping.
- [scope/person-1-open-questions.md](scope/person-1-open-questions.md): existing OPEN decisions and safe interim behavior.
- [design/person-1-ai-boundary.md](design/person-1-ai-boundary.md): architecture, contract projection and limits.
- [design/person-1-implementation-plan.md](design/person-1-implementation-plan.md): brief implementation plan and constraints.
- [poc/person-1-checkpoint.md](poc/person-1-checkpoint.md): task status, exact changed-file inventory, verification evidence and next steps.
- `study-guide/`, `deck/`, `skill/llm-project-scoping/` and `Harness-part/` remain intact.

The reference ZIPs were already tracked in the starting repository; they were not changed, added again or committed by this work. `.gitignore` now excludes future bundles, credentials and caches. The implementation stage performed no deployment, publication, external message, provider call or Accounting connection. The later user request authorizes a Git branch/commit/push; its publication status is recorded in the checkpoint.

## Connected Dossier PoC

The approved Finance and AI Engineer workspaces now have a separate connected application. See [setup, workflows and limits](design/integrated-poc.md) and the [feature inventory](design/integrated-poc-features.md).

```bash
npm --prefix poc/wayfarer_ui run poc:build
python -m poc.wayfarer_poc --seed-demo --open
```

## Original 30-claim training/test result

The AI engineer home now includes a [guided maintenance demonstration](design/ai-maintenance-demo.md): seeded training reports, original-PDF/extraction comparison, versioned candidates, recorded or explicitly enabled live evaluation, and demo activation/rollback. The old engineering panels remain under **Advanced tools**.

The current connected demo uses the original 30 claims. The requested 20/10 split scored **20/20 training and 10/10 retrospective test** for exact calculated amounts. The existing pipeline already passed training, so its prompt was retained. See [measured results, limitations and reproduction](design/claim-split-evaluation.md). The 400 C-DEMO claims remain separate load-test fixtures.
