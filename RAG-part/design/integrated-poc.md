# Connected Wayfarer PoC

This application connects the approved Dossier interface to the existing
FinanceHarness and persistent local accounts, claims, documents, feedback,
preferences and engineering jobs. It is a local proof of concept with fictional
sources. The earlier design gallery remains available separately.

## Current original-claim benchmark

The connected demo now defaults to the original **30 C-09xx claims** and shows
the user-selected **20 training / 10 retrospective test** evaluation. Measured
results are 20/20 and 10/10 exact amounts; see [results and limitations](claim-split-evaluation.md).
The 400 C-DEMO records described below are preserved load-test fixtures.

## Run

From the repository root:

```bash
npm --prefix poc/wayfarer_ui ci
npm --prefix poc/wayfarer_ui run poc:build
python -m poc.wayfarer_poc --open
```

The command above opens the already initialized demo database. For a fresh state, use the source-pack/frozen-prediction import below; `--seed-demo` intentionally creates the separate 400-claim load fixture.

The application binds to `127.0.0.1:8880`. In a remote VS Code workspace,
`--open` uses the configured remote browser helper to forward and open the local
address. The workspace server must remain running. The default private state is
`poc/output/application/poc.sqlite`; existing harness state is not migrated or
modified. `--seed-demo` admits 400 fictional source claims into an empty state
only, including missing evidence, differing amounts, duplicates, an explicit
replacement and an Ops amendment.

First use opens protected account setup. Choose separate usernames, display
names and passwords of at least twelve characters for Finance and AI Engineer.
There are no default passwords or public account registration. The single-use
setup capability expires after 24 hours and is stored in a mode-0600 sibling
`poc.sqlite.bootstrap-token` file until consumed. `--open` puts it in the URL
fragment, which is removed by the application; do not share that link or file.
Passwords and setup tokens belong in the local form, never in chat or Git.
Subsequent visits show sign-in. Sessions expire after twelve hours, persist
across server restarts, and are revoked at sign-out.

For a local demonstration, add `--demo-login` to the same startup command.
The sign-in page then offers **FO** and **Engineer** buttons that open the two
existing role accounts without entering credentials. Both active accounts must
already be configured. This option keeps the selected claim database and live
intake configuration; it does not change passwords or create financial actions.
Omit the flag to use only the username/password form.

## Existing AI outputs

The connected dashboard can admit the existing fictional data pack and frozen
provider outputs through the same independent source/policy/amount checks:

```bash
python -m poc.wayfarer_poc \
  --state poc/output/application/provider-review.sqlite \
  --data-pack /path/to/fictional-source-bundle.zip \
  --predictions /path/to/frozen/predictions.json \
  --port 8880 --open
```

Choose a separate empty database for a distinct source admission. Without
`--predictions`, this path uses the existing deterministic source parser. Frozen
outputs retain their extractor, source/code/configuration hashes and recorded
usage; import itself makes no provider calls. Admission rejects forged amounts,
unsupported citations, omitted duplicate family members and mismatched sources.
Provider execution remains in the existing explicitly enabled workflow CLI;
secrets stay in `.env` and never enter the React bundle.

## Finance review

The home page is a compact, paginated queue for 400 claims. Labels are **Ready to
review**, **Check differences**, **On hold**, and **Reviewed**. Queue filters,
search, sort, last claim, source position and display preferences are stored for
the signed-in account. Open a row or resume the last claim to enter Dossier.

Source arrows have wide click areas with gutters between arrows and the paper.
Only the source panes scroll in the ordinary review layout. Source panes and
side-by-side comparison default to the original PDFs, rendered locally with
independent zoom, fit and scroll positions. **Extracted text** opens the stored
passages for citation checks. Sources without original files are clearly labelled.
Originals are served only to Finance through current-revision document IDs and
checked hashes; their complete contents stay separate from model evidence.
The source-pack import attaches matching PDFs. Starting the existing default
workspace also restores originals from the matching bundled source archive;
`--original-data-pack /path/to/source-bundle.zip` selects another trusted archive.
This changes no claim revisions or decisions. Live intake stores only actual
arriving PDFs and retains them through recovery without another provider call.
Missing/unreadable/replaced source states are explicit. Revision history keeps
historical calculations and field changes; the timeline records scoped events.

