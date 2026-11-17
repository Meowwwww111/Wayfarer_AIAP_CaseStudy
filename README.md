# Wayfarer Holidays — Person 1 AI processing POC

A runnable, **synthetic-only local AI interface** for Person 2's claim harness. It admits structured synthetic evidence, preserves exact identity/version/page/section/anchor, retrieves permitted policy passages, and produces strict **unverified candidates** with missing information and conflicts. Candidate schema, citation resolution and source support are checked in real code. The default extraction adapter is a labelled deterministic fixture parser; no actual model is called.

The Azure provider adapter is implemented and tested with offline HTTP responses. Live Azure extraction, real-client-data evaluation and joint Person 2 application integration remain unverified/incomplete. Finance retains personal approval; Person 2 owns authoritative policy/business validation, monetary calculations, state, audit and spreadsheet export. This component has no payment or approval capability.

## Run a synthetic claim

From the existing repository root:

```bash
cd /data/workspaces/jingheng/project-scoping-demo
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
| Azure adapter/transport and bounded local accounting | Implemented with offline HTTP tests; live authentication/model behavior, reviewed pricing and live evaluation pending |
| Joint contract approval and real Person 2 integration | Review-ready handoff; pending peer implementation/review |
| Real passport-safe upstream intake and real-client-data evaluation | Blocked; OPEN-004/005/006/010 plus approved policies/Finance truth |
| Finance validation, calculations, review/approval, audit/export | Person 2 workstream; not implemented here |

Only explicit labelled synthetic section text is supported. Raw PDFs, images, general document-layout parsing and OCR remain unsupported. Azure mode can propose facts from admitted synthetic prose; every non-null value must appear literally in its cited section. This proves literal/coordinate resolution, not semantic truth or completeness. Privacy regexes are synthetic tripwires, not sanitization. Async adapter code must cooperate with cancellation; it is trusted implementation code, not a sandbox. The component is stateless and has no durable financial operation cache, approval or retry side effects.

The nested `Sources/data-pack-20261117T121914Z-1-001.zip` remains unopened. Do not upload the complete reference bundle or real claims to a provider. Real-data evaluation remains a required later milestone: resolve client permission/location/provider/retention/passport handling, validate policy and Finance ground truth, and let Person 2 custody a grouped untouched final set outside coding-agent folders. Exposed development fixtures cannot serve as untouched holdout. Synthetic success does not complete P1-04, all of P1-06 or full POC/client acceptance.

## Azure integration update

The adapter uses the configured chat deployment (`AZURE_OPENAI_MODEL`, or `AZURE_OPENAI_DEPLOYMENT`), endpoint and key. It supports Azure v1 and an explicitly supplied HTTPS OpenAI-compatible v1 gateway; there is no automatic provider/model fallback. The embedding deployment is unused. Review [the Azure design and compatibility notes](design/azure-provider-integration.md).

These commands make **no live call**:

```bash
python -m poc.wayfarer_ai --mode azure --check-config
python -m eval.smoke_azure
python -m unittest discover -v
```

The updated local regression suite passes **118 tests**; evidence is in [the Azure test log](eval/results/azure-update-unittest-results.txt) and [offline HTTP smoke report](eval/results/azure-offline-smoke.json). The readiness check prints boolean presence/readiness only. The smoke uses a clearly labelled canned response through the real adapter's HTTP request/response code with `httpx.MockTransport`; it does not measure model extraction. The prose example is [azure-narrative.json](eval/fixtures/azure-narrative.json), schema1.1, one attempt, 1,200 completion tokens, default zero cost budget.

Once a live request is specifically authorized and a reviewed positive `WAYFARER_AZURE_TOKEN_PRICE_CEILING_PER_M` and `WAYFARER_AZURE_PRICING_REFERENCE` are configured, the operator can run:

```bash
python -m poc.wayfarer_ai --mode azure --allow-external \
  --input eval/fixtures/azure-narrative.json \
  --budget-usd <approved-budget> --max-output-tokens 1200
```

`<approved-budget>` is a placeholder, not an approved amount. The original no-provider-call instruction and unresolved pricing are why no live test is represented as completed. Zero course prices are never treated as free usage. A pre-send reservation bounds each attempt against the configured ceiling, including allowance for cache writes; reported provider tokens remain distinct from local estimates. It is a conservative configured reservation, not proof of invoice pricing or a verified tokenizer bound. Timeouts retain uncertainty and are not blindly replayed.

Fixture requests/candidates retain schema1.0. Azure uses the explicit schema1.1 projection with `mode=azure`, observed token counts when available, `reservedCostUsd` and `billingUnknown`; actual `modelCostUsd` stays null. The model supplies cited facts only. Code supplies identity, units, versions and review flags, then validates citations and literal support. Unknown/missing/conflicting facts remain unverified. There is no fallback to fixture results on model failure. Person 2 review of the schema extension and full harness integration remain pending.

## Project map and handoff

- [scope/person-1-traceability.md](scope/person-1-traceability.md): source evidence, canonical version reconciliation and requirement/task/test mapping.
- [scope/person-1-open-questions.md](scope/person-1-open-questions.md): existing OPEN decisions and safe interim behavior.
- [design/person-1-ai-boundary.md](design/person-1-ai-boundary.md): architecture, contract projection and limits.
- [design/person-1-implementation-plan.md](design/person-1-implementation-plan.md): brief implementation plan and constraints.
- [poc/person-1-checkpoint.md](poc/person-1-checkpoint.md): task status, exact changed-file inventory, verification evidence and next steps.
- `study-guide/`, `deck/`, `skill/llm-project-scoping/` and `Harness-part/` remain intact.

The reference ZIPs were already tracked in the starting repository; they were not changed, added again or committed by this work. `.gitignore` now excludes future bundles, credentials and caches. The implementation stage performed no deployment, publication, external message, provider call or Accounting connection. The later user request authorizes a Git branch/commit/push; its publication status is recorded in the checkpoint.
