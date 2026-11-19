# Separate Google Drive authorization

The Gmail connection already works. The claims folder belongs to a different
Google account, already configured as an OAuth test user. Add a separate,
read-only Drive setup command that verifies the signed-in account and selected
folder before saving a Drive refresh token. It must preserve existing Gmail and
Azure settings, and must not download documents or start claims intake.

## Implementation choices

- Reuse the existing Desktop OAuth client unless a separate Drive client pair
  is explicitly configured. Save Drive credentials separately from Gmail.
- Reuse hardened environment-file handling rather than duplicating ACL and
  atomic-write code. Preserve Gmail's existing entry point and behavior.
- Support a local browser, or a fixed-port loopback tunnel with an explicit
  no-browser mode for this remote workspace.
- Work in the existing checkout: the session's Gmail helper and application
  are uncommitted work that must remain available and intact.

## Tasks

1. Add offline tests for separate Drive consent, correct account/folder checks,
   atomic preservation, unsafe inputs, permissions, and failures. Run the new
   test file before implementation and confirm the missing helper fails.
2. Add minimal reusable environment updates and `poc.drive_authorize`, including
   PKCE, bounded OAuth/HTTP waits, strict read-only scope, and safe diagnostics.
   Run both authorization test files and the existing Python suite.
3. Document exact local and tunneled remote commands and configuration. Review
   credential handling independently and verify CLI help without live OAuth.

## Verification and limits

Tests use synthetic temporary credentials and mocked Google boundaries. Review
must check wrong-account/folder failures, accidental credential output, scope
expansion, preservation of prior tokens and concurrent edits, and remote URL
handling. Live Drive consent still requires the user to complete Google sign-in;
the helper must not report authorization before API verification succeeds.

## Completion evidence

- Initial missing-helper test failed before implementation. The existing
  baseline passed all 485 tests.
- Added 26 Drive tests. The final main suite ran 511 tests: 510 passed and one
  optional real-SDK contract skipped. All 45 authorization tests, including that
  contract, passed with the existing pinned `.venv-gmail` dependencies.
- Independent review found no critical/important defects. Its refresh transport
  concern was reproduced with a synthetic 401 (environment inherited and
  redirects unspecified), then fixed with an explicit bounded private transport;
  the regression passed using the real SDK without network access.
- `git diff --check`, CLI help and pinned dependency consistency passed. No live
  `.env` was written and no live Drive consent was attempted by this change.
- Changes remain in the existing workspace alongside prior uncommitted work.
  The user must forward the loopback port and complete Google browser consent.
