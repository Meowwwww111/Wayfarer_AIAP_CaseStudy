"""Offline Drive consent and private .env storage checks with synthetic inputs."""
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
import logging
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


CLIENT = "1234567890-synthetic-demo.apps.googleusercontent.com"
SECRET = "SYNTHETIC_CLIENT_SECRET"
TOKEN = "1//SYNTHETIC_DRIVE_REFRESH_TOKEN_FOR_OFFLINE_TESTS"
SCOPE = "https://www.googleapis.com/auth/drive.readonly"
FOLDER = "synthetic_shared_folder_123"
ACCOUNT = "demo@example.test"
ENV = ("# synthetic private fixture\r\n"
       "AZURE_OPENAI_API_KEY='SYNTHETIC_AZURE_SENTINEL' # retain exactly\r\n"
       f"GMAIL_CLIENT_ID={CLIENT}\r\nGMAIL_CLIENT_SECRET={SECRET}\r\n"
       "GMAIL_REFRESH_TOKEN='SYNTHETIC_GMAIL_SENTINEL'\r\n"
       "GMAIL_SCOPES=https://www.googleapis.com/auth/gmail.readonly\r\n").encode()
SETTINGS = {"DRIVE_REFRESH_TOKEN": TOKEN, "DRIVE_FOLDER_ID": FOLDER,
            "DRIVE_ACCOUNT_EMAIL": ACCOUNT, "DRIVE_SCOPES": SCOPE}


class DriveAuthorizeTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(find_spec("poc.drive_authorize"),
                             "Drive authorization helper is not implemented")
        from poc import drive_authorize
        self.module = drive_authorize
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / ".env"
        self.path.write_bytes(ENV)
        self.path.chmod(0o600)
        self.credentials = SimpleNamespace(client_id=CLIENT, refresh_token=TOKEN,
                                           granted_scopes=[SCOPE], scopes=[SCOPE])
        self.session = SimpleNamespace(trust_env=True)
        self.factory_calls, self.server_calls, self.probe_calls = [], [], []
        self.consent_effect, self.probe_effect = None, None
        self.probe_result = {"email": ACCOUNT,
                             "folder": {"id": FOLDER,
                                        "mimeType": "application/vnd.google-apps.folder",
                                        "trashed": False}}

    def factory(self, config, scopes, **kwargs):
        self.factory_calls.append((config, scopes, kwargs))
        test = self
        class Flow:
            oauth2session = test.session
            def authorization_url(self, **options):
                return ("https://accounts.google.com/o/oauth2/auth?state=SYNTHETIC_STATE",
                        "SYNTHETIC_STATE")
            def run_local_server(self, **options):
                test.server_calls.append(options)
                if not options["open_browser"]:
                    self.authorization_url()
                if test.consent_effect:
                    test.consent_effect()
                return test.credentials
        return Flow()

    def probe(self, credentials, folder_id):
        self.probe_calls.append((credentials, folder_id))
        if self.probe_effect:
            self.probe_effect()
        return self.probe_result

    def authorize(self, **options):
        args = {"folder_id": FOLDER, "account_email": ACCOUNT,
                "flow_factory": self.factory, "drive_probe": self.probe}
        args.update(options)
        return self.module.authorize(self.path, **args)

    def code(self, expected, **options):
        with self.assertRaises(self.module.AuthorizationError) as caught:
            self.authorize(**options)
        self.assertEqual(str(caught.exception), expected)

    def test_success_verifies_before_writing_and_preserves_gmail_azure_bytes_without_echo(self):
        self.probe_effect = lambda: self.assertEqual(self.path.read_bytes(), ENV)
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = self.authorize()
        self.assertIsNone(result)
        raw = self.path.read_bytes()
        self.assertTrue(raw.startswith(ENV))
        self.assertEqual(dict(line.split("=", 1) for line in raw[len(ENV):].decode().splitlines()), SETTINGS)
        self.assertEqual(self.probe_calls, [(self.credentials, FOLDER)])
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(out.getvalue() + err.getvalue(), "")
        self.assertEqual(list(Path(self.temp.name).iterdir()), [self.path])

    def test_existing_drive_values_replaced_once_with_other_bytes_retained(self):
        self.path.write_bytes(ENV + b"\r\n export DRIVE_REFRESH_TOKEN = 'OLD_TOKEN' # old\r\n"
                              b"DRIVE_FOLDER_ID=old_folder\r\n# retain this comment\r\n"
                              b"DRIVE_ACCOUNT_EMAIL=old@example.test\r\n"
                              + f"DRIVE_SCOPES={SCOPE}\r\n".encode())
        self.authorize()
        self.assertEqual(self.path.read_bytes(), ENV + f"\r\nDRIVE_REFRESH_TOKEN={TOKEN}\r\n"
                         f"DRIVE_FOLDER_ID={FOLDER}\r\n# retain this comment\r\n"
                         f"DRIVE_ACCOUNT_EMAIL={ACCOUNT}\r\nDRIVE_SCOPES={SCOPE}\r\n".encode())

    def test_unterminated_final_line_gets_safe_separator(self):
        self.path.write_bytes(ENV.rstrip(b"\r\n"))
        self.authorize()
        self.assertTrue(self.path.read_bytes().startswith(ENV))
        self.assertEqual(len(self.path.read_bytes().splitlines()), len(ENV.splitlines()) + 4)

    def test_consent_requests_only_drive_readonly_with_pkce_and_bounded_loopback(self):
        self.authorize()
        config, scopes, options = self.factory_calls[0]
        self.assertEqual(scopes, [SCOPE])
        self.assertTrue(options["autogenerate_code_verifier"])
        self.assertEqual(config["installed"]["client_id"], CLIENT)
        self.assertEqual(config["installed"]["client_secret"], SECRET)
        self.assertEqual(config["installed"]["auth_uri"], "https://accounts.google.com/o/oauth2/auth")
        self.assertEqual(config["installed"]["token_uri"], "https://oauth2.googleapis.com/token")
        call = self.server_calls[0]
        self.assertEqual((call["host"], call["bind_addr"], call["port"]), ("127.0.0.1", "127.0.0.1", 0))
        self.assertTrue(call["open_browser"])
        self.assertEqual(call["timeout_seconds"], 180)
        self.assertEqual(call["authorization_prompt_message"], "")
        self.assertEqual((call["access_type"], call["prompt"], call["include_granted_scopes"]),
                         ("offline", "consent", "false"))
        self.assertFalse(self.session.trust_env)

    def test_explicit_drive_client_pair_is_used_without_replacing_gmail_client(self):
        client = "9876543210-synthetic-drive.apps.googleusercontent.com"
        original = ENV + f"DRIVE_CLIENT_ID={client}\r\nDRIVE_CLIENT_SECRET=DRIVE_SECRET_SENTINEL\r\n".encode()
        self.path.write_bytes(original)
        self.credentials.client_id = client
        self.authorize()
        self.assertEqual(self.factory_calls[0][0]["installed"]["client_id"], client)
        self.assertEqual(self.factory_calls[0][0]["installed"]["client_secret"], "DRIVE_SECRET_SENTINEL")
        self.assertTrue(self.path.read_bytes().startswith(original))

    def test_incomplete_drive_client_pair_cannot_silently_fall_back_to_gmail(self):
        for setting in (f"DRIVE_CLIENT_ID={CLIENT}\n", "DRIVE_CLIENT_SECRET=DRIVE_SECRET_SENTINEL\n"):
            with self.subTest(setting=setting.split("=")[0]):
                original = ENV + setting.encode()
                self.path.write_bytes(original)
                self.code("MISSING_OAUTH_CLIENT")
                self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.factory_calls, [])

    def test_wrong_account_never_saves_token(self):
        self.probe_result["email"] = "another@example.test"
        self.code("DRIVE_ACCOUNT_MISMATCH")
        self.assertEqual(self.path.read_bytes(), ENV)

    def test_real_sdk_refresh_avoids_environment_redirects_and_unbounded_waits(self):
        try:
            from google.oauth2.credentials import Credentials
            import requests
        except ImportError:
            self.skipTest("Run with .venv-gmail for the optional real-SDK contract")
        calls = []
        first_about = True

        def respond(session, method, url, **options):
            nonlocal first_about
            response = requests.Response()
            response.status_code = 200
            if url == "https://oauth2.googleapis.com/token":
                calls.append((session.trust_env, options.get("allow_redirects"), options.get("timeout")))
                body = {"access_token": "SYNTHETIC_NEW_ACCESS_TOKEN", "expires_in": 3600,
                        "token_type": "Bearer"}
            elif url == "https://www.googleapis.com/drive/v3/about":
                if first_about:
                    first_about = False
                    response.status_code = 401
                    body = {"error": "synthetic_expired_access_token"}
                else:
                    body = {"user": {"emailAddress": ACCOUNT}}
            elif url == "https://www.googleapis.com/drive/v3/files/" + FOLDER:
                body = self.probe_result["folder"]
            else:
                self.fail("Unexpected endpoint in metadata-only Drive verification")
            response._content = json.dumps(body).encode()
            response.headers["Content-Type"] = "application/json"
            return response

        credentials = Credentials(token="SYNTHETIC_ACCESS_TOKEN", refresh_token=TOKEN,
                                  token_uri="https://oauth2.googleapis.com/token",
                                  client_id=CLIENT, client_secret=SECRET, scopes=[SCOPE])
        with patch("requests.sessions.Session.request", respond):
            result = self.module._default_drive_probe(credentials, FOLDER)
        self.assertEqual(result, self.probe_result)
        self.assertEqual(calls, [(False, False, 30)])

    def test_unavailable_wrong_nonfolder_or_trashed_folder_never_saves_token(self):
        for folder in (None, {}, {"id": "other_folder", "mimeType": "application/vnd.google-apps.folder", "trashed": False},
                       {"id": FOLDER, "mimeType": "application/pdf", "trashed": False},
                       {"id": FOLDER, "mimeType": "application/vnd.google-apps.folder", "trashed": True}):
            with self.subTest(folder=folder):
                self.probe_result["folder"] = folder
                self.code("DRIVE_FOLDER_UNAVAILABLE")
                self.assertEqual(self.path.read_bytes(), ENV)

    def test_probe_exception_is_safe_and_does_not_write(self):
        def fail():
            logging.error("SYNTHETIC_PRIVATE_DRIVE_ERROR")
            print("SYNTHETIC_PRIVATE_DRIVE_ERROR")
            raise RuntimeError("SYNTHETIC_PRIVATE_DRIVE_ERROR")
        self.probe_effect = fail
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.code("DRIVE_VERIFICATION_FAILED")
        self.assertEqual(out.getvalue() + err.getvalue(), "")
        self.assertEqual(self.path.read_bytes(), ENV)

    def test_failed_consent_hides_diagnostics_and_preserves_previous_drive_token(self):
        original = ENV + b"DRIVE_REFRESH_TOKEN=OLD_SYNTHETIC_DRIVE_TOKEN\n"
        self.path.write_bytes(original)
        def fail():
            logging.error("SYNTHETIC_PRIVATE_AUTH_CODE")
            print("SYNTHETIC_PRIVATE_AUTH_CODE")
            raise RuntimeError("SYNTHETIC_PRIVATE_AUTH_CODE")
        self.consent_effect = fail
        out, err = StringIO(), StringIO()
        previous = logging.root.manager.disable
        with redirect_stdout(out), redirect_stderr(err):
            self.code("AUTHORIZATION_FAILED")
        self.assertEqual(out.getvalue() + err.getvalue(), "")
        self.assertEqual(logging.root.manager.disable, previous)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.probe_calls, [])

    def test_missing_refresh_token_never_overwrites_previous_value(self):
        original = ENV + b"DRIVE_REFRESH_TOKEN=OLD_SYNTHETIC_DRIVE_TOKEN\n"
        self.path.write_bytes(original)
        self.credentials.refresh_token = None
        self.code("REFRESH_TOKEN_NOT_ISSUED")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.probe_calls, [])

    def test_wrong_oauth_client_never_probes_or_writes(self):
        self.credentials.client_id = "another-client"
        self.code("OAUTH_CLIENT_MISMATCH")
        self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(self.probe_calls, [])

    def test_extra_empty_or_malformed_granted_scopes_never_probe_or_write(self):
        for scopes in ([SCOPE, "https://www.googleapis.com/auth/drive"], [], [{"secret": SECRET}], 123):
            with self.subTest(scopes=scopes):
                self.credentials.granted_scopes = scopes
                self.code("UNEXPECTED_GRANTED_SCOPES")
                self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(self.probe_calls, [])

    def test_string_granted_scope_and_unspecified_grant_are_supported(self):
        for granted in (SCOPE, None):
            with self.subTest(granted=granted):
                self.path.write_bytes(ENV)
                self.credentials.granted_scopes = granted
                self.authorize()
                self.assertIn(f"DRIVE_REFRESH_TOKEN={TOKEN}\r\n".encode(), self.path.read_bytes())

    def test_malicious_refresh_token_is_never_written(self):
        for token in ("INVENTED_TOKEN\nAZURE_OPENAI_API_KEY=changed", "$(touch /tmp/unsafe)", {"secret": SECRET}):
            with self.subTest(token=token):
                self.credentials.refresh_token = token
                self.code("INVALID_REFRESH_TOKEN")
                self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(self.probe_calls, [])

    def test_invalid_folder_or_account_rejected_before_browser(self):
        for options in ({"folder_id": ""}, {"folder_id": "https://drive.google.com/drive/folders/example"},
                        {"folder_id": "folder\nOTHER_KEY=value"}, {"account_email": ""},
                        {"account_email": "missing-at-sign"}, {"account_email": "demo@example.test\nOTHER_KEY=value"}):
            with self.subTest(options=options):
                self.code("INVALID_DRIVE_CONFIGURATION", **options)
                self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(self.factory_calls, [])

    def test_no_browser_requires_fixed_nonzero_port_before_starting_consent(self):
        for options in ({"open_browser": False}, {"port": -1}, {"port": 65536}, {"port": "8080"}):
            with self.subTest(options=options):
                self.code("INVALID_DRIVE_CONFIGURATION", **options)
                self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(self.factory_calls, [])

    def test_no_browser_uses_selected_loopback_port_and_saves_verified_settings(self):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.authorize(port=8765, open_browser=False)
        call = self.server_calls[0]
        self.assertEqual((call["port"], call["open_browser"]), (8765, False))
        self.assertEqual((call["host"], call["bind_addr"]), ("127.0.0.1", "127.0.0.1"))
        self.assertIn("https://accounts.google.com/o/oauth2/auth", out.getvalue())
        for secret in (SECRET, TOKEN, "SYNTHETIC_AZURE_SENTINEL", "SYNTHETIC_GMAIL_SENTINEL"):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        self.assertIn(f"DRIVE_REFRESH_TOKEN={TOKEN}".encode(), self.path.read_bytes())

    def test_duplicate_drive_settings_are_rejected_before_browser(self):
        for key, value in {**SETTINGS, "DRIVE_CLIENT_ID": CLIENT, "DRIVE_CLIENT_SECRET": SECRET}.items():
            with self.subTest(key=key):
                original = ENV + f"{key}={value}\nexport {key}='{value}'\n".encode()
                self.path.write_bytes(original)
                self.code("DUPLICATE_DRIVE_SETTING")
                self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.factory_calls, [])

    def test_invalid_scope_malformed_env_and_oversized_input_rejected_before_browser(self):
        for raw, code in ((ENV + b"DRIVE_SCOPES=https://www.googleapis.com/auth/drive\n", "READONLY_SCOPE_REQUIRED"),
                          (ENV + b"BAD='unterminated\n", "INVALID_ENV"),
                          (ENV + b"BAD=\0\n", "INVALID_ENV"),
                          (ENV + b"#" * 1_048_576, "ENV_TOO_LARGE")):
            with self.subTest(code=code):
                self.path.write_bytes(raw)
                self.code(code)
                self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.factory_calls, [])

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
        self.assertEqual(target.exists(), False)
        self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(self.factory_calls, [])

    def test_configuration_changed_during_consent_or_verification_is_not_overwritten(self):
        updated = ENV + b"OTHER_CONFIGURATION=updated\n"
        for phase in ("consent_effect", "probe_effect"):
            with self.subTest(phase=phase):
                self.path.write_bytes(ENV)
                setattr(self, phase, lambda: self.path.write_bytes(updated))
                self.code("ENV_CHANGED_DURING_AUTHORIZATION")
                self.assertEqual(self.path.read_bytes(), updated)
                setattr(self, phase, None)

    def test_atomic_replace_failure_preserves_original_and_removes_temporary_file(self):
        with patch("os.replace", side_effect=OSError("SYNTHETIC_PRIVATE_STORAGE_ERROR")):
            self.code("ENV_WRITE_FAILED")
        self.assertEqual(self.path.read_bytes(), ENV)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [self.path])

    def test_cli_uses_explicit_settings_and_external_boundaries(self):
        out, err = StringIO(), StringIO()
        with patch.object(self.module, "_default_flow_factory", self.factory), \
                patch.object(self.module, "_default_drive_probe", self.probe), \
                redirect_stdout(out), redirect_stderr(err):
            result = self.module.main(["--env-file", str(self.path), "--folder-id", FOLDER,
                                       "--account-email", ACCOUNT, "--port", "8765", "--no-browser"])
        self.assertEqual(result, 0)
        self.assertEqual((self.server_calls[0]["port"], self.server_calls[0]["open_browser"]), (8765, False))
        self.assertTrue(self.path.read_bytes().startswith(ENV))
        self.assertIn(f"DRIVE_REFRESH_TOKEN={TOKEN}".encode(), self.path.read_bytes())
        for secret in (SECRET, TOKEN, "SYNTHETIC_AZURE_SENTINEL", "SYNTHETIC_GMAIL_SENTINEL"):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())

    def test_cli_missing_dependency_reports_only_safe_failure_code(self):
        out, err = StringIO(), StringIO()
        with patch.object(self.module, "_default_flow_factory",
                          side_effect=self.module.AuthorizationError("DEPENDENCIES_MISSING")), \
                redirect_stdout(out), redirect_stderr(err):
            result = self.module.main(["--env-file", str(self.path), "--folder-id", FOLDER,
                                       "--account-email", ACCOUNT])
        self.assertEqual(result, 2)
        self.assertIn("DEPENDENCIES_MISSING", err.getvalue())
        for secret in (SECRET, TOKEN, "SYNTHETIC_AZURE_SENTINEL", "SYNTHETIC_GMAIL_SENTINEL"):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        self.assertEqual(self.path.read_bytes(), ENV)
