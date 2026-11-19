# Drive authorization for a local demo

This setup obtains a separate Drive refresh token using the Desktop OAuth client
already used for Gmail. It verifies the signed-in account and the selected
folder's metadata before saving the token in your private `.env`. Existing
`GMAIL_*` and Azure settings remain in place. The helper does not list folder
contents, download documents, or connect the claims intake worker.

## Before running

Run from the repository root with Python 3.11 or newer. Google Drive API is
already enabled and `ng_jingheng@aiap.sg` is already an OAuth test user for this
demo; these steps do not need to be repeated. The account must be able to open
the intended demo folder in Drive.

The helper reuses `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` from the selected
`.env` by default. These are Desktop OAuth client credentials, not the Gmail
refresh token. A separate client is optional: set both `DRIVE_CLIENT_ID` and
`DRIVE_CLIENT_SECRET` in the private `.env` to use it. Do not set only one.
If `DRIVE_SCOPES` is already present, its only scope must be
`https://www.googleapis.com/auth/drive.readonly`.

Google requires scopes to be declared in the OAuth app's consent configuration
as well as requested by the application. If needed, add
`https://www.googleapis.com/auth/drive.readonly` to the existing project's
Google Auth Platform **Data Access** configuration. Keep the existing Gmail
scope. See [Google's Drive scope guide](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).

Use the dedicated demo account with fictional material. The requested
`drive.readonly` permission can view and download all Drive files accessible to
that account. `DRIVE_FOLDER_ID` selects the intended folder; it does not restrict
the OAuth permission to that folder. See [Google's scope definitions](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).

## Linux with a browser on the same machine

Reuse `.venv-gmail` if it already exists. Otherwise create it, then install the
existing pinned setup dependencies:

```bash
python3 -m venv .venv-gmail
./.venv-gmail/bin/python -m pip install -r poc/requirements-gmail-setup.lock
chmod 600 .env
./.venv-gmail/bin/python -m poc.drive_authorize --env-file .env --folder-id 1gtAYokrHOJJC058JsdJrasIq9wr64CjL --account-email ng_jingheng@aiap.sg
```

Enter each command as one line. The helper opens the browser and listens for a
loopback callback on the machine running Python. If that machine is remote and
your browser is on your laptop, use the forwarded-port procedure below.

## Windows PowerShell on the laptop

Use a normal PowerShell terminal from your laptop's repository root. The private
`.env` must belong to your current Windows user. Reuse `.venv-gmail` if it exists,
or create it first:

```powershell
py -m venv .venv-gmail
.\.venv-gmail\Scripts\python.exe -m pip install -r poc\requirements-gmail-setup.lock
.\.venv-gmail\Scripts\python.exe -m poc.drive_authorize --env-file .env --folder-id 1gtAYokrHOJJC058JsdJrasIq9wr64CjL --account-email ng_jingheng@aiap.sg
```

The commands call Python directly; activating PowerShell scripts or changing
execution policy is unnecessary. The browser and Python run on the same laptop
in this procedure. This updates the laptop's `.env`, not a remote workspace's
`.env`.

## Remote Linux with a browser on the laptop

The browser callback must reach the Python process on the remote machine.
Configure forwarding before starting authorization:

1. In the editor's port-forwarding panel, forward remote TCP port `8767` to
   laptop `localhost:8767`, using a private local TCP tunnel. Keep the local
   port as `8767`. A public preview URL does not provide this loopback tunnel.
2. Alternatively, open a separate terminal on the laptop and keep this SSH
   connection running, replacing `user@remote-host` with your usual SSH target:

   ```bash
   ssh -N -L 127.0.0.1:8767:localhost:8767 user@remote-host
   ```

3. In the remote repository terminal, prepare `.venv-gmail` and permissions as
   in the Linux section, then run:

   ```bash
   ./.venv-gmail/bin/python -m poc.drive_authorize --env-file .env --folder-id 1gtAYokrHOJJC058JsdJrasIq9wr64CjL --account-email ng_jingheng@aiap.sg --port 8767 --no-browser
   ```

4. Open the Google consent URL printed in that terminal in your laptop browser.
   Sign in as `ng_jingheng@aiap.sg`, check the app identity and read-only Drive
   permission, and grant consent. Keep the terminal and tunnel open until the
   helper reports completion.

`--no-browser` requires an explicit nonzero `--port`; it cannot use a randomly
assigned port. The Google consent URL is intentionally printed only for this
manual browser flow. Treat it as transient authorization material: open it
yourself and do not paste it, the callback URL, or credentials into chat or logs.
The helper uses Google's [Desktop OAuth loopback flow](https://developers.google.com/identity/protocols/oauth2/native-app).

If the laptop reports that it cannot connect to `localhost:8767`, check the TCP
tunnel and its local port. If the helper times out, correct the forwarding and
run the command again to obtain a fresh consent URL. Do not reuse an old URL.

## What successful completion means

After browser consent, the helper exchanges the authorization code and performs
two metadata checks:

- Drive [`about.get`](https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get)
  returns `user.emailAddress`, which must match `--account-email`.
- Drive [`files.get`](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/get)
  must return readable metadata for `--folder-id`, with folder MIME type
  `application/vnd.google-apps.folder` and `trashed=false`. A shortcut to a folder
  does not meet this check; supply the target folder's own ID.

Only then does the helper atomically add or replace `DRIVE_REFRESH_TOKEN`,
`DRIVE_FOLDER_ID`, `DRIVE_ACCOUNT_EMAIL`, and `DRIVE_SCOPES` in the selected
`.env`. The token is not displayed. Existing Gmail and Azure entries are
preserved. A browser callback page alone is insufficient: check the terminal's
completion message to confirm token exchange, metadata verification, and save.

Denied consent, a wrong account, an inaccessible or trashed folder, a non-folder
ID, missing refresh token, unsafe file permissions, changed configuration, or a
failed save must leave the existing configuration intact. Check the terminal's
safe error message, correct the problem, and retry. Do not revoke the shared
OAuth app or replace the working Gmail refresh token as a routine retry step.

The helper waits up to 180 seconds for browser authorization. Token exchange
has a 30-second request timeout, and each Drive metadata request has a 30-second
request timeout. It uses a loopback listener, PKCE and offline access. Private
file handling follows the Gmail helper: owner-only POSIX permissions or Windows
ACLs, refusal of unsafe targets, and no separate `token.json`.

For an external OAuth app in **Testing**, this Drive refresh token expires after
seven days. Revocation and Google policy may also require authorization again.
See [Google's refresh-token expiration rules](https://developers.google.com/identity/protocols/oauth2#expiration).

## Verification limits

Workspace verification on 18 November 2026: the full Python suite ran 511 tests,
with 510 passing and the optional real-SDK test skipped in the main environment.
All 45 Gmail/Drive authorization tests passed in `.venv-gmail`, including that
real-SDK test with a synthetic HTTP 401 and token refresh. These checks made no
Google requests. The refresh transport was checked to ignore environment proxy
settings, disable redirects and use a 30-second timeout. CLI help and pinned
dependency consistency also passed. Live Drive sign-in has not been completed.

This document describes the setup procedure; it does not establish that live
Drive authorization has completed. Offline helper tests and pinned-dependency
checks must be reported separately from a real browser run. Native Windows
browser/ACL behavior and the laptop-to-remote tunnel require verification on the
machine where they are used. No live credentials need to be read or shared to
review the helper or run its offline tests.

A saved token and readable folder metadata do not establish permission to
process real client data or a functioning Drive-to-claims intake integration.
Document discovery, download, parsing, and intake remain separate work.
