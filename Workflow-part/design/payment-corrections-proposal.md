# Proposed correction and payment workflow

Status: implemented in the local Finance Payments workspace, 19 November 2026. See [operating guide](payment-workflow.md). The design below records the agreed behavior; no external transfers are executed by this app.

## Evidence and what is newly clarified

Original sources: `Harness-part/wayfarer-person-2-harness-bundle-2026-11-17-v4.zip`, prefix `Wayfarer-Person-2-Harness/`.

- Meeting transcript, physical PDF page 5, 05:43: payments go out “possibly twice a month.” The user's current clarification says usually twice monthly. Exact dates and cutoff times are not supplied.
- Transcript p. 6, 07:27 and p. 7, 08:34: timing starts from the end of the trip, with a stated one-week goal. The data-pack `tour_assignments.csv` provides `end_date`. This is independent of Accounting run dates and cutoffs.
- Transcript pp. 7–8, 09:00–10:00: the payment endpoint is money leaving Wayfarer; subsequent bank delays are excluded from that timing definition.
- Transcript p. 10, 12:49 and p. 12, 15:15–16:03: a shared-drive tracker and spreadsheet imports of approved amounts before payment runs; no Accounting API/integration was described.
- Transcript pp. 13–14, 18:00–18:26: Finance must personally approve every payment.
- Supplied policy FIN-07 v3, sections 7–9: flexible claim formats through email/shared drive, a corrected claim clearly replaces its predecessor, one claim entitlement per tour, missing support held, Finance records what was paid and why.
- Nested data pack `data-pack/data_guide.docx`, corrected-claims paragraph: the corrected claim is paid and its predecessor has a benchmark amount of zero. This defines replacement entitlement, not proof that an earlier transfer occurred or a mechanism for recovering cash.
- Current user clarification: an unpaid approved amount can be revised before transfer; an overpayment goes to a separate claim-back spreadsheet; an underpayment produces only the additional amount in the approved-payment spreadsheet.

Readable source copies: [meeting PDF](evidence/claim-processing-meeting.pdf), [supplied policy](evidence/client-allowance-policy.md).

Arithmetic clarification: the message says S$1,000 was paid and the correction is S$1,000, but then asks for S$100 additional payout. This proposal assumes the corrected total was intended to be S$1,100. If both amounts are S$1,000, no further payout or recovery is due.

## Recommendation

Separate three records: the latest approved entitlement, Accounting payment instructions, and actual money movements. Connect all original/corrected submissions to a single claim family for the same tour and claimant. A new submission is evidence for a revised entitlement, not an independent second entitlement.

An XLSX export or an Accounting import is not a completed payment. Preserve the original transfer history even when its source claim is superseded. The benchmark's zero for the predecessor means it is no longer payable as a separate claim; it must never erase a payment already made.

## Decisions when a correction arrives

Every new correction is validated and requires Finance approval of the revised entitlement before a new payment or recovery instruction becomes actionable. While review is pending, suspend affected unpaid instructions where cancellation is still possible. Unaffected claims may continue through their payment run.

| Actual situation | Action after Finance approves the revision | Approved-payment spreadsheet | Claim-back spreadsheet |
| --- | --- | --- | --- |
| S$1,000 approved but unpaid; corrected total S$900 | Cancel/supersede the old pending instruction and replace it | S$900, not a S$100 deduction | None |
| S$1,000 paid; corrected total S$900 | Keep the S$1,000 transfer record and create recovery due | None | S$100 to recover |
| S$1,000 paid; corrected total S$1,100 | Keep the original transfer and create an additional-payment instruction | S$100 top-up | None |
| S$1,000 paid; corrected total S$1,000 | Record the revision; no money movement required | None | None |
| S$600 paid; corrected total S$900 | Reconcile/cancel remaining old instructions, then pay the unpaid balance | S$300 | None |
| Transfer in progress or outcome unknown | Obtain Accounting confirmation/cancellation before releasing a conflicting instruction | Hold affected instruction | No assumed recovery |

If a workbook has only been prepared internally, regenerate its pending rows. If it has been sent or imported, require Accounting to acknowledge cancellation/replacement of the old instruction before releasing the replacement. If a bank transfer is already locked, wait for its confirmed outcome and then compute the adjustment. A downloaded file cannot be silently changed in Accounting.

## Amount calculation and duplicate prevention

For each family and currency:

- `E`: latest Finance-approved total entitlement.
- `P`: sum of confirmed successful outbound transfers, including earlier top-ups.
- `R`: sum of confirmed recovered cash or verified transfer reversals; recording a debt or sending a recovery request is not a recovery.
- `net paid = P - R`.
- `balance = E - net paid`.

Positive balance means money remains due to the claimant. Negative balance means an overpayment remains recoverable. Zero means settled.

Before creating another instruction, reconcile any already-live payment or recovery instructions against this balance. Reserve each pending amount once, with a unique instruction ID; prohibit repeat issuance on retry or repeated downloads. Never treat pending payments as cash already transferred. Never count an outstanding recovery request as recovered cash.

