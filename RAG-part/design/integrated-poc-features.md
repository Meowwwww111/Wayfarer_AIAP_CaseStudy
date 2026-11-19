# Approved feature inventory

| Category | Implemented capability | Evidence |
| --- | --- | --- |
| 1. Finance continuity | Persistent queue/resume; revision history and changed fields; atomic flag-and-return; next claim after successful decision | `test_poc_review`, `test_poc_feedback`, connected browser acceptance |
| 2. Source tools | Original PDF pages by default; extracted-text option; zoom/fit, field/locator links, missing/unreadable/replaced states | `test_poc_originals`, authenticated manifest/file tests, connected viewer acceptance |
| 3. Feedback lifecycle | Six states, frozen reproduction, version checks, notes, category/root-cause/search, unlabeled evaluation candidate | `test_poc_feedback`, `test_poc_engineering` |
| 4. Measurement | Actual local timing/attempts/failures; frozen current/candidate comparisons; scoped fix verification; unavailable billing distinguished | `test_poc_engineering`, connected job acceptance |
| 5. Workspace continuity | Pending tile counts; saved panel context/preferences; private drafts; immutable receipts and original-key recovery | `test_poc_auth`, `test_poc_feedback`, interrupted export/restart tests, browser reload acceptance |
| 6. Review safeguards | Duplicate/replacement evidence, revision/context fingerprints, stale snapshot rejection and reconciliation holds | `test_poc_review`, existing harness authority/operations tests |
| 7. Source comparison | Two original-document panes; per-document digest-bound scroll/zoom restoration; gutters and wide arrow targets | Original PDF comparison, fallback, viewer/theme/layout acceptance |
| 8. Controlled changes | Actual isolated shadow jobs; staged reprocessing; Finance adoption and fresh approval; manual values preserved | `test_poc_engineering`, `test_poc_review` |
| 9. Handoff clarity | Scoped hash-chain timeline; personal approval; independently checked XLSX; explicit pending/exported states | `test_poc_review`, existing harness export/audit tests |
| 10. Accessibility and comfort | Gentle light/dark palettes; density/text settings; keyboard opens dialogs; one-viewport Finance layout | Connected browser/Axe/theme/layout acceptance |
| 11. Accounts and privacy | Genuine local password accounts, server roles, revocable sessions, private setup, same-origin/CSRF and minimized technical projections | `test_poc_auth`, `test_poc_http`, `test_poc_feedback`, `test_poc_engineering` |

Tests use disposable state and fictional sources. Verification results are
recorded after the final integrated checks; local fixtures do not measure real
model accuracy, billing, independent client acceptance or Accounting import.

## Measured functional verification

- `python -m unittest discover -v`: **485 passed**, 28.175 seconds.
- Connected application: **9 browser acceptance checks passed**, 54.1 seconds.
- Latest strict TypeScript and production Vite build passed.
- Frozen prediction import and forged-result rejection passed without provider calls.
- Accessibility/layout evidence is recorded in [the final verification report](integrated-poc-verification.md).

Functional browser cases cover protected setup/400-claim queue, personal approval and checked download, held Flag & return, source zoom/scroll/comparison and theme restoration, all ten engineer panels and actual comparison, full linked flag verification, candidate adoption, lost-response receipt recovery, frozen dataset/split checks, and bounded reading-position storage.
