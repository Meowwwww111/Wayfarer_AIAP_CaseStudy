# Quick demonstration sign-in

Add FO and Engineer buttons to the local sign-in page for credential-free demo
access. Reuse the existing active role accounts and persistent, revocable cookie
sessions. Leave the username/password form available.

- Add a trusted --demo-login startup flag, disabled by default. Advertise the
  shortcut only after both existing role accounts are active.
- POST demo-login with exactly one literal role, retaining server role mapping,
  Origin/CSRF checks and incoming-session rotation. Never send passwords to the
  browser or create/reset accounts as part of demo sign-in.
- Show two clear role buttons with shared pending/error handling and preserve
  ordinary sign-in when the flag is absent.
- Test both roles, reload/sign-out, disabled mode, error fallback and access
  boundaries. Build and enable the option on the existing two local demo
  servers, retaining the live-intake session on port 8880.