Examples: if S$1,000 is paid and a S$100 top-up is still pending, a further approved correction to S$1,150 replaces that pending top-up with S$150 once cancellation is confirmed; it does not add another S$150 alongside S$100. If S$100 was actually recovered from an earlier S$1,000 payment, net paid is S$900; a new approved entitlement of S$1,100 then requires S$200.

Do not automatically offset debts against unrelated tours or people. Such netting requires an explicit client policy.

## Two Accounting outputs

1. **Approved payments**: original unpaid balances and positive top-ups only. Every actionable row has an instruction ID, claim-family ID, latest approved revision, claimant/tour references, full approved entitlement, confirmed net paid, this instruction's payable amount, original/top-up type, approval reference, payment-run ID and workbook version.
2. **Claim-back register**: recoveries only, expressed as positive amounts. Every row identifies the original transfer(s), corrected approved entitlement, amount overpaid, amount already recovered, amount still outstanding, recovery instruction ID and recovery status.

Keep these as separate files/views, as requested. The actual client import template remains to be confirmed. If Accounting accepts only a few columns, produce a template-compatible import plus a detailed reconciliation register; do not invent import columns and call them compatible.

A current pending view can change after reapproval. Previously issued workbooks remain immutable audit artifacts and are clearly labelled superseded. Accounting receives an explicit cancel/replace notice or manifest identifying obsolete instruction IDs. Previously paid rows remain in history and do not reappear as new payable rows.

## Payment-run and Accounting workflow

- Configure two normal payment runs per month, with client-specified dates, cutoff times and timezone. Do not infer the 15th or month-end.
- Finance reviews revisions and approves the exact payable/recovery instruction amounts.
- Preparing a run freezes its instruction IDs and amounts, and produces versioned files.
- Accounting records import acceptance separately from transfer execution.
- Accounting confirms each transfer's amount, date, instruction ID and evidence/reference, through a manual screen or an uploaded confirmation spreadsheet. No API is needed for the initial version.
- Confirmations are per instruction, not just a blanket “batch paid” checkbox, so partial or failed runs are represented correctly. Reusing a transfer reference must not count the payment twice.
- Transfer-in-progress or uncertain outcomes stay blocked until reconciled. A late confirmation against a superseded instruction is still recorded as money that actually moved, and the balance is recalculated.
- A recovery is closed only when Accounting confirms the cash or reversal, not when the claim-back file is exported.

## Application changes proposed

The present application has immutable approvals, spreadsheet export, family reconciliation, stale-snapshot checks and manual downstream events. Its conservative export-related hold is useful but does not yet implement this payment adjustment workflow. `PAYMENT_RELEASE_CONFIRMED` currently records batch-level evidence; the new workflow needs per-instruction amounts and partial settlement.

Add:

- A claim-family settlement account linked to immutable entitlement revisions and approvals.
- Payment instructions with original/top-up type, reservation, run membership and cancellation acknowledgement.
- Recovery instructions and confirmed recovery events.
- An append-only settlement ledger, including transfer reversals and late confirmations.
- Versioned payment-run exports and idempotent Accounting confirmations.
- A reconciliation panel showing approved entitlement, paid to date, recovered to date, pending payment, pending recovery and remaining balance.

Show payment status separately from claim validation: “Approved—awaiting payment”, “Sent to Accounting”, “Transfer in progress”, “Part-paid”, “Paid”, “Additional payment due” and “Recovery due”. A case can have a paid original plus an outstanding adjustment, so one overloaded claim status is insufficient.

Retain the existing block for ambiguous replacement relationships. Once the predecessor is established, route the correction by settlement status rather than permanently blocking both claims or automatically treating the replacement's full entitlement as a new payment.

For C-0905/C-0907 specifically: if no transfer occurred, the approved pending payable is the corrected S$480 only. If S$540 actually transferred, create S$60 recovery after approval. If S$480 already transferred, no further payment is due. The fact that C-0905 originally claimed S$540 is not evidence that S$540 was paid.

## Acceptance checks for implementation

1. Unpaid corrections replace the old pending amount after reapproval; original export history remains intact.
2. Imported-but-unpaid corrections cannot release a replacement before Accounting confirms the old instruction was cancelled or replaced.
3. Paid S$1,000 -> entitlement S$900 creates exactly S$100 recovery and no new payment.
4. Paid S$1,000 -> entitlement S$1,100 creates exactly S$100 top-up.
5. Equal amounts create no monetary instruction.
6. Partial payments, partial recoveries, failed transfers and reversals use confirmed amounts.
7. Multiple successive corrections replace/cancel pending adjustments without duplicate payments or recoveries.
8. Late payment confirmation for an obsolete instruction recalculates the actual balance.
9. Repeated imports/confirmations/retries are idempotent.
10. Unknown transfer outcomes cannot be guessed; affected cases stay blocked.
11. Finance approval binds the exact revision and adjustment; stale approvals cannot authorize changed amounts.
12. Matching works across email/Drive and either receipt order without using benchmark answers.

## Remaining client details

Confirm the S$1,100 interpretation, actual payment dates/cutoffs, Accounting's two spreadsheet layouts, how Accounting will confirm/cancel transfers, and who authorizes/collects recoveries. These are bounded configuration and workflow decisions, not reasons to conflate export with payment or to hold every correction indefinitely.
