# AI engineer maintenance demo

The engineer home is a guided **Flags → Improve → Evaluate → Releases** workspace over the existing twenty training claims. Its state is isolated from Finance claims and the shared live intake. The ten previous panels remain under **Advanced tools**.

On desktop, Maintenance fits in one screen. The document and field comparison panels scroll independently; investigation notes, optional instructions, evaluation setup, measurement provenance and activity history open on demand. Smaller or unusually short windows retain a scrollable layout so controls stay reachable.

Both Finance and Maintenance document viewers support **50–300% zoom**, **Fit to width**, **Reset view**, and a **Hand tool**. Drag an original document with the left mouse button to pan horizontally or vertically. Touch and trackpad scrolling remain native. Turn Hand off to select extracted text. Reading positions and zoom are retained independently for each document, including Finance's comparison pane.

## Run

From `RAG-part`:

```bash
npm --prefix poc/wayfarer_ui run poc:build
python -m poc.wayfarer_poc --demo-login --port 8880
```

Use existing accounts or protected first-time setup. Quick demo sign-in reuses configured accounts; it does not create default passwords.

For genuine new Azure evaluations, explicitly enable the maintenance executor:

```bash
python -m poc.wayfarer_poc --demo-login --maintenance-live --port 8880
```

The host reads its existing private Azure configuration from `.env`. Enabling the executor makes no provider calls. **Run live evaluation** deliberately sends the twenty source-only training cases. The ten retrospective test cases are never part of this executor.

## Presentation path

1. Open the engineer workspace and **Seed 3 demo reports**. The reports are presentation feedback grounded in retained historical failures, visibly labeled seeded.
2. Open C-0911, inspect the original manifest and the missed departure, and start the investigation. The PDF and text views use the frozen training source rather than the current Finance revision.
3. Continue to **Improve**. Publish the prepared v3 version with a change note. Additional extraction instructions create a version that requires live evaluation; they cannot use unrelated recorded results.
4. In **Evaluate**, run a **Recorded replay** for a deterministic presentation, or choose **Live evaluation** when enabled. Each has a distinct measurement label. Inspect all twenty case outcomes and compare source, historical extraction, candidate extraction and reviewed reference.
5. In **Releases**, activate a passing evaluation for the demo. Rollback restores the previous demo version. Reset clears the seeded reports and restores the initial demo release while retaining candidate/evaluation history; seed the reports again for another presentation.

Activation selects the evaluated result used by demo case inspection. It does not deploy infrastructure, switch shared live intake, alter Finance approvals or reprocess historical financial claims.

## Evidence and metrics

The bundled historical v1 outputs score **17/20 exact amounts**. The retained v3 training recording scores **20/20**. These are historical executions, not a promise about a fresh live run. New failures, abstentions and regressions are displayed as returned.

Field references were reviewed against the fictional source passages independently of candidate outputs. They contain **64 positive facts** and **56 explicitly absent fields** across six fields per claim. Reference provenance is developer review of fictional evidence, not independent client acceptance.

Positive fact precision is correct emitted facts divided by all emitted facts; recall is correct positive facts divided by all positive references. Reviewed nulls are tracked separately. Historical v1 has precision **54/54** and recall **54/64**; recorded v3 has precision and recall **64/64**. Undefined ratios remain unavailable.

The demo activation gate requires completed execution, at least 99% exact amount accuracy, at least 99% field precision and recall, no failed/duplicate/extra cases, and matching candidate/source/reference/scorer identities. With twenty claims, meeting 99% amount accuracy requires 20/20. These are observed training checks, not a claim of 99% performance on unseen data.

Retained v3 usage is **20 historical requests**, **16,906 input tokens**, **4,115 output tokens**, and **65.684 seconds** for the original inference loop. Replaying them makes **zero new requests**. Historical v1 training-only token/timing allocations are unavailable; the original thirty-case totals are not relabeled as twenty-case measurements. Dollar billing remains unavailable. Live runs retain their own usage and wall-clock scope.

Optional host flags `--maintenance-input-price`, `--maintenance-output-price` and `--maintenance-pricing-reference` configure reviewed USD-per-million token rates and their source/date. Supply all three together. Each evaluation freezes these rates and computes an explicitly labeled token-price estimate only when both token counts are known. No default rates are invented, and an estimate is never presented as provider billing.

## Persistence and recovery

Demo reports, candidates, evaluations and release generations live in dedicated maintenance tables alongside the application database. Every command uses the existing operation-key receipt mechanism. Repeating a completed request or reopening its receipt cannot re-execute a provider run.

Live jobs run outside long database transactions and record each intended send before invoking the extractor. Completed observations and usage are retained. Interrupted sends become uncertain; restarting the service never automatically resends them. A changed effective prompt, pipeline code or scorer invalidates the corresponding evaluation/activation rather than silently changing its identity.

The original PDFs come from the trusted fictional source archive and are verified against their pinned content digests. Other claims, including the ten test cases, and arbitrary local paths are rejected by the maintenance document interface.
