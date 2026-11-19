# Gmail authorization for a local demo

This one-time setup obtains a Gmail refresh token for the Desktop OAuth client
already configured in Google Cloud. It requests only read-only Gmail access and
stores the token directly in the selected private `.env`. It does not read mail,
download attachments, send messages, or connect the claims intake worker.

## Before running

- Use the dedicated demo mailbox and add it as an OAuth test user.
- Enable Gmail API and create a **Desktop app** OAuth client.
- Set `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` in your laptop's `.env`.
- If `GMAIL_SCOPES` is present, use only
  `https://www.googleapis.com/auth/gmail.readonly`.
- Keep existing Azure settings in the same file. Do not paste values into chat.
- Use Python 3.11 or newer. Check with `py --version` in Windows PowerShell or
  `python3 --version` in Linux Bash.

## Run in Linux Bash

Use these commands when the terminal prompt is on Linux, including an SSH or
browser terminal opened from a Windows laptop. Windows `py` and `Scripts` paths
do not apply to that terminal.

```bash
python3 -m venv .venv-gmail
./.venv-gmail/bin/python -m pip install -r poc/requirements-gmail-setup.lock
chmod 600 .env
./.venv-gmail/bin/python poc/gmail_authorize.py --env-file .env
```

Enter each line separately, without adding trailing backslashes. The helper
binds its callback to the machine running Python. A browser on that same Linux
machine can complete it directly. If Python runs on a remote Linux host while
the browser runs on your Windows laptop, a suitable loopback tunnel is required;
the laptop's `127.0.0.1` does not automatically reach the remote workspace.

The current helper chooses a dynamic callback port and opens the configured
browser. A remote host without a connected browser needs an adapted fixed-port
tunnel flow, or the Windows-local setup below with its local `.env`.

## Run in Windows PowerShell

Use a normal, non-administrator Windows PowerShell terminal. Files owned by a
different account or the Administrators group are intentionally refused.

From your laptop's repository root, create a separate environment for this setup
tool so its dependencies do not change the main PoC environment:

```powershell
py -m venv .venv-gmail
.\.venv-gmail\Scripts\python.exe -m pip install -r poc\requirements-gmail-setup.lock
.\.venv-gmail\Scripts\python.exe poc\gmail_authorize.py --env-file .env
```

These commands invoke Python directly; activating PowerShell scripts or changing
the PowerShell execution policy is unnecessary.

The helper opens your normal browser. Sign in with the demo mailbox, check the
app identity and requested read-only permission, then grant consent. Return to
PowerShell and check its completion message. A browser callback message alone
does not establish that token exchange or file storage succeeded.

On success the helper adds or replaces `GMAIL_REFRESH_TOKEN` without displaying
it. Other `.env` contents remain unchanged. Missing tokens, denied consent,
changed configuration, and failed writes produce safe error codes instead of
silently claiming a connection. An existing token is retained on failure.

## Security and operating boundary

- Authorization uses Google's OAuth library, PKCE, a loopback listener and
  offline access. Browser waiting and token exchange have bounded timeouts.
- Windows file permissions restrict the `.env` and temporary output file to
  the current user; POSIX systems use owner-only permissions. The helper refuses
  unsafe file targets, and does not create a separate `token.json`.
- OAuth logs, authorization URLs, codes and tokens are excluded from the helper's
  normal output. No live credentials belong in Git or test fixtures.
- Initial Google consent is a setup action. External apps in **Testing** receive
  Gmail refresh tokens that expire after seven days. Revocation and other Google
  policies can also require authorization again; this is not permanent unattended
  production access.
- Read-only Gmail access covers the mailbox. A label filter is not an access
  boundary, so use a dedicated demo account containing fictional material.
- Saving a token does not establish real-client permission, sanitization, or a
  working email-to-claims integration. Those remain separate work.

## Verification limits

Offline tests cover credential handling, preservation, safe failures and mocked
OAuth callbacks. The dependency flow is checked without making OAuth or Gmail
calls. Native Windows browser and ACL behavior must be exercised on the laptop;
the coding workspace is Linux and cannot attest that Windows execution passed.

Workspace verification on 18 November 2026: 19 focused helper tests passed; the
current full suite passed all 418 tests. An isolated environment using the pinned
setup dependencies also passed real-SDK construction/PKCE/timeout contract checks
without opening a browser or making an OAuth request. No live `.env` was read or
changed during verification.

References: [Google's Gmail Python quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python),
[Desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app),
[refresh-token expiration](https://developers.google.com/identity/protocols/oauth2#expiration).
