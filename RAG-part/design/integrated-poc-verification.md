# Integrated PoC verification — 18 November 2026

All eleven approved categories are implemented in the connected local
application. This verifies the local workflow and its authority boundaries;
it does not establish real-client model accuracy, provider billing, Accounting
import compatibility or payment completion.

| Check | Result |
| --- | --- |
| `python -m unittest discover -v` | 485 passed; 28.175 seconds |
| `npm --prefix poc/wayfarer_ui run test:poc` | 9 passed; 54.1 seconds |
| Strict TypeScript and Vite production build | Passed; final JS `index-CZNvcGRu.js` |
| Frozen prediction admission / forged monetary result rejection | Passed; no provider calls |
| Independent security and Finance authority review | Material findings resolved and regression tested |
| Independent UI accessibility/layout review | 83 states audited; two naming issues found and fixed; affected states rechecked successfully |
| Final delivery HTTP / build | HTTP 200; final assets served on loopback port 8880 |
| Setup delivery | Protected capability sent to VS Code browser helper; capability never printed |

The nine connected browser cases cover protected setup and a 400-claim queue;
personal consent and checked workbook download; held atomic Flag & return;
document zoom/scroll/comparison, theme and queue restoration; all ten engineer
panels and measured comparison; the full reproduced extraction-flag lifecycle;
Finance adoption of a source-bound candidate; lost-response operation recovery;
explicit labeled datasets with validation/holdout source separation; and bounded
document-position persistence during a long review session.

The broader independent audit used full WCAG 2/2.1 A/AA rule tags in light/dark
views, including setup/sign-in, Finance review/consent/preferences, all ten
engineer panels, flag states, job/dataset forms and responsive layouts. It found
an unnamed small-screen back button and engineer tile label mismatches. Both
were fixed; eight affected states and additional small-screen job views passed
rechecks. Automated checks are supplemented by layout inspection; this is not a
claim of comprehensive accessibility certification.

At initial delivery the new private database contained 400 fictional claims,
zero financial decisions and zero engineer jobs. The account setup capability
allows the user to create one Finance and one AI Engineer account without
default credentials. Database mode is 0600 and the export directory is 0700.
The application runs detached from the command session; its private PID/log
files are under `poc/output/application/`.

Verification used disposable account databases and fictional sources. No
provider calls, email changes, model training or payments were made. The user's
existing harness database, `.env` and source archives were preserved. The
delivery database was excluded from all automated test mutations.

Detailed runtime artifacts are ignored local files:

- `poc/output/poc-checks/python-results.json` and `python-final.log`
- `poc/output/poc-checks/browser-results.json`
- `poc/output/poc-checks/ui-audit/results.json` and recheck reports
- `poc/output/poc-checks/finance-queue.png`, Dossier theme and engineer screenshots

See [setup and workflow guide](integrated-poc.md),
[feature inventory](integrated-poc-features.md) and
[API contracts](integrated-poc-api.md).
