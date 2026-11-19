Run the browser checks from `poc/wayfarer_ui`:

```sh
npm ci
npx playwright install chromium
npm run build
npm run test:e2e
```

The checks use the built React application and the real loopback HTTP adapter.
Every test starts `fixture_server.py` on an available local port. That process
imports `trusted_pack_fixture()` through `build_batch()` and `PackAuthority`
into a fresh temporary FinanceHarness database. No user database, original
source archive, `.env` file, or provider is read. Approval and export checks
affect only this disposable fictional state.

Failure screenshots/traces, downloaded fixture workbooks, and the desktop/mobile
screenshots are written below ignored `poc/output/ui-checks`. API interception is
limited to tests of empty and failure states; normal review, approval, export,
and permission checks use the real API.

The nine checks also verify policy-blocked revisions, recovery after a committed
export loses its response, mobile overflow, dialog keyboard focus, and WCAG
2/2.1 A/AA with Axe. Accessibility scans cover the populated queue, source
evidence drawer, personal-consent modal, actual policy-blocked queue, and
financial-review warnings.
No accessibility rules or contrast checks are excluded.

The financial-review regression uses actual correction and validation requests:
one claim has a claimed/calculated difference and another has a zero-delta Ops
amendment. Both need attention while remaining eligible for a personal batch.
Approval clears their financial attention while preserving the server's
calculation reasons. All approvals operate only on the disposable fixture.

The separate connected Dossier application uses `npm run poc:build` and `npm run test:poc`. Its disposable fixture initializes 400 fictional claims and private local account setup; business flows exercise actual authenticated APIs, source comparison, flag lifecycle, reprocessing and recovery. Generated original PDFs cover in-pane rendering, independent comparison controls, reading-position restoration and explicit text fallback. No live provider calls or delivery-state mutations occur.
