"""Offline authorization/storage checks; no Google calls or real credentials."""
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import StringIO
import base64
import logging
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
from types import ModuleType
import subprocess
import sys
import unittest
from unittest.mock import patch


CLIENT = "1234567890-synthetic-demo.apps.googleusercontent.com"
SECRET = "SYNTHETIC_CLIENT_SECRET"
TOKEN = "1//SYNTHETIC_REFRESH_TOKEN_FOR_OFFLINE_TESTS"
SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
ENV = ("# synthetic private fixture\r\n"
       "AZURE_OPENAI_API_KEY=SYNTHETIC_AZURE_SENTINEL\r\n"
       f"GMAIL_CLIENT_ID={CLIENT}\r\nGMAIL_CLIENT_SECRET={SECRET}\r\n"
       f"GMAIL_SCOPES={SCOPE}\r\n").encode()


class GmailAuthorizeTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(find_spec("poc.gmail_authorize"), "Gmail authorization helper is not implemented")
        from poc import gmail_authorize
        self.module = gmail_authorize
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / ".env"
        self.path.write_bytes(ENV)
        self.path.chmod(0o600)
        self.factory_calls = []
        self.server_calls = []
        self.credentials = SimpleNamespace(client_id=CLIENT, refresh_token=TOKEN,
                                           granted_scopes=[SCOPE], scopes=[SCOPE])
        self.effect = None
        self.session = SimpleNamespace(trust_env=True)

    def factory(self, config, scopes, **kwargs):
        self.factory_calls.append((config, scopes, kwargs))
        test = self
        class Flow:
            oauth2session = test.session
            def run_local_server(self, **options):
                test.server_calls.append(options)
                if test.effect:
                    test.effect()
                return test.credentials
        return Flow()

    def authorize(self):
        return self.module.authorize(self.path, flow_factory=self.factory)

    def code(self, expected):
        with self.assertRaises(self.module.AuthorizationError) as caught:
            self.authorize()
        self.assertEqual(str(caught.exception), expected)

    def test_success_preserves_existing_settings_and_writes_private_token_without_echo(self):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = self.authorize()
        self.assertIsNone(result)
        self.assertEqual(self.path.read_bytes(), ENV + f"GMAIL_REFRESH_TOKEN={TOKEN}\r\n".encode())
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(out.getvalue() + err.getvalue(), "")
        self.assertEqual(list(Path(self.temp.name).iterdir()), [self.path])

    def test_existing_exported_token_replaced_once_without_changing_other_bytes(self):
        original = ENV + b"\r\n export GMAIL_REFRESH_TOKEN = 'OLD_SYNTHETIC_TOKEN' # old\r\n# retain this\r\n"
        self.path.write_bytes(original)
        self.authorize()
        self.assertEqual(self.path.read_bytes(), ENV + f"\r\nGMAIL_REFRESH_TOKEN={TOKEN}\r\n# retain this\r\n".encode())

    def test_unterminated_final_line_gets_safe_separator(self):
        self.path.write_bytes(ENV.rstrip(b"\r\n"))
        self.authorize()
        self.assertEqual(self.path.read_bytes(), ENV + f"GMAIL_REFRESH_TOKEN={TOKEN}\r\n".encode())

    def test_browser_flow_is_readonly_pkce_loopback_bounded_and_offline(self):
        self.authorize()
        config, scopes, kwargs = self.factory_calls[0]
        self.assertEqual(scopes, [SCOPE])
        self.assertTrue(kwargs["autogenerate_code_verifier"])
        self.assertEqual(config["installed"]["auth_uri"], "https://accounts.google.com/o/oauth2/auth")
        self.assertEqual(config["installed"]["token_uri"], "https://oauth2.googleapis.com/token")
        call = self.server_calls[0]
        self.assertEqual((call["host"], call["bind_addr"], call["port"]), ("127.0.0.1", "127.0.0.1", 0))
        self.assertEqual(call["timeout_seconds"], 180)
        self.assertEqual(call["authorization_prompt_message"], "")
        self.assertEqual((call["access_type"], call["prompt"], call["include_granted_scopes"]), ("offline", "consent", "false"))
        self.assertFalse(self.session.trust_env)

    def test_failed_browser_consent_preserves_previous_token_and_hides_diagnostics(self):
        original = ENV + b"GMAIL_REFRESH_TOKEN=OLD_SYNTHETIC_TOKEN\n"
        self.path.write_bytes(original)
        def fail():
            logging.error("SYNTHETIC_PRIVATE_CODE_123")
            print("SYNTHETIC_PRIVATE_CODE_123")
            raise RuntimeError("SYNTHETIC_PRIVATE_CODE_123")
        self.effect = fail
        out, err = StringIO(), StringIO()
        previous = logging.root.manager.disable
        with redirect_stdout(out), redirect_stderr(err):
            self.code("AUTHORIZATION_FAILED")
        self.assertEqual(out.getvalue() + err.getvalue(), "")
        self.assertEqual(logging.root.manager.disable, previous)
        self.assertEqual(self.path.read_bytes(), original)

    def test_no_refresh_token_never_overwrites_previous_value(self):
        self.credentials.refresh_token = None
        original = ENV + b"GMAIL_REFRESH_TOKEN=OLD_SYNTHETIC_TOKEN\n"
        self.path.write_bytes(original)
        self.code("REFRESH_TOKEN_NOT_ISSUED")
        self.assertEqual(self.path.read_bytes(), original)

    def test_wrong_client_and_extra_granted_scope_are_rejected(self):
        for field, value, code in [("client_id", "another-client", "OAUTH_CLIENT_MISMATCH"),
                                   ("granted_scopes", [SCOPE, "https://mail.google.com/"], "UNEXPECTED_GRANTED_SCOPES")]:
            with self.subTest(field=field):
                previous = getattr(self.credentials, field)
                setattr(self.credentials, field, value)
                self.code(code)
                self.assertEqual(self.path.read_bytes(), ENV)
                setattr(self.credentials, field, previous)

    def test_malformed_granted_scope_is_a_safe_failure_without_write(self):
        self.credentials.granted_scopes = [{"SYNTHETIC_SECRET_SCOPE": SECRET}]
        self.code("UNEXPECTED_GRANTED_SCOPES")
        self.assertEqual(self.path.read_bytes(), ENV)

    def test_string_granted_scope_and_unspecified_grant_are_supported(self):
        for granted in (SCOPE, None):
            with self.subTest(granted=granted):
                self.credentials.granted_scopes = granted
                self.authorize()
                self.assertIn(f"GMAIL_REFRESH_TOKEN={TOKEN}".encode(), self.path.read_bytes())

    def test_newline_token_is_rejected_without_writing(self):
        self.credentials.refresh_token = "INVENTED_TOKEN\nOTHER_KEY=value"
        self.code("INVALID_REFRESH_TOKEN")
        self.assertEqual(self.path.read_bytes(), ENV)

    def test_file_changed_during_consent_is_not_overwritten(self):
        updated = ENV + b"OTHER_CONFIGURATION=updated\n"
        self.effect = lambda: self.path.write_bytes(updated)
        self.code("ENV_CHANGED_DURING_AUTHORIZATION")
        self.assertEqual(self.path.read_bytes(), updated)

    def test_symlink_hardlink_and_broad_permissions_rejected_before_browser(self):
        target = self.path.with_name("original.env")
        self.path.rename(target)
        self.path.symlink_to(target)
        self.code("UNSAFE_ENV_FILE")
        self.path.unlink()
        os.link(target, self.path)
        self.code("UNSAFE_ENV_FILE")
        self.path.unlink()
        target.rename(self.path)
        self.path.chmod(0o644)
        self.code("ENV_PERMISSIONS_TOO_BROAD")
        self.assertEqual(self.factory_calls, [])

    def test_duplicate_credentials_invalid_scope_and_oversized_input_rejected_before_browser(self):
        for raw, code in [(ENV + f"GMAIL_CLIENT_ID={CLIENT}\n".encode(), "DUPLICATE_GMAIL_SETTING"),
                          (ENV.replace(SCOPE.encode(), b"https://mail.google.com/"), "READONLY_SCOPE_REQUIRED"),
                          (ENV + b"#" * (1_048_576), "ENV_TOO_LARGE")]:
            with self.subTest(code=code):
                self.path.write_bytes(raw)
                self.code(code)
                self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.factory_calls, [])

    def test_atomic_write_failure_preserves_original_and_removes_temporary_file(self):
        with patch.object(self.module.os, "replace", side_effect=OSError("SYNTHETIC_PRIVATE_STORAGE_ERROR")):
            self.code("ENV_WRITE_FAILED")
        self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [self.path])

    def test_missing_dependency_main_is_safe_and_does_not_start_authorization(self):
        out, err = StringIO(), StringIO()
        with patch.object(self.module, "_default_flow_factory", side_effect=self.module.AuthorizationError("DEPENDENCIES_MISSING")):
            with redirect_stdout(out), redirect_stderr(err):
                result = self.module.main(["--env-file", str(self.path)])
        self.assertEqual(result, 2)
        self.assertIn("DEPENDENCIES_MISSING", err.getvalue())
        for secret in (SECRET, TOKEN, "SYNTHETIC_AZURE_SENTINEL"):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        self.assertEqual(self.path.read_bytes(), ENV)

    def test_windows_acl_uses_static_script_and_passes_only_path_in_private_environment(self):
        odd_path = Path(self.temp.name) / "quotes' dollar$ semicolon; literal.env"
        calls = []
        with patch.object(self.module.subprocess, "run", side_effect=lambda *a, **k: calls.append((a, k))):
            with patch.dict(os.environ, {"GMAIL_CLIENT_SECRET": SECRET}, clear=False):
                self.module._secure_windows_file(odd_path)
                self.module._secure_windows_file(self.path)
        command, options = calls[0][0][0], calls[0][1]
        self.assertEqual(command[-2], "-EncodedCommand")
        decoded = base64.b64decode(command[-1]).decode("utf-16-le")
        self.assertNotIn(str(odd_path), decoded)
        self.assertEqual(command, calls[1][0][0])
        self.assertEqual(options["env"]["WAYFARER_GMAIL_ENV_PATH"], str(odd_path))
        self.assertNotIn("GMAIL_CLIENT_SECRET", options["env"])
        self.assertEqual((options["timeout"], options["stdout"], options["stderr"]),
                         (15, subprocess.DEVNULL, subprocess.DEVNULL))
        self.assertNotIn(SECRET, repr(calls))

    def test_windows_private_acl_is_established_before_temporary_token_bytes_are_written(self):
        secured = []
        def secure(path):
            if path != self.path:
                self.assertEqual(path.read_bytes(), b"")
            secured.append(path)
        with patch.object(self.module, "_is_windows", return_value=True):
            with patch.object(self.module, "_secure_windows_file", side_effect=secure):
                self.authorize()
        self.assertEqual(self.path.read_bytes(), ENV + f"GMAIL_REFRESH_TOKEN={TOKEN}\r\n".encode())
        self.assertTrue(any(path != self.path for path in secured))

    def test_failed_windows_acl_leaves_configuration_unchanged_without_browser(self):
        with patch.object(self.module, "_is_windows", return_value=True):
            with patch.object(self.module.subprocess, "run", side_effect=OSError("SYNTHETIC_PRIVATE_POWERSHELL_ERROR")):
                self.code("WINDOWS_PRIVATE_FILE_FAILED")
        self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(self.factory_calls, [])

    def test_default_flow_bounds_token_http_exchange_timeout(self):
        fake_module = ModuleType("google_auth_oauthlib.flow")
        observed = []
        class InstalledFlow:
            @classmethod
            def from_client_config(cls, config, scopes, **kwargs):
                return cls()
            def fetch_token(self, **options):
                observed.append(options)
        fake_module.InstalledAppFlow = InstalledFlow
        package = ModuleType("google_auth_oauthlib")
        with patch.dict(sys.modules, {"google_auth_oauthlib": package, "google_auth_oauthlib.flow": fake_module}):
            flow = self.module._default_flow_factory({}, [SCOPE])
            flow.fetch_token(code="SYNTHETIC_AUTH_CODE")
        self.assertEqual(observed, [{"code": "SYNTHETIC_AUTH_CODE", "timeout": 30}])
