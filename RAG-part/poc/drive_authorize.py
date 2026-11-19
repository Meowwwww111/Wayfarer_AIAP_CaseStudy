"""Authorize read-only Drive access and verify a claims folder before saving it.

Run on the browser's machine, or forward a fixed loopback port and explicitly
use --no-browser on a remote machine. No document contents are downloaded.
"""
from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from .gmail_authorize import (
    AuthorizationError, _client, _default_flow_factory, _quiet, _read_snapshot,
    _write_settings,
)

SCOPE = "https://www.googleapis.com/auth/drive.readonly"
_KEYS = {"DRIVE_CLIENT_ID", "DRIVE_CLIENT_SECRET", "DRIVE_REFRESH_TOKEN",
         "DRIVE_FOLDER_ID", "DRIVE_ACCOUNT_EMAIL", "DRIVE_SCOPES"}


def _default_drive_probe(credentials, folder_id):
    """Read only the account identity and the selected folder's metadata."""
    try:
        import requests
        from google.auth.transport.requests import AuthorizedSession, Request
    except ImportError:
        raise AuthorizationError("DEPENDENCIES_MISSING") from None
    with requests.Session() as refresh_session:
        refresh_session.trust_env = False
        auth_request = partial(Request(session=refresh_session), timeout=30, allow_redirects=False)
        session = AuthorizedSession(credentials, auth_request=auth_request, refresh_timeout=30)
        with session:
            return _probe_metadata(session, folder_id)


def _probe_metadata(session, folder_id):
    try:
        session.trust_env = False
        response = session.get("https://www.googleapis.com/drive/v3/about",
                               params={"fields": "user(emailAddress)"}, timeout=30,
                               allow_redirects=False)
        if response.status_code != 200:
            raise AuthorizationError("DRIVE_VERIFICATION_FAILED")
        email = response.json().get("user", {}).get("emailAddress")
        response = session.get("https://www.googleapis.com/drive/v3/files/" + folder_id,
                               params={"fields": "id,mimeType,trashed", "supportsAllDrives": "true"},
                               timeout=30, allow_redirects=False)
        if response.status_code in (403, 404):
            raise AuthorizationError("DRIVE_FOLDER_UNAVAILABLE")
        if response.status_code != 200:
            raise AuthorizationError("DRIVE_VERIFICATION_FAILED")
        return {"email": email, "folder": response.json()}
    except AuthorizationError:
        raise
    except Exception:
        raise AuthorizationError("DRIVE_VERIFICATION_FAILED") from None


def _validate_selection(folder_id, account_email, port, open_browser):
    if (not isinstance(folder_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", folder_id)
            or not isinstance(account_email, str)
            or not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}", account_email)
            or type(port) is not int or not 0 <= port <= 65535
            or type(open_browser) is not bool or (not open_browser and not port)):
        raise AuthorizationError("INVALID_DRIVE_CONFIGURATION")


def _announce_consent(flow, stream):
    original = flow.authorization_url

    def authorization_url(**options):
        url, state = original(**options)
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "accounts.google.com":
            raise AuthorizationError("AUTHORIZATION_FAILED")
        print("Open this Google consent URL in your laptop browser (keep it out of chat):", file=stream)
        print(url, file=stream, flush=True)
        return url, state

    flow.authorization_url = authorization_url


