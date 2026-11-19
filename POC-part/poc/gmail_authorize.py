"""Authorize a laptop's read-only Gmail demo and privately update its .env.

No mailbox data is fetched. Optional setup dependencies are imported only when
authorization is requested. Run this on the laptop with its system browser.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from io import StringIO
import logging
import ntpath
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import warnings

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
MAX_ENV_BYTES = 1_048_576
_KEYS = {"GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN", "GMAIL_SCOPES"}
_CODES = {
    "UNSAFE_ENV_FILE", "ENV_PERMISSIONS_TOO_BROAD", "ENV_TOO_LARGE", "INVALID_ENV",
    "DUPLICATE_GMAIL_SETTING", "MISSING_OAUTH_CLIENT", "INVALID_OAUTH_CLIENT",
    "READONLY_SCOPE_REQUIRED", "DEPENDENCIES_MISSING", "AUTHORIZATION_FAILED",
    "REFRESH_TOKEN_NOT_ISSUED", "INVALID_REFRESH_TOKEN", "OAUTH_CLIENT_MISMATCH",
    "UNEXPECTED_GRANTED_SCOPES", "ENV_CHANGED_DURING_AUTHORIZATION", "ENV_WRITE_FAILED",
    "WINDOWS_PRIVATE_FILE_FAILED",
    "DUPLICATE_DRIVE_SETTING", "INVALID_DRIVE_CONFIGURATION",
    "DRIVE_ACCOUNT_MISMATCH", "DRIVE_FOLDER_UNAVAILABLE", "DRIVE_VERIFICATION_FAILED",
}


class AuthorizationError(ValueError):
    def __init__(self, code):
        super().__init__(code if code in _CODES else "AUTHORIZATION_FAILED")


@contextmanager
def _quiet():
    previous = logging.root.manager.disable
    with open(os.devnull, "w") as sink, warnings.catch_warnings(), redirect_stdout(sink), redirect_stderr(sink):
        try:
            logging.disable(logging.CRITICAL)
            warnings.simplefilter("ignore")
            yield
        finally:
            logging.disable(previous)


def _is_windows():
    return os.name == "nt"


_WINDOWS_PRIVATE_FILE = r"""
$ErrorActionPreference = 'Stop'
try {
    $path = $env:WAYFARER_GMAIL_ENV_PATH
    if ([string]::IsNullOrEmpty($path)) { exit 1 }
    $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = Get-Acl -LiteralPath $path
    if ($acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value -ne $sid.Value) { exit 1 }
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($rule in @($acl.Access)) { [void]$acl.RemoveAccessRuleSpecific($rule) }
    $rule = [System.Security.AccessControl.FileSystemAccessRule]::new(
        $sid, [System.Security.AccessControl.FileSystemRights]::FullControl,
        [System.Security.AccessControl.AccessControlType]::Allow)
    [void]$acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $path -AclObject $acl
    $verified = Get-Acl -LiteralPath $path
    if (-not $verified.AreAccessRulesProtected) { exit 1 }
    if ($verified.GetOwner([System.Security.Principal.SecurityIdentifier]).Value -ne $sid.Value) { exit 1 }
    $rules = @($verified.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
    if ($rules.Count -ne 1 -or $rules[0].IdentityReference.Value -ne $sid.Value -or
        $rules[0].AccessControlType -ne [System.Security.AccessControl.AccessControlType]::Allow -or
        $rules[0].FileSystemRights -ne [System.Security.AccessControl.FileSystemRights]::FullControl) { exit 1 }
    exit 0
} catch { exit 1 }
"""


def _secure_windows_file(path):
    """Set the selected file's DACL using static PowerShell, without file data."""
    executable = ntpath.join(os.environ.get("SystemRoot", r"C:\Windows"),
                             "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    encoded = base64.b64encode(_WINDOWS_PRIVATE_FILE.encode("utf-16-le")).decode("ascii")
    environment = {key: os.environ[key] for key in
                   ("SystemRoot", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA")
                   if key in os.environ}
    environment["WAYFARER_GMAIL_ENV_PATH"] = str(path)
    try:
        subprocess.run([executable, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                       env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        raise AuthorizationError("WINDOWS_PRIVATE_FILE_FAILED") from None


def _check_info(info):
    reparse = getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or reparse
            or (not _is_windows() and info.st_uid != os.getuid())):
        raise AuthorizationError("UNSAFE_ENV_FILE")
    if info.st_size > MAX_ENV_BYTES:
        raise AuthorizationError("ENV_TOO_LARGE")


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


@dataclass(frozen=True)
class _Snapshot:
    raw: bytes = field(repr=False)
    identity: tuple = field(repr=False)
    values: dict = field(repr=False)
    bindings: tuple = field(repr=False)
    bom: bytes = field(repr=False)


def _read_snapshot(path, *, keys=()):
    try:
        initial = path.lstat()
        _check_info(initial)
        if _is_windows():
            _secure_windows_file(path)
        elif stat.S_IMODE(initial.st_mode) & 0o077:
            raise AuthorizationError("ENV_PERMISSIONS_TOO_BROAD")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
        try:
            before = os.fstat(descriptor)
            _check_info(before)
            if _identity(initial) != _identity(before):
                raise AuthorizationError("UNSAFE_ENV_FILE")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                raw = stream.read(MAX_ENV_BYTES + 1)
            after = os.fstat(descriptor)
            if len(raw) > MAX_ENV_BYTES:
                raise AuthorizationError("ENV_TOO_LARGE")
            if _identity(before) != _identity(after):
                raise AuthorizationError("UNSAFE_ENV_FILE")
        finally:
            os.close(descriptor)
        from dotenv import dotenv_values
        from dotenv.parser import parse_stream
        bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
        text = raw[len(bom):].decode("utf-8")
        if "\0" in text:
            raise AuthorizationError("INVALID_ENV")
        bindings = tuple(parse_stream(StringIO(text)))
        if any(binding.error for binding in bindings) or "".join(b.original.string for b in bindings) != text:
            raise AuthorizationError("INVALID_ENV")
        selected_keys = _KEYS | set(keys)
        seen = set()
        for binding in bindings:
            if binding.key in selected_keys:
                if binding.key in seen:
                    code = "DUPLICATE_DRIVE_SETTING" if binding.key.startswith("DRIVE_") else "DUPLICATE_GMAIL_SETTING"
                    raise AuthorizationError(code)
                seen.add(binding.key)
        values = dotenv_values(stream=StringIO(text), interpolate=False)
        return _Snapshot(raw, _identity(after), {key: values.get(key) for key in selected_keys}, bindings, bom)
    except AuthorizationError:
        raise
    except ImportError:
        raise AuthorizationError("DEPENDENCIES_MISSING") from None
    except (OSError, UnicodeError, ValueError):
        raise AuthorizationError("UNSAFE_ENV_FILE") from None


def _client(values):
    client_id, secret = values.get("GMAIL_CLIENT_ID"), values.get("GMAIL_CLIENT_SECRET")
    if not client_id or not secret:
        raise AuthorizationError("MISSING_OAUTH_CLIENT")
    if (not re.fullmatch(r"[0-9]+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com", client_id)
            or len(client_id) > 512 or not re.fullmatch(r"[A-Za-z0-9_-]{8,1024}", secret)):
        raise AuthorizationError("INVALID_OAUTH_CLIENT")
    if values.get("GMAIL_SCOPES") not in (None, "", SCOPE):
        raise AuthorizationError("READONLY_SCOPE_REQUIRED")
    return {"installed": {"client_id": client_id, "client_secret": secret,
                          "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                          "token_uri": "https://oauth2.googleapis.com/token",
                          "redirect_uris": ["http://127.0.0.1"]}}


def _default_flow_factory(config, scopes, **kwargs):
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise AuthorizationError("DEPENDENCIES_MISSING") from None
    class BoundedFlow(InstalledAppFlow):
        def fetch_token(self, **options):
            options.setdefault("timeout", 30)
            return super().fetch_token(**options)
    return BoundedFlow.from_client_config(config, scopes=scopes, **kwargs)


def _token_bytes(snapshot, token):
    return _settings_bytes(snapshot, {"GMAIL_REFRESH_TOKEN": token})


def _settings_bytes(snapshot, settings):
    if any(not re.fullmatch(r"[A-Z][A-Z0-9_]*", key)
           or not isinstance(value, str) or not value
           or any(character in value for character in "\r\n\0")
           for key, value in settings.items()):
        raise AuthorizationError("ENV_WRITE_FAILED")
    newline = "\r\n" if b"\r\n" in snapshot.raw else "\n"
    blocks, replaced = [], set()
    for binding in snapshot.bindings:
        block = binding.original.string
        if binding.key in settings:
            leading = re.match(r"(?:[ \t]*\r?\n)*", block)[0]
            ending = "\r\n" if block.endswith("\r\n") else "\n" if block.endswith("\n") else ""
            block = leading + binding.key + "=" + settings[binding.key] + ending
            replaced.add(binding.key)
        blocks.append(block)
    raw = snapshot.bom + "".join(blocks).encode("utf-8")
    for key, value in settings.items():
        if key in replaced:
            continue
        if raw and not raw.endswith(b"\n"):
            raw += newline.encode()
        raw += (key + "=" + value + newline).encode()
    return raw


def _write_token(path, snapshot, token):
    _write_settings(path, snapshot, {"GMAIL_REFRESH_TOKEN": token})


def _write_settings(path, snapshot, settings):
    descriptor, temporary = None, None
    try:
        current = _read_snapshot(path)
        if current.raw != snapshot.raw or current.identity != snapshot.identity:
            raise AuthorizationError("ENV_CHANGED_DURING_AUTHORIZATION")
        descriptor, name = tempfile.mkstemp(prefix=".wayfarer-gmail-", dir=path.parent)
        temporary = Path(name)
        if _is_windows():
            _secure_windows_file(temporary)
        else:
            os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = None
            stream.write(_settings_bytes(snapshot, settings))
            stream.flush()
            os.fsync(stream.fileno())
        current = _read_snapshot(path)
        if current.raw != snapshot.raw or current.identity != snapshot.identity:
            raise AuthorizationError("ENV_CHANGED_DURING_AUTHORIZATION")
        os.replace(temporary, path)
        temporary = None
    except AuthorizationError:
        raise
    except (OSError, ValueError):
        raise AuthorizationError("ENV_WRITE_FAILED") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass


def authorize(env_file, *, flow_factory=None):
    """Authorize once, atomically store the token, and return no credentials."""
    path = Path(env_file).expanduser().absolute()
    with _quiet():
        snapshot = _read_snapshot(path)
        config = _client(snapshot.values)
        try:
            factory = flow_factory if flow_factory is not None else _default_flow_factory
            flow = factory(config, scopes=[SCOPE], autogenerate_code_verifier=True)
            flow.oauth2session.trust_env = False
            credentials = flow.run_local_server(
                host="127.0.0.1", bind_addr="127.0.0.1", port=0, open_browser=True,
                authorization_prompt_message="", timeout_seconds=180,
                success_message="Authorization received. You can close this window and return to the terminal.",
                access_type="offline", prompt="consent", include_granted_scopes="false")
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
        _write_token(path, snapshot, token)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args(argv)
    print("Opening Google authorization in your laptop browser; waiting up to 180 seconds.")
    try:
        authorize(args.env_file)
    except KeyboardInterrupt:
        print("Authorization interrupted.", file=sys.stderr)
        return 130
    except AuthorizationError as error:
        print("Gmail authorization stopped: " + str(error), file=sys.stderr)
        return 2
    except Exception:
        print("Gmail authorization stopped: AUTHORIZATION_FAILED", file=sys.stderr)
        return 2
    print("GMAIL_REFRESH_TOKEN saved privately to the selected .env. No emails were accessed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
