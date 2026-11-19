# Local Wayfarer workflow demonstration

This is an executable fictional-benchmark reference harness, added after the user authorized building the discussed workflow. It preserves the existing Person 1 package/contracts and both portable role ZIPs. It does not assert that a separate teammate application has been integrated or that the client's real operating environment is qualified.

## Inputs and processing

`data_guide.docx` describes 30 claims covering 29 claimed tours, 30 tour assignments, 150 HR records and 120 text PDFs. One corrected claim explicitly replaces an earlier claim. The guide explicitly labels the company, people, documents and values fictional. It also documents fictional passport values in manifest passenger tables; those tables are not needed for calculations and never enter returned projections.

The runtime reader opens tour assignments, HR, rates, policy and claim documents. It has no checked-answer read operation. It links by tour code and leader ID, takes days from the assignment's tour name, extracts only manifest header observations and hotel total phrases, and retains exact source/page citations. Boarding passes contribute document presence; ticket numbers are unnecessary. Text PDF extraction uses visitor stopping before manifest passenger rows, with bounded input and finite errors. This is a narrow pack adapter, not a general OCR/sanitization service or production raw-upload endpoint.

Code applies pack rules using Decimal arithmetic: region/status daily rates, scheduled outbound Singapore departures from 00:00 through 05:59, hotel guest totals of at least 31 excluding the leader, each extra once per tour, guide-specific Ops overrides flagged for review, and explicit corrected-claim supersession. Missing or conflicting material evidence produces NeedsInformation. ReviewReady is never an approval.

## Run and review

From the repository root:

```bash
python -m poc.wayfarer_workflow run --output-dir poc/output/my-demo
python -m poc.wayfarer_workflow serve --state poc/output/my-demo/workflow.sqlite --port 8765
```

The default input is `AI-Processing-part/wayfarer-person-1-ai-bundle-2026-11-17-v4.zip`; `--data-pack` also accepts the unpacked pack or raw pack ZIP. A run writes label-free `predictions.json` and `workflow.sqlite`. An existing predictions file is never overwritten; choose a new run directory for an intentional new extraction run. Generated runtime files are ignored by Git.

Open `http://127.0.0.1:8765`. Select a claim to inspect facts, line items, source excerpts and differences. The approval dialog lists all claim IDs, tours and amounts covered by approval. Enter a demo officer name and explicitly confirm review. This is labelled mock identity; no real Finance authentication is claimed.

Corrections recalculate the batch and change its fingerprint, leaving prior approval records immutable. The previous snapshot cannot export the changed batch. Approved spreadsheet exports use numeric amount cells and inline text cells, with a stored file digest and idempotent snapshot key. Repeating export returns the same verified artifact. The workbook is labelled fictional; the actual Accounting template, import and payment-release integration are still outside this demonstration.

The server binds to loopback only, checks local Host/Origin and a per-process mutation token, and serves no arbitrary files. It is a local demonstration server, not a production service. HTTP and JavaScript syntax checks do not constitute a visual browser inspection.

## Optional AI extraction

```bash
python -m poc.wayfarer_workflow run --extractor azure --allow-external --allow-unpriced --output-dir poc/output/my-ai-demo
```

This explicitly uses the existing configured Azure deployment and allowlisted `.env` settings without displaying or modifying credentials. It sends only prepared safe evidence sections, never checked answers, whole PDFs, passenger rows or the full HR export. The model proposes cited PDF observations; assignment joins, structural replacement links, approval and money rules remain code-owned. Every non-null model observation must resolve to an issued source section and pass normalization checks. Missing/invalid extraction blocks the claim, with no fallback to parser answers.

There is one request per claim, no automatic retries, a 30-second request timeout, a 1,800 output-token limit and a 50,000-character section limit. Counters include failed calls and service-reported input/output tokens. Dollar prices remain unverified, so spend is null; these flags explicitly permit that unpriced mode. The offline default reads no Azure configuration and sends no requests.

## Score frozen predictions

```bash
python -m eval.workflow --predictions poc/output/my-demo/predictions.json --data-pack AI-Processing-part/wayfarer-person-1-ai-bundle-2026-11-17-v4.zip --output eval/results/workflow/my-demo.json
```

Only this separate evaluator reads `checked_claims.csv`. Its expected `correct_sgd` values are compared to exact predicted cents. Missing predictions, blocked/failed extraction, invalid amounts and duplicate predictions remain wrong in the full expected denominator. The CLI exits 0 when the observed target is met, 1 when missed, and 2 on a bounded input/output error. Label-bearing reports are kept outside runtime artifacts. Input/code/source fingerprints identify each run.

The 30 records include related correction records; group by tour and shared evidence when allocating any future split. The supplied guide reveals several edge cases and examples, so current runs are exposed development benchmarks. A 99% record-level target on 30 records requires 30/30, but even that score does not establish general 99% reliability. Amount labels alone do not establish field extraction/citation truth, and human-corrected results must be reported separately from automated results. A fresh, sufficiently representative held-out set and agreed Finance acceptance criteria remain necessary for qualification.

Measured full-pack development runs:

| Variant | Exact checked amounts | Blocked claims | Provider calls |
| --- | --- | --- | --- |
| Final deterministic baseline | 30/30 | 0 | 0 |
| Initial live AI v1 | 26/30 | 4 | 30 |
| Revised live AI v2 | 28/30 | 2 | 30 |
| Final live AI v3 | 30/30 | 0 | 30 |

All scores precede human corrections and include the superseded zero-value claim. The final baseline and AI run use the same label-free source and code fingerprints. AI v3 requests the three core observations plus only those Ops fields whose amendment markers exist in the source; unamended Ops fields and replacement IDs are excluded from model authority. Earlier source-normalization fixes handle compact PAX/STD labels and vertically extracted amendment tables. The original failed runs are preserved.

The final AI run reports 25,436 input tokens and 5,576 output tokens. Development also included one single-claim qualification and four targeted diagnostic requests; these are not presented as full-pack accuracy runs. Total development usage was 95 actual requests, 74,389 input tokens and 27,784 output tokens, with no automatic retries. Dollar spend remains unknown. See [comparison](../eval/results/workflow/comparison.json), [complete provider ledger](../eval/results/workflow/provider-development-ledger.json) and [verification](../eval/results/workflow/verification.json). No production, payment or independent-holdout claim follows.

## Verification and ownership

```bash
python -m unittest discover -s eval/tests -q
```

The workflow package owns pack projections, deterministic rules, optional AI observations, local SQLite state and the review/export demonstration. `eval/workflow.py` owns amount labels and scoring independently. Regression tests cover prompt/data authority, passport-table exclusion, uncertain inputs, Ops/corrections, exact arithmetic, stale approvals, duplicate operations, XLSX output and local HTTP guards. Existing AI contracts and tests remain intact. The preexisting user-modified fixture evaluation report is preserved.
