# Live claim demo

The live demo watches the configured Google Drive folder and a dedicated Gmail
search, downloads arriving fictional claim packets, minimizes source text, runs
the existing Azure sections v3 extractor, independently checks its citations and
calculates the entitlement using the Finance rules. Only then does a claim enter
Finance's queue. An officer personally approves the exact reviewed snapshot.

The application does not send email, mark messages read, modify source files or
approve claims automatically. The two Google connectors use read-only access.

## Start

From the repository root:

```bash
python -m poc.wayfarer_intake --check
npm --prefix poc/wayfarer_ui run poc:build
python -m poc.wayfarer_poc --live-intake --port 8880
```

Open http://127.0.0.1:8880/ through the workspace's forwarded port. Existing demo
usernames, passwords and display names are reused from the existing account
database. The worker checks about every 30 seconds; an engineer can request a scan
from **Runs → Live claim intake**. Finance's queue refreshes automatically and
keeps the claim currently being reviewed and its draft open.

The private financial state is `poc/output/live-demo/poc.sqlite`. Previous
evaluation records and Finance history remain in
`poc/output/application/poc.sqlite`. Nothing is seeded into the new live queue.
An empty queue means no complete arriving packets have yet been admitted.
The earlier review workspace has the ten preloaded test claims archived from
its review list, leaving the twenty training claims. Its original source records
and benchmark history remain stored. This archive is scoped to that earlier run;
it never hides the same claim IDs received through live Gmail or Drive intake.
`--accounts-state` can select an existing account store; `--state` selects a new
financial session database. Do not reuse an old populated evaluation database
for live intake. Reuse the same session database after a normal restart.

## Submit claims

Live intake accepts new claim IDs without a predefined list, for both Drive and
Gmail. Drive discovery retains the existing ID format: C- followed by four digits
(for example C-0901) in the folder/ZIP name. Email subjects are free-form, such as
claims-Rozario or Rozario-claims. Email identity is resolved from the subject,
attachment names, or claim PDF text. Conflicting IDs are rejected. When no ID is
present, a stable content-based tracking ID is assigned; repeated identical
packets do not create new claims. No checked answers are used by intake.

Suggested email subjects (examples, not a required list):

- `Claim Submission – Rozario`
- `Rozario – Travel Allowance`
- `Travel Claim – C-0903`
- `November Travel Claim – Rozario`
- `claims-Rozario`

Replace the name, month and optional claim ID with the submission's details.
Subject wording does not determine document completeness. If any of the four
required document types is absent, intake waits with `INCOMPLETE_DOCUMENT_SET`.

On restart, an existing live session moves to open membership while retaining
its arrivals and financial history. Packets rejected solely with
CLAIM_OUTSIDE_DEMO_SET before any provider attempt are retried automatically.
Expected and pending demo totals are unavailable in open intake; received counts
remain based on the actual arrival ledger.

- **Drive:** put one `C-0902.zip` directly into the configured demo folder,
  containing that claim's PDFs, or create a direct child folder `C-0902`
  containing its PDFs. Repeat for each claim. Do not upload the entire data pack.
- **Email:** send one message per claim, any subject (for example `claims-Rozario`), with its
  PDFs or one ZIP attached. Use the submitted claim’s ID. Send to the Gmail account
  authorized in `.env`; this worker does not send messages for you.
- Keep the provided document names: claim/allowance, manifest, rooming list and
  boarding passes. All four document types must arrive before an Azure send.
  Uploading a folder progressively is supported; an incomplete version waits.
- To prepare only the ten source packets locally, run
  `python -m poc.wayfarer_intake --prepare-upload-kit`. The ZIPs are written under
  `poc/output/demo-upload/`, with a content manifest. References and checked
  labels are excluded. This command does not upload anything.

The dedicated filter configured for this demo is:

```dotenv
GMAIL_INTAKE_QUERY='label:inbox has:attachment -in:spam -in:trash'
```

