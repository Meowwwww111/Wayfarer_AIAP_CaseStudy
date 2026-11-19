# React Finance workspace

18 November 2026. The frontend in `poc/wayfarer_ui` uses the completed Finance
harness API. It is a local fictional-data demonstration, not a new payment system
or a production identity service. Existing claim/rule/approval authority remains
in Python. Neither rendering nor a model response can create Finance consent.

## Build and run

From the repository root with Node 22.13+ (verified here with Node 26.10.0):

```bash
npm --prefix poc/wayfarer_ui ci
npm --prefix poc/wayfarer_ui run build
python -m poc.wayfarer_workflow harness-serve --state poc/output/harness/harness.sqlite --port 8765
```

For a new harness state, follow `harness-init` in the root README. Existing state
is preserved; running a UI build does not reimport claims or call a provider.
Restart the Python server after rebuilding so it serves the new index and asset
hashes. The current server selects React when `dist/index.html` is available and
otherwise serves the legacy page.

Open `http://127.0.0.1:8765` on the workspace host. When using a separate laptop,
forward port 8765 through your existing development environment. The application
stays bound to loopback; this does not publish it to the internet.

## Development with hot refresh

Keep the Python harness running, then start Vite in a second terminal:

```bash
npm --prefix poc/wayfarer_ui run dev
```

Open the reported local Vite address, normally `http://127.0.0.1:5173`. The dev
bridge obtains the CSRF token from the local harness and proxies its API without
weakening the production server's Origin checks. Foreign browser origins remain
foreign and are rejected. If the backend uses another local port:

```bash
WAYFARER_UI_BACKEND_PORT=8766 npm --prefix poc/wayfarer_ui run dev
```

Only numeric local ports are accepted. Polling watches the small UI source tree
to avoid this shared host's exhausted native watcher limit. Vite does not load
`.env` files; private env/key/Git paths are denied by its development file server.
Do not copy Gmail or Azure credentials into frontend configuration.

## User experience

- Overview and Claims review use real run counts and calculated amounts. Search
  tour/guide/claim references, filter statuses, sort columns and select exact
  eligible revisions. Missing policy approval is visible as Policy blocked.
- Source drawers display facts, original citations, calculation lines, reference
  versions and marked officer corrections. A correction creates an unverified
  revision; validation remains an explicit server-owned operation.
- Review selected creates an immutable snapshot. The dialog displays exact
  membership, versions, references and totals. Personal consent starts unchecked;
  approval, return and rejection retain their server checks.
- Approved exports use the checked XLSX endpoint. Uncertain operations retain the
  original key in tab memory, scoped to the original actor, and require checking
  before retry/recovery. No financial or credential data enters browser storage.
- Switching profiles clears scope-sensitive data, selections and consent. The
  fixed identities remain explicitly labelled demo roles.
- Activity and reference views use the actual audit/version APIs. Advanced
  correction, reference and downstream-confirmation forms remain role-restricted.
- Keyboard dialogs trap focus and return it to a visible control. Layout adapts
  to mobile, with table scrolling contained inside the table. Reduced-motion
  preferences are respected. Dates use Asia/Singapore (SGT).

## Technology and delivery

React/TypeScript, Vite, Radix dialogs, Lucide and local variable fonts are pinned
in `package.json` and `package-lock.json`. CSS uses shared tokens and responsive
layouts. Production output is self-contained static HTML/CSS/JS/WOFF2/SVG; it has
no CDN, font, model or analytics request.

The harness serves only the built root and canonical allowlisted `/assets/`
files. Traversal, hidden files, source maps, source files and symlinks are denied.
Scripts, connections and fonts are same-origin. Inline CSS is allowed for Radix
scroll-lock behavior; inline JavaScript is not allowed in the React build.

## Verification

```bash
npm --prefix poc/wayfarer_ui run build
python -m unittest discover -s eval/tests -q
cd poc/wayfarer_ui
npx playwright install chromium
npm run test:e2e
```

The browser suite starts disposable loopback servers with generated fictional
fixtures. It does not use the user's working financial database, `.env`, original
claim files or provider accounts. It exercises actual API calls and validates
downloaded workbook membership. See `poc/wayfarer_ui/tests/README.md` for coverage
and the ignored screenshot/output paths.

The final workspace run passed the TypeScript/production build, all 427 Python
tests and all nine browser workflows. Axe found zero violations in the tested
queue, source drawer, personal-consent dialog, policy-blocked and financial-review
states, with no rule exclusions. This is automated coverage of those states, not
a general accessibility certification. Development CSRF/proxy/Origin checks and
a synthetic private-file denial also passed.

A separate read-only preview displayed all 30 existing fictional claims and ten
financial-review items, without creating any financial mutation or provider
request. Its screenshots are under `poc/output/ui-preview/`. Exact source hashes
and measured checks are in `eval/results/react-ui-verification.json`.

## Remaining boundaries

This UI does not add Gmail intake, automated batch/start orchestration, automatic
post-approval export, production authentication, real-data sanitization/storage
controls, Accounting import or payment execution. It preserves those existing
scope boundaries. Exposed fictional evaluation results do not establish 99%
accuracy or recall on unseen real claims. The application continues to block
unresolved material information rather than invent it.