def authorize(env_file, *, folder_id, account_email, flow_factory=None,
              drive_probe=None, port=0, open_browser=True):
    """Save separate Drive settings only after consent and account/folder checks."""
    _validate_selection(folder_id, account_email, port, open_browser)
    path = Path(env_file).expanduser().absolute()
    output = sys.stdout
    with _quiet():
        snapshot = _read_snapshot(path, keys=_KEYS)
        values = snapshot.values
        if values.get("DRIVE_SCOPES") not in (None, "", SCOPE):
            raise AuthorizationError("READONLY_SCOPE_REQUIRED")
        explicit_client = any(values.get(key) for key in ("DRIVE_CLIENT_ID", "DRIVE_CLIENT_SECRET"))
        prefix = "DRIVE" if explicit_client else "GMAIL"
        config = _client({"GMAIL_CLIENT_ID": values.get(prefix + "_CLIENT_ID"),
                          "GMAIL_CLIENT_SECRET": values.get(prefix + "_CLIENT_SECRET")})
        try:
            factory = flow_factory if flow_factory is not None else _default_flow_factory
            flow = factory(config, scopes=[SCOPE], autogenerate_code_verifier=True)
            flow.oauth2session.trust_env = False
            if not open_browser:
                _announce_consent(flow, output)
            credentials = flow.run_local_server(
                host="127.0.0.1", bind_addr="127.0.0.1", port=port, open_browser=open_browser,
                authorization_prompt_message="", timeout_seconds=180,
                success_message="Authorization received. Return to the terminal for verification.",
                access_type="offline", prompt="consent", include_granted_scopes="false",
                login_hint=account_email)
        except AuthorizationError:
            raise
        except Exception:
            raise AuthorizationError("AUTHORIZATION_FAILED") from None
        if credentials.client_id != config["installed"]["client_id"]:
            raise AuthorizationError("OAUTH_CLIENT_MISMATCH")
        granted = credentials.granted_scopes
        if granted is not None:
            if isinstance(granted, str):
                granted = granted.split()
            if (not isinstance(granted, (list, tuple, set))
                    or any(not isinstance(scope, str) for scope in granted)
                    or set(granted) != {SCOPE}):
                raise AuthorizationError("UNEXPECTED_GRANTED_SCOPES")
        token = credentials.refresh_token
        if not token:
            raise AuthorizationError("REFRESH_TOKEN_NOT_ISSUED")
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_./~=+\-]{20,4096}", token):
            raise AuthorizationError("INVALID_REFRESH_TOKEN")
        try:
            probe = drive_probe if drive_probe is not None else _default_drive_probe
            metadata = probe(credentials, folder_id)
            email = metadata.get("email")
            if not isinstance(email, str) or email.casefold() != account_email.casefold():
                raise AuthorizationError("DRIVE_ACCOUNT_MISMATCH")
            folder = metadata.get("folder")
            if (not isinstance(folder, dict) or folder.get("id") != folder_id
                    or folder.get("mimeType") != "application/vnd.google-apps.folder"
                    or folder.get("trashed") is not False):
                raise AuthorizationError("DRIVE_FOLDER_UNAVAILABLE")
        except AuthorizationError:
            raise
        except Exception:
            raise AuthorizationError("DRIVE_VERIFICATION_FAILED") from None
        _write_settings(path, snapshot, {"DRIVE_REFRESH_TOKEN": token,
                                       "DRIVE_FOLDER_ID": folder_id,
                                       "DRIVE_ACCOUNT_EMAIL": account_email.casefold(),
                                       "DRIVE_SCOPES": SCOPE})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--folder-id", required=True)
    parser.add_argument("--account-email", required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true",
                        help="Show the consent URL; requires a fixed forwarded --port.")
    args = parser.parse_args(argv)
    print("Starting Drive consent; allow up to 180 seconds, then account/folder verification.")
    try:
        authorize(args.env_file, folder_id=args.folder_id, account_email=args.account_email,
                  port=args.port, open_browser=not args.no_browser)
    except KeyboardInterrupt:
        print("Drive authorization interrupted.", file=sys.stderr)
        return 130
    except AuthorizationError as error:
        print("Drive authorization stopped: " + str(error), file=sys.stderr)
        return 2
    except Exception:
        print("Drive authorization stopped: AUTHORIZATION_FAILED", file=sys.stderr)
        return 2
    print("Drive account and folder verified. Drive settings saved privately; no document contents downloaded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
