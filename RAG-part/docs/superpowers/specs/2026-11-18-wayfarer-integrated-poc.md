# Approved Wayfarer PoC

The user approved the Dossier design and all eleven suggestion categories on
18 November 2026. This authorizes implementation, verification, local setup and
opening the working application. No further design approval is required.

Build a persistent local PoC around the existing FinanceHarness. Finance remains
the only role that can make a personal financial decision. AI Engineers can
investigate feedback and run controlled comparisons; their work cannot approve
a claim, change a past approval or execute payment.

## Approved features

1. Resume queue, compare resubmissions, optionally flag and return atomically.
2. Document zoom/fit, per-field source links, document readiness indicators.
3. New → Investigating → Confirmed → Fixing → Verified flag lifecycle; dismissal,
   frozen reproduction context and searchable/root-cause grouping.
4. Measured usage/processing trends, version comparisons, fix verification.
5. Pending-first tiles, saved panel context, persisted drafts and safe retry.
6. Possible duplicates and stale-review protection.
7. Two-source comparison and per-document reading/zoom restoration.
8. Shadow evaluation and affected-claim reprocessing into candidates/new
   revisions, preserving financial approval and source authority.
9. Claim timeline and explicit approval/export handoff status.
10. Keyboard actions that open confirmation, density and text preferences.
11. Real local sign-in, server-owned role permissions and minimized diagnostics.

## Constraints

- Preserve approved soft off-white/charcoal Dossier styling, side gutters,
  expanded document-arrow hit areas, single-viewport Finance layout and visible
  decision controls. Only the document pane scrolls in ordinary Finance review.
- Use the existing pinned React/TypeScript/Vite/Radix/Lucide dependencies and
  Python SQLite/FinanceHarness; do not replace its monetary authority.
- Keep decimal amounts and server deltas as strings. Consent is never persisted.
- Store user context/drafts on the server, scoped to an authenticated actor;
  do not store claim content or credentials in browser storage.
- Flags retain original validation classification separately from financial
  workflow state. Confirmation alone is not verification or a gold label.
- Engineer access excludes monetary correction, Finance reference changes,
  financial approval and export authority. Role selection is not authentication.
- Local accounts use salted password hashes, hashed opaque sessions, expiry,
  revocation and a one-time protected bootstrap. No default privileged password.
- The new application is separate from the legacy demo HTTP adapter, with
  loopback/Host/Origin/CSRF guards and allowlisted built assets.
- Use a new ignored PoC database, never mutate the user's existing financial
  state, `.env`, original archive or provider accounts during verification.
- Source viewer renders authorized stored safe source passages and identifiers.
  Label projections accurately; do not pretend they are original/redacted PDFs.
- Local comparison/reprocessing jobs execute and persist measured results.
  Offline fixtures are identified as such; unavailable token/billing/provider
  measurements remain unavailable. No unapproved provider calls or training.
- Existing live-provider, real-client-data, Accounting/payment and enterprise
  SSO integrations remain explicit external boundaries, not simulated successes.

## Delivery

Provide a runnable authenticated Dossier PoC, setup commands, a feature-to-test
inventory for all eleven categories, API/permission documentation and measured
verification. Keep the previous prototype available for reference. Preserve all
pre-existing user changes and do not stage or publish unrelated data.
