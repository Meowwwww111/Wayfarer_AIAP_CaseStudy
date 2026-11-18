# First live development comparison

Reviewed against `comparison_latest.json`, batch `e0774bdf-8aad-4402-b24d-ae4af0ffd374`, and the development-only source pack. This is one observation per approach on 20 development claims. No reserved inputs or final-test labels were opened for this review.

## Result

Both approaches completed all 20 claims and matched the separate development amount key. Both recorded 19 claims ready for Finance review and one replaced submission. Neither approved payment. The fixed workflow was faster and used fewer model requests. A reporting inconsistency on the replaced claim affected both approaches and has been corrected separately from the original measurements.

| Measure | Fixed LLM workflow | Single agent |
| --- | ---: | ---: |
| Correct development payable amounts | 20/20 | 20/20 |
| Completed runs | 20/20 | 20/20 |
| Model request attempts | 20 | 182 |
| Mean request attempts per claim | 1.0 | 9.1 |
| Median processing time | 2.56 s | 17.13 s |
| 95th percentile processing time, linear interpolation | 3.86 s | 24.60 s |
| Longest claim | 3.92 s | 52.54 s |
| Total claim-processing time | 54.80 s | 386.94 s |
| Reported input tokens | 92,167 | 659,434 |
| Reported cached input tokens | 8,883 | 589,251 |
| Reported output tokens | 2,591 | 5,783 |
| Request attempts with unavailable usage | 0 | 1 |
| Complete-review human judgement | Not yet recorded | Not yet recorded |
| Verified dollar cost | Unknown | Unknown |

The run used the course deployment `gpt-6-luna`, reasoning effort `low`, a 12-request cap, 120 seconds per claim and 35 seconds per request. The shared document-reading stage took 0.53 seconds for the batch. Recorded model processing took 442.17 seconds in total. Human input preparation and output checking were not timed.

The agent's median processing time was about 6.7 times the workflow's. It used 9.1 times as many request attempts and about 7.15 times the reported input tokens. These are measurements of this run, not a general claim about agents.

## The two extra agent requests

- **C-0905:** all ten requests succeeded. The read-ID record includes `C-0907:claim` in addition to the four active documents, and there are five successful evidence reads. The agent inspected the corrected claim. This was an additional evidence read, not a failed calculation or provider retry. The workflow had already received the relevant replacement evidence through its fixed same-tour check.
- **C-0909:** the second request failed after 35.03 seconds with no HTTP status recorded. The next attempt was recorded as retry 1 and succeeded. There are nine successful tool events but ten model request attempts. The failed request's token usage is unavailable. The failure time is consistent with the configured 35-second timeout. It was not an entitlement-calculation error.

No tool request was rejected in the uploaded batch. All claims finished within their call and total-time limits. C-0917 used nine calls in this batch; the earlier two-claim trial's ten-call trace was not included in this upload.

## Evidence and flag checks

The reference-file hashes match the development references. All 160 document records across the 40 results match their local source-file hashes. The original report's code hashes match the delivered code used for that run, before this reporting correction.

For all 40 results, the claimed amount, tour identity, assigned leader/HR source, selected reference sources, scheduled outbound departure and first-hotel guest total match the development readers. For the 38 active reviews, calculated components, amount differences and flags also match. These are reproducible source-consistency checks using the same shared readers. They do not constitute independent proof that each PDF is authentic or that every document was interpreted correctly.

Both approaches recorded all four explicit Ops amendments across three claims:

| Claim | Required amendment(s) present in both approaches |
| --- | --- |
| C-0916 | Daily rate 60 to 75 |
| C-0917 | Freelancer to Staff |
| C-0927 | Daily rate 85 to 100; amended total 740 to 860 |

Both approaches also flagged these differences between supported entitlement and amount requested:

| Claim | Difference, entitlement minus requested |
| --- | ---: |
| C-0911 | +S$60 |
| C-0912 | +S$100 |
| C-0917 | −S$160 |
| C-0922 | −S$100 |
| C-0924 | −S$150 |

C-0917 uses the scheduled 23:55 departure and the hotel's 29 guests, giving no flight or group extra. Its actual 00:40 departure does not create entitlement. The Ops-amended Staff status produces the S$950 daily allowance. Both approaches handled this correctly.

C-0905 correctly links to C-0907 and has zero payable. C-0907 has S$480 payable. The old difference field in C-0905 was misleading, as explained below.

The uploaded JSON contains no match for the supplied pack's passport pattern. The model-facing manifest reader exports flight-header fields only. This check is limited to the known format and output; it does not establish universal PII detection or provider retention terms.

All 40 `payment_approved` fields remain false. All 40 `complete_review_pass` fields remain null. Boarding passes were checked for presence, not independently verified for traveller identity, dates and both legs. The first-hotel identity relies on the supplied pack's convention. A human evidence/flag/action check and actual checking-time trial remain outstanding.

## Reporting bug and correction

The first implementation merged a replacement result into the earlier ordinary calculation. It correctly changed C-0905 to zero payable, but the minimal replacement result did not clear the old `difference_sgd` or line items. Both approaches therefore showed zero payable alongside an old `-60.00` comparison and S$480 of ordinary tour components.

This was a shared reporting bug, not a model failure. It means the two original replaced-claim reviews should not be described as clean complete reviews despite having correct payable amounts and passing the automated provenance screen.

The correction explicitly clears the current difference and payable components on a replaced row, adds a replacement flag and retains the earlier calculation as history. The earlier S$60 is not an established recovery amount: the pack does not say whether S$540 was transferred. Accounting would need the transfer state before deciding whether to update a queue or recover money.

The supplied repair script creates a new report from unchanged sources, with no new model calls. It verifies that no payable amount or replacement link changes, and preserves all original model usage, timings and experiment identifiers. Its separate presentation-fix metadata avoids presenting a local correction as a new model experiment.

## Cost interpretation

The uploaded settings have no input/output prices or price source, so dollar cost remains unknown. The agent's failed request also has unknown usage. An exact invoice amount cannot be reconstructed from these records alone.

Reported caching differs substantially: about 9.6% of workflow input and 89.4% of agent input was cached. Reported uncached input was 83,284 tokens for the workflow and 70,183 for the agent, while the agent generated more output. Therefore, multiplying cost by the 9.1 request-count ratio would be wrong. With verified deployment prices, estimate known usage separately and keep the failed attempt's unknown charge explicit. No model rerun is needed merely to price saved known usage.

Every workflow ran before the agent for its claim in this single repeat. Provider caching and service conditions can affect timing and billing. The planned frozen repeated experiment alternates approach order across repeats; fresh local state does not imply an empty provider cache.

## What to recommend now

The fixed LLM workflow is the stronger model-backed option on the observed amounts, flags, source consistency and runtime. There is no demonstrated review-quality benefit from agent-selected checks in this run. The plain Python baseline already matched all 20 development amounts, so it also remains a candidate. Assess usefulness and human checking effort before recommending an LLM for the operational process.

The shared readers already resolve the known layouts; both approaches must inspect the same required roles. The agent mainly chooses check order, optional related reads and responses to feedback. This is a narrow orchestration experiment. It does not test recovery of new layouts that the shared reader rejects.

Keep the single agent as the comparison version. Complete the human checklist and timing trial, implement the morning queue/detail view, and then freeze the code and settings before the predeclared reserved-set evaluation. A second agent needs a demonstrated development problem and is not justified by the current evidence.
