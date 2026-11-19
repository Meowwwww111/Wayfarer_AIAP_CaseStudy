# React Finance workspace implementation

The user requests a professional, modern React interface for the completed
Wayfarer Finance harness. Reuse the server's actual roles, claims, revisions,
snapshots, approvals, exports and audit records. Preserve existing workspace
changes, reference bundles, credential files, financial state and historical
evaluation outputs. The linked Codex thread is not available through a thread
reader; the completed local harness and its handoff are the integration source.

## Design and technical choices

Use React with TypeScript and Vite, Radix dialogs for keyboard/focus management,
Lucide icons, locally bundled Inter/Manrope, and responsive custom CSS. Build
plain HTML/CSS/JS assets and serve them from the existing loopback Python server.
The visual direction is dark pine navigation, warm neutral canvas, a clear type
hierarchy, compact financial data, source evidence drawers and restrained motion.
Respect reduced-motion preferences, visible keyboard focus and narrow screens.

Keep calls same-origin with the existing CSRF header and HttpOnly demo session.
No business validation or entitlement moves to the browser. Every approval must
still require explicit human confirmation of the exact server-owned snapshot.
No persisted browser copies of documents, credentials, consent or financial data.
No model/provider calls, Gmail access, live Accounting integration or deployment.

The current manual intake/start and post-approval export orchestration are not
made automatic by a UI redesign. Demo identity and fictional data stay visible.
No invented trends, confidence, prices, production accuracy or operational status.

## Work

- [x] Add pinned frontend dependencies, entry point and build configuration.
- [x] Build real typed API integration, role/session handling and claim workspace.
- [x] Build evidence details, exact batch review, explicit decisions and exports.
- [x] Build actual activity/reference views, safe errors and responsive styling.
- [x] Serve built assets safely from the harness, with a tested legacy fallback.
- [x] Verify TypeScript/build and the full Python regression suite.
- [x] Run browser flows against isolated fictional state, inspect desktop/mobile
  screenshots and console, and fix observed issues.
- [x] Document setup, preview and remaining real-data/integration boundaries.

## Acceptance

The default built UI loads actual harness data. Switching demo identities clears
scope-sensitive state. Search/filter/selection and evidence details work. Approval
cannot occur without explicit consent and current exact versions. Export uses
the existing checked server path. Stale responses, empty/error/loading states and
unresolved operations are visible. No user harness state is approved or changed
by browser verification; tests use a separate temporary fixture database.