The worker reads inbox messages with attachments, regardless of subject wording.
Archived mail, spam and trash are excluded. A dedicated label or sender filter
can be configured instead; the worker still requires an explicitly scoped query. Drive uses its own refresh token and configured account and
folder, sharing the Gmail Desktop OAuth client unless separate Drive client
settings are present. Secrets remain in `.env`; they are absent from API status
responses. `GMAIL_ACCOUNT_EMAIL` optionally pins the authorized Gmail identity.
OAuth tokens in a Google app left in Testing can expire and need reauthorization
with the existing local helper.

## Review and recovery

**Finance:** open an arriving claim, compare the source passages and cited facts,
review differences, then approve or return. Approval and checked spreadsheet
export retain the existing exact snapshot and consent checks. “Flag to Check”
remains available. Source panes show the actual received PDFs, with extracted
text available for comparison. Originals are restricted to Finance and checked
against the admitted projection and content digest.

**Engineer:** Runs shows both source readiness, scan times, received packets,
processing, waiting, held and failed statuses. Finance sees the ordinary compact
review queue. Each independent arriving claim keeps its real financial run ID.

Duplicate delivery through either channel is linked to the first result without
another model call or revision. Changing an already admitted claim cannot
silently replace an officer's correction, approval or export; use a new isolated
demo session to rerun changed packets. Related claims are retained and validated together across email and Drive.
A cited instruction such as “Please use this claim instead of the one I sent”
can resolve a correction to exactly one received original with the same tour
and tour leader. Explicit predecessor IDs are supported too. Claim ID order
and arrival order do not establish which claim is the correction. The original
becomes `Superseded` with zero payable amount; the corrected claim uses the
ordinary Finance rules and still requires personal approval. A missing original,
multiple possible originals, conflicting identities or a replacement cycle
remains held for review.

Family membership, revisions, validation and policy context bind the approval
snapshot. An already exported original requires reconciliation before its
correction can be approved. Saved extraction results are reused when a missing
family member arrives; the system never borrows benchmark documents or checked
answers to fill missing evidence.

### Supported document layouts

The 30-claim reference pack was exercised through the same normalizer used by
both connectors: letters, email-style PDF printouts, memos, itemized tables,
short informal claims, Ops-amended rates/status/totals and corrected claims.
Flat PDFs and single ZIPs containing a claim folder are supported. Four document
types remain required; document identity and completeness are checked separately
from subject wording. A predecessor ID mentioned in replacement prose is treated
as a relationship, not a conflicting packet ID.

The offline format regression submits all 30 packets through each channel as
PDFs and ZIPs, in forward and reverse order, and compares with the label-free
full-pack calculation. It makes no provider calls and does not measure unseen
model accuracy. New tour IDs still require the trusted assignment, HR and policy
references needed for validation.

Discovery and download errors are retried on later scans. Saved predictions let
an interrupted admission resume without another Azure send. If a process dies
during a provider request before its result is saved, the outcome is explicitly
uncertain and no automatic resend occurs. Inspect the engineer status and use a
fresh demo session after checking that incident. No prior benchmark answers are
substituted for a failed request.

## Scope and measurement

Only the four trusted policy/rate/assignment/HR reference files are read from the
local reference pack. Claim PDFs must come from the actual submitted packet.
Received PDFs are retained in the private local database for Finance's document
viewer. Only minimized projections are sent to Azure; original bytes are kept
separate from model requests, source JSON, audits and engineer status responses.
Existing privacy filtering is tailored to these
fictional PDFs; this does not enable arbitrary confidential client documents.
Text PDFs with the existing parser's page and content limits are supported;
scans requiring OCR, Office files, Google-native files, nested ZIPs and unrelated
attachments are rejected or held. Names explicitly identifying another claim
are rejected before provider processing.

The worker uses bounded downloads, pagination, finite network timeouts, a durable
lease, exact source versions and persisted job checkpoints. These limits remain in place for open intake. Broader production intake and document formats require
separate work. Azure runs once per complete new claim with the existing token
limit and no model retries; USD costs remain unknown until reviewed pricing is
configured. The previous 20/10 benchmark remains a retrospective evaluation; a
live demo is evidence of integration, not proof of 99% future accuracy or recall.
