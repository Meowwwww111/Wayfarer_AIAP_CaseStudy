# Finance payment workflow

Implemented 19 November 2026. Open Finance → Payments. This local application records approvals and Accounting evidence; it does not transfer funds or send messages.

## Timing evidence

The supplied [meeting transcript](evidence/claim-processing-meeting.pdf), PDF page 6 at 07:27, starts timing from the end of the trip. Page 7 at 08:34 describes a one-week goal. Pages 7–8 distinguish money leaving Wayfarer from later bank clearance. Trusted data-pack `tour_assignments.csv:end_date` supplies each trip's end date. The payment account displays that sourced date, elapsed calendar days and the latest confirmed payment date. Missing trip dates remain unknown rather than being guessed. C-0905/C-0907 share tour AS-TWN-2608-A, ending 20 August 2026.

The two monthly payment dates and cutoffs are not known. Run slots 1 and 2 are manually dated; cutoffs use Singapore time. Trip end does not invent an Accounting transfer schedule.

## Reviewing a correction

1. Open the claim's payment review. Review the latest entitlement, earlier confirmed transfers/recoveries, pending instructions and proposed adjustment.
2. Finance personally approves the exact revision. An unpaid correction replaces a still-internal instruction. An already-issued instruction requires Accounting cancellation or outcome evidence before a conflicting replacement can proceed.
3. Confirmed paid S$1,000 and revised entitlement S$900 produces S$100 claim back; revised entitlement S$1,100 produces S$100 additional payout. Equal amounts produce no new money movement.
4. A shared tour alone is insufficient evidence of replacement. Existing document/family validation still governs which revision is current. Explicit corrected submissions retain earlier cash history.

## Preparing and reconciling a run

Choose approved instructions, a payment date, cutoff and monthly slot. Freeze the run, then issue separate Approved payments and Claim back workbooks. Each row identifies its instruction and approved revision. These are local reconciliation workbooks; compatibility with the client's Accounting import template remains unverified.

Record Accounting's actual import, in-progress, unknown, cancellation or transfer evidence against each instruction. Monetary confirmations require an amount, date, unique reference and explicit confirmation. Partial transfers and recoveries are supported. Late transfers remain recordable after cancellation. Reversals reference the original event and cannot exceed its remaining unreversed amount.

A spreadsheet export does not mean paid. Historical exported records without payment evidence enter LegacyUnconfirmed and need reconciliation. Old workbooks and confirmations remain preserved. Stale or settled run files are available only as historical artifacts labelled DO NOT IMPORT; prepare a current run for actionable amounts.

The Finance demo role records Accounting evidence manually. There is no Accounting API or automatic bank confirmation. No actual claim is automatically approved or marked paid by this rollout.

## Verification

Regression coverage includes unpaid replacement, top-ups, recoveries, partial and late transfers, reversals, duplicate evidence, concurrent approval, restart persistence, stale exports, legacy uncertainty and HTTP permissions. A disposable browser scenario approves a S$100 recovery, downloads its separate workbook and confirms recovery, ending at S$900 net paid. It also checks mobile overflow and browser errors.
