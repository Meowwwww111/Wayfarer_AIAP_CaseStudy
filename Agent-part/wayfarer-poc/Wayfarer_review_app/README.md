# Wayfarer morning queue and claim-detail viewer

This is the next step after the working Python baseline and live workflow/agent comparison. It opens saved results, shows each claim's calculation and flags, and lets the reviewer inspect permitted evidence. It makes no model requests and provides no payment-approval action.

## Open in Coder

Download `Wayfarer_review_app.zip` into your existing `wayfarer-poc` folder, alongside `development`, `outputs` and `Wayfarer_llm_comparison`. Keep your existing virtual environment active:

```bash
python -m zipfile -e Wayfarer_review_app.zip .
python Wayfarer_review_app/serve_reviews.py
```

No new dependencies should be needed: the viewer uses Python's standard library, PyMuPDF and the shared readers already installed. It does not read `.env` or need model access.

Expected output starts with:

```text
Wayfarer review queue: http://127.0.0.1:15500
```

Leave that terminal running. In Coder, open the **Ports** tab, add or find port **15500**, and choose **Open in Browser**. If the terminal offers an Open Browser notification, you can use that instead. If Ports is hidden, use VS Code's command palette to search for **Ports: Focus on Ports View**. If port 15500 is busy, run the viewer with `--port 15501` and open that port.

The server binds to localhost by default. If your Coder forwarding setup specifically requires a different bind address, pass `--host 0.0.0.0`. Stop the viewer with **Ctrl+C**.

## Which saved results it opens

The default is the latest comparison in `outputs`. If there is a repaired copy whose recorded source hash matches that latest report, the viewer prefers the repaired copy. It will not silently select a repaired copy from an older experiment when a new latest report exists. If no comparison is present, it can open the saved Python baseline.

You can choose an exact report:

```bash
python Wayfarer_review_app/serve_reviews.py --results outputs/comparison_latest_review_fixed.json
```

If you downloaded the corrected report with the batch ID in its filename, use its actual path after `--results`. Choose the full JSON report, not the JSONL log with one claim per line.

The default source folder is `development/data-pack`. To select another authorised input copy, pass `--data PATH/data-pack`. The viewer reads only the records and documents named in the selected report. It does not open answer keys or run the reserved test set.

## What to inspect first

The queue opens the single-agent version when available, with flagged claims first. The Version selector also lets you inspect the fixed workflow from the same saved run. Each version contains 20 claims, rather than showing both versions as 40 independent claims. Repeats have their own selector when present.

1. **C-0917:** confirm S$1,110 requested and S$950 proposed. Check the Ops status amendment. Open Flight to see scheduled 23:55, and Hotel total to see 29 guests. Open Boarding passes and inspect both journeys manually.
2. **C-0905:** confirm Replaced and zero proposed on this submission. Open C-0907 through the correction link and confirm S$480 proposed. The earlier S$60 comparison is historical; it does not establish an actual recovery amount.
3. **C-0927:** inspect both Ops amendments, including the explicit amended total.
4. **C-0911:** check that exactly midnight qualifies for the flight extra.
5. **C-0912:** check the eligible large-group extra that the claimant omitted.
6. **C-0901:** use this as a routine example.

Search by leader name, claim ID or tour. Use the filter to focus on attention items or replaced submissions. Click a source tab to open its permitted preview, then **View larger** to inspect it at a readable size.

## Daily allowance explanation

Under **Allowance calculation**, the viewer now opens **Why [days] days at [rate] per day?** It explains the official tour name and its D figure, the rate region selected by the tour-code prefix, the HR/applied status, any explicit Ops status/rate amendment, and the day-count multiplication. The existing line items then show the daily allowance and extras separately.

For C-0917, the official name is **Italy Highlights 10D8N**. Its 10D gives 10 tour days. EU selects Europe, and the explicit Ops amendment selects Staff. The applied Europe Staff rate is S$95 per day from **Rates!B8**, giving **10 × S$95 = S$950** daily allowance. The original HR Freelancer rate cell C8 is not presented as the applied rate.

The explanation has buttons for **Tour record**, **HR record**, **Rate sheet** and **Policy §4**. These show only the active claim's relevant fields from unchanged reference files, including the official tour dates for manual boarding-pass checks. They do not expose complete HR exports or raw spreadsheets. A rate explicitly amended by Ops has an **Ops rate note** button that opens the submitted claim instead of attributing that value to the master sheet.

