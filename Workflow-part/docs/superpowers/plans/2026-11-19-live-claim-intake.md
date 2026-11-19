# Live claim intake integration

Authorized scope: receive the user's fixed ten fictional claims from the
configured Drive folder or dedicated email subjects, process during a live demo,
and hand the result to Finance for explicit approval. User confirmed one direct
folder/ZIP per claim or one email with subject `Wayfarer demo C-0902` and PDFs.

Implementation:

1. Reuse existing Desktop OAuth client and separately scoped refresh tokens.
   Poll read-only Google APIs with bounded HTTPX transports and safe status codes.
2. Create isolated financial session state; reuse existing local login accounts.
   Queue only actual arrivals, retaining real per-claim run IDs.
3. Load only four trusted reference files; normalize actual received PDF bytes.
   Exclude checked labels, original archived claim PDFs and previous predictions.
4. Persist discovery/version receipts, wait for complete packets, deduplicate
   cross-channel bytes, invoke Azure v3 once, then independently validate output.
   Save predictions before admission; retain uncertainty on interrupted sends.
5. Keep all Finance consent/revision/export checks, flags and auto-next behavior.
   Add concise intake health/scan controls to Engineer Runs; refresh Finance
   arrivals without clearing an open review or draft.
6. Verify real Google readiness and filtered empty discovery, offline connector
   contracts, durable integration and personal approvals, existing Python and
   browser regressions. Start the live worker on the forwarded demo port.

Constraints: fictional text PDFs only; fixed ten independent claims. No Google
writes, outbound email, automatic Finance approval, model-weight training or
claims of 99% future accuracy. Preserve original evaluation and Finance history.

Implementation guide: [live-claim-intake.md](../../../design/live-claim-intake.md).
