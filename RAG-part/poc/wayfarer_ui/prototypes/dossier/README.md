# Dossier review prototype

Interactive design exploration with Finance officer and AI Engineer workspaces.
Finance uses a paginated inbox with 400 fictional claims, followed by source
documents and a personal decision. The engineer investigates reported errors
and views clearly labelled sample telemetry. All state is in memory; the
prototype does not call the harness, Gmail, Azure, a database or a financial API.

From the repository root, using the existing UI dependencies:

```bash
npm --prefix poc/wayfarer_ui run prototype:dossier:build
python3 -m http.server 8879 --bind 127.0.0.1 --directory poc/output/fo-designs-preview
```

Open `/dossier/` through the existing VS Code port forward. On a Remote SSH
workspace, the inherited VS Code browser helper can open the forwarded preview:

```bash
"$BROWSER" http://127.0.0.1:8879/dossier/
```

The build writes only the ignored `poc/output/fo-designs-preview/dossier/`
subdirectory, keeping the earlier design gallery. The prototype uses local
bundled fonts and scripts, with no CDN or provider requests. Its CSS fixes the
application to the viewport; only the document pane scrolls during ordinary
review. A smaller viewport reduces inbox page capacity automatically. Long
documents are illustrative, privacy-safe summaries rather than original PDFs.

Approval requires fresh personal consent for the displayed claim revision and
calculated amount. Return requires a reason. Either decision advances to the
next unreviewed member of the selected status queue in its chosen sort order,
then returns
to the inbox when that queue is complete. Refreshing discards all demo decisions.
Search locates the starting claim; it does not restrict subsequent review to a
single search result.

## Engineer feedback

The workspace menu uses demo identities, not production login or authorization.
Finance can use **Flag to Check** for a missed issue, an incorrect warning, an
incorrect extracted detail or another suspected AI error. Submission requires
a note and freezes the claim revision, original classification, selected source
summary and amounts. It neither approves/returns a claim nor changes the
calculation. One unresolved report is allowed per claim revision.

The engineer's launcher uses ten floating tiles, at most five per row, with
badges derived from outstanding work. Flags can move to review, then confirmed
or dismissed with a resolution note. A confirmed report can be queued once as
an evaluation candidate. Reports never automatically become ground truth,
change evaluation scores, retrain a model or alter Finance decisions. Activity
records the prototype actions. No email or external notification is sent.

Cost estimates, model runs and scored evaluations are explicitly sample records,
not provider billing or evidence of measured model accuracy. Evaluation
readouts use the fixed labelled sample cases; unreviewed dataset candidates and
new officer feedback remain outside that scored set. Engineer tables may scroll
inside their workspace; Finance keeps its document-only scroll layout.

This prototype is separate from the production entry point and does not replace
the harness approval, identity or document-access controls. Connecting this
layout to live claims requires the existing snapshot-based approval APIs and an
authorized sanitized-document viewer. Live engineer access also needs server-side
role permissions, a persistent feedback/audit store and measured telemetry.