Approval first prepares a frozen single-claim snapshot. The officer must check
personal consent for that exact revision, amount and reference set. Material
changes clear/reject stale approval. Approval then runs the existing independent
XLSX builder and validator. **Exported** means a checked workbook exists; it
never means Accounting imported it or paid it. An interrupted export uses its
original operation key for recovery instead of repeating approval.

Returning a held or unverified claim does not create a payable batch. **Flag to
Check** attaches a server-created snapshot separating original validation from
financial workflow state. Optional **Flag & return** commits both actions in one
transaction. Successful decisions move to the next pending claim; uncertain
exports remain available for outcome checking.

## AI Engineer

The separate account opens ten compact floating tiles in a five-column desktop
grid: Flags, Cost, Evaluations, Runs, Data quality, Datasets, Models, Policies,
Privacy and Activity. Counts represent actual pending records. Panels preserve
their context and expose measured/unavailable distinctions.

Flags follow **New → Investigating → Confirmed → Fixing → Verified**, with
Dismissed as an alternative. Confirmation, fixing, verification and dismissal
require notes; optimistic versions prevent overwriting another investigation.
Fixing pins a registered candidate configuration. Verification requires a
completed passing job tied to the flag's original source, context and candidate;
an unrelated passing benchmark cannot close it. The supplied automatic proof covers reproduced extraction mistakes only; policy, calculation, retrieval and interface reports remain open for appropriate evidence rather than accepting source consistency as proof of those fixes. Search/category/root-cause
filters and immutable reproduction context support investigation. Notes are
minimized, and general activity/technical panels omit free-text reports and full
source bodies. Basic note minimization is not comprehensive PII detection.

Engineering jobs actually execute bounded registered local runners and persist
their configuration/dataset/source hashes, results, attempts and elapsed time.
The default eight-case exposed development dataset and two controlled offline
configurations demonstrate before/after comparison; the baseline deliberately
omits large-group guest counts and the candidate copies trusted source facts.
These executions are not LLM accuracy measurements or client acceptance.
Unknown model tokens and provider billing remain unavailable.

Shadow evaluation does not write financial tables. Reprocessing stages
source-bound candidates; Finance alone can adopt one as a new revision. Adoption
preserves manual corrections, revalidates and invalidates affected old approval
snapshots. Existing exported approvals remain historical evidence and trigger a
reconciliation hold. There is no engineer money-edit or approval endpoint.

Frozen datasets require explicit expected labels and trusted source references.
Development, validation and holdout purposes are separate, with source overlap
rejected across splits. Confirmed feedback queues an **unlabeled candidate**;
it does not automatically become a gold answer or train a model. Explicit manual dataset registration labels only candidates with the same frozen source, revision and context, preserving the reviewed label provenance. Registered
fictional holdout data is still developer-authored and does not establish an
independent real-client test set.

## Boundaries

Local sign-in and server role enforcement are implemented; enterprise SSO,
internet deployment and organization account lifecycle are outside this local
PoC. The service accepts same-origin loopback requests, authenticates document
and workbook reads, bounds JSON, enforces CSRF and serves only built assets.
SQLite, setup capabilities and runtime artifacts are private ignored files.

Real confidential intake, comprehensive redaction/retention monitoring,
Accounting integration/payment confirmation, production model deployment and a
real independent acceptance dataset require their own approved services and
data. The UI does not simulate those outcomes. No provider calls, email changes,
payments or model training occur in the default connected demo.

## Verification

```bash
python -m unittest discover -v
npm --prefix poc/wayfarer_ui run poc:build
npm --prefix poc/wayfarer_ui run test:poc
```

Measured results are in [integrated-poc-verification.md](integrated-poc-verification.md).
The category/test inventory is in [integrated-poc-features.md](integrated-poc-features.md).
API schemas and ownership are in [integrated-poc-api.md](integrated-poc-api.md).
Disposable browser acceptance artifacts are stored under
`poc/output/poc-checks/`; they never use the delivery database.
