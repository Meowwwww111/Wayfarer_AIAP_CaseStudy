# Reviewed claims export

User approved one combined XLSX from selected reviewed claims, informed by the data pack's checked_claims.csv. Use live saved approvals, never benchmark amounts. Claims sheet contains one row per selected claim (claim ID, tour code, claimed SGD, approved SGD); Totals contains the approved SGD total; Approvals maps each row to its run, revision, batch, digest, approver and approval time.

Selection supports individual rows and all matching eligible claims across pages, with a visible count and clear action. Returned/rejected/reconciled and unresolved exports cannot be included. Preserve selections across filtering; invalidate changed selections on refresh. Validate all selections atomically on the server; reject stale, unauthorized, duplicate or tampered sources without a partial download. Download does not approve claims, create payment instructions, or change workflow states.

Approaches: combined XLSX chosen by user; ZIP of individual workbooks rejected as less useful for reviewing a list. This is a consolidated report of existing approvals, not a certified Accounting import template.