The explanation is generated deterministically from saved findings and the matching official tour record. No model request or new entitlement calculation is made. Changed/unavailable references remain blocked and visibly require source checking.

## Evidence boundaries

The app independently recognises each source's role and verifies its hash before previewing it. A saved label alone cannot turn a manifest into a claim document. A document must be inside the active claim folder and already registered in the saved report. Arbitrary file paths, other claim folders, directory browsing and raw PDF downloads are not exposed.

- **Flight:** shows typed permitted flight details and a raster image of the specific scheduled-departure field. It does not display the passenger table or the full manifest.
- **Hotel total:** shows the printed total row only. The guest table is not displayed.
- **Claim:** shows a raster preview of the recognised submitted claim, for checking the requested amount and Ops annotations.
- **Boarding passes:** shows raster previews for manual inspection. The calculation pipeline checked presence only; the reviewer must inspect identity, dates and both journeys.

These are PNG images, not PDFs with hidden recoverable text layers. Source recognition and sensitive-content screening remain limited to the supplied development formats and known passport pattern; they are not universal document-authenticity or PII checks. Claim and boarding-pass previews can contain the permitted names and travel details needed for review.

If a source or reference changes, **Refresh files** marks the affected saved review as needing a fresh review and blocks current source previews. The saved amount remains visible as history, with a rerun warning. Refreshing does not recalculate the entitlement. Rerun the appropriate processing command against the changed inputs, then refresh the viewer. Missing local sources are also identified and previews are disabled. There is no automatic file watcher in this version.

## Human review and timing

**Export checking sheet** downloads a CSV for all claims in the selected version and repeat. It contains blank fields for source correctness, required flags, handling of missing/conflicting evidence, usefulness of the next action, complete-review judgement, review seconds and notes. It does not pre-mark any claim as passed.

The viewer does not import that worksheet or turn it into Finance approval. Keep it with the evaluation evidence. `complete_review_pass` remains unknown in the saved report until your independent assessment is recorded through the evaluation process.

Use `HUMAN_REVIEW.md` for the short timed trial and the checks to complete before freezing. Do not treat faster software runtime as proof of faster payment: the sample has no complete payment timeline.

## Verification completed

- Fourteen automated checks passed for source scope, role recognition, prohibited content, changed files/references, saved-report selection, missing files, reference scope and correct applied-rate selection.
- All 80 evidence previews for the 20 agent development claims were generated successfully from the recorded source files. This includes 20 flight fields, 20 hotel totals, 20 claims and 20 boarding-pass documents.
- The HTML, review API and permitted manifest-preview route passed an in-process HTTP check.
- JavaScript syntax and DOM interaction checks passed for queue counts, the daily-allowance explanation, tour/HR/rate/policy references, Ops-rate routing, evidence tabs, enlarged previews, correction navigation, version switching and the 20-row checking-sheet export.
- Seventy-four reference previews passed on the 19 active agent development claims. The two explicit Ops-rate overrides correctly route to claim notes instead of a normal-rate preview.

An actual headless browser could not launch in the build environment. DOM checks do not verify visual layout; the first visual check is opening the app in your Coder browser. No screenshot or browser-rendering result is claimed.

Run the included Python checks if needed:

```bash
cd Wayfarer_review_app
python -m unittest discover -s tests -v
cd ..
```

## Files and scope

`serve_reviews.py` serves the local app. `review_data.py` projects saved results, checks source versions and builds permitted raster previews. `index.html` contains the interface. The shared source readers remain in `Wayfarer_llm_comparison` or, as a fallback, `Wayfarer_baseline`.

This addition changes neither model behaviour nor entitlement calculations. It does not require rerunning the live model comparison. No input PDFs, answer key, saved run, credentials or extra JavaScript framework is included in the ZIP.

Suggested commit message:

```text
[feat] Add saved claim-review queue and scoped evidence previews
```

After the human review and timing trial, the remaining technical milestone is the frozen final-evaluation runner. Keep the reserved claims closed until that freeze. The Word scope, presentation and reusable scoping skill remain separate hand-in items.
