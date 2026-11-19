"""Bounded, read-only Google polling. No provider calls or remote mutations.

The caller supplies private environment settings and owns persisted cursors,
idempotency, source bytes and Finance review. This module never logs settings,
OAuth responses, account identifiers or document contents.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import PurePosixPath
import re
import time

import httpx


DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DRIVE = "https://www.googleapis.com/drive/v3"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN = "https://oauth2.googleapis.com/token"
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_SUBMISSION_BYTES = 60 * 1024 * 1024
MAX_FILES = 16
MAX_PAGES = 5
MAX_ENTRIES = 250
MAX_MIME_PARTS = 100
MAX_MIME_DEPTH = 12
MAX_JSON_BYTES = 2 * 1024 * 1024
HTTP_TIMEOUT = httpx.Timeout(30, connect=10)
_FILE_FIELDS = "id,name,mimeType,size,modifiedTime,version,parents,trashed,md5Checksum"
_REMOTE_ID = re.compile(r"[A-Za-z0-9_-]{1,200}\Z")
_CLAIM_ID = re.compile(r"(?<![A-Za-z0-9])C-\d{4}(?![A-Za-z0-9])", re.IGNORECASE)
_ERRORS = {
    "NOT_CONFIGURED", "INVALID_CONFIGURATION", "GMAIL_QUERY_REQUIRED",
    "AUTH_REQUIRED", "ACCESS_DENIED", "SOURCE_UNAVAILABLE", "RATE_LIMITED",
    "SERVICE_UNAVAILABLE", "REQUEST_FAILED", "UNEXPECTED_REDIRECT",
    "NETWORK_ERROR", "INVALID_RESPONSE", "RESPONSE_TOO_LARGE", "ACCOUNT_MISMATCH",
    "FOLDER_UNAVAILABLE", "UNEXPECTED_SCOPE", "PAGINATION_LIMIT", "TOO_MANY_FILES",
    "FILE_TOO_LARGE", "SUBMISSION_TOO_LARGE", "UNSAFE_FILENAME",
    "UNSUPPORTED_FILE_TYPE", "EMPTY_SUBMISSION", "AMBIGUOUS_CLAIM_ID",
    "SOURCE_CHANGED", "INVALID_SUBMISSION", "INVALID_ATTACHMENT",
}


class GoogleError(ValueError):
    """A public error carrying only a reviewed, non-sensitive code."""

    def __init__(self, code):
        self.code = code if code in _ERRORS else "REQUEST_FAILED"
        super().__init__(self.code)


@dataclass(frozen=True)
class GoogleFile:
    external_id: str
    name: str
    mime_type: str
    size: int
    version: str
    parent_id: str = ""
    message_id: str = ""
    inline_data: str = field(default="", repr=False)
    md5: str = ""


@dataclass(frozen=True)
class Submission:
    source: str
    external_id: str
    claim_id: str
    version: str
    files: tuple[GoogleFile, ...] = ()
    state: str = "discovered"
    error: str | None = None


def _text(value, limit=1024):
    if not isinstance(value, str) or not value or len(value) > limit or any(ord(c) < 32 for c in value):
        raise GoogleError("INVALID_RESPONSE")
    return value


def _identifier(value):
    if not isinstance(value, str) or not _REMOTE_ID.fullmatch(value):
        raise GoogleError("INVALID_RESPONSE")
    return value


def _attachment_id(value):
    # Gmail attachment IDs are opaque tokens and commonly exceed file-ID sizes.
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,4096}", value):
        raise GoogleError("INVALID_ATTACHMENT")
    return value


def _size(value):
    if isinstance(value, str) and value.isdecimal() and len(value) < 20:
        value = int(value)
    if type(value) is not int or value < 0:
        raise GoogleError("INVALID_RESPONSE")
    return value


def _filename(value):
    value = _text(value, 255)
    if (value in (".", "..") or "/" in value or "\\" in value
            or PurePosixPath(value).name != value or ":" in value):
        raise GoogleError("UNSAFE_FILENAME")
    return value


def _claim(value):
    found = {match.upper() for match in _CLAIM_ID.findall(value)}
    if len(found) > 1:
        raise GoogleError("AMBIGUOUS_CLAIM_ID")
    return next(iter(found), "")


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _submission_version(files, revision=""):
    # Gmail download tokens can rotate between reads of an unchanged message.
    # Its version already binds the stable message and MIME part identity.
    return _digest([revision, sorted((item.message_id or item.external_id, item.name, item.size, item.version) for item in files)])


class GoogleSources:
    """Discover only an explicitly selected Drive folder or filtered Gmail mail.

    ``status`` performs metadata-only readiness checks. ``discover`` preserves
    successful results if the other source fails and records safe codes in
    ``errors``. PDF and ZIP bytes are passed to the separate claim normalizer.
    ``close`` releases only the HTTP client owned by this object.
    """

    def __init__(self, env: dict, *, client: httpx.Client | None = None):
        self._env = {key: value for key, value in env.items() if key.startswith(("GMAIL_", "DRIVE_"))}
        self._client = client or httpx.Client(timeout=HTTP_TIMEOUT, trust_env=False, follow_redirects=False)
        self._owns_client = client is None
        self._tokens = {}
        self._verified = set()
        self.errors: dict[str, str] = {}

    def close(self):
        if self._owns_client:
            self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        self.close()

    def _config(self, source):
        prefix = source.upper()
        env = self._env
        if source not in ("drive", "gmail"):
            raise GoogleError("INVALID_CONFIGURATION")
        if not env.get(prefix + "_REFRESH_TOKEN"):
            raise GoogleError("NOT_CONFIGURED")
        client_prefix = "DRIVE" if source == "drive" and any(env.get("DRIVE_" + key) for key in ("CLIENT_ID", "CLIENT_SECRET")) else "GMAIL"
        client_id, secret = env.get(client_prefix + "_CLIENT_ID"), env.get(client_prefix + "_CLIENT_SECRET")
        token = env.get(prefix + "_REFRESH_TOKEN")
        scope = DRIVE_SCOPE if source == "drive" else GMAIL_SCOPE
        if (not isinstance(client_id, str) or len(client_id) > 512
                or not re.fullmatch(r"[0-9]+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com", client_id)
                or not isinstance(secret, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,1024}", secret)
                or not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_./~=+\-]{20,4096}", token)):
            raise GoogleError("INVALID_CONFIGURATION")
        if env.get(prefix + "_SCOPES", scope) != scope:
            raise GoogleError("UNEXPECTED_SCOPE")
        account = env.get(prefix + "_ACCOUNT_EMAIL", "")
        if (account and (not isinstance(account, str) or not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}", account))) or (source == "drive" and not account):
            raise GoogleError("INVALID_CONFIGURATION")
        if source == "drive":
            folder = env.get("DRIVE_FOLDER_ID", "")
            if not isinstance(folder, str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", folder):
                raise GoogleError("INVALID_CONFIGURATION")
        else:
            query = env.get("GMAIL_INTAKE_QUERY", "")
            if (not isinstance(query, str) or len(query) > 1024 or any(ord(c) < 32 for c in query)
                    or not re.search(r"(?:^|\s)(?:subject|label|from|to|list|rfc822msgid):(?:\"[^\"]+\"|[^\s{}()]+)", query)
                    or re.search(r"\bOR\b|[{}]", query)):
                raise GoogleError("GMAIL_QUERY_REQUIRED")
        return client_id, secret, token, scope, account

    @property
    def configured(self):
        result = {}
        for source in ("drive", "gmail"):
            try:
                self._config(source)
                result[source] = True
            except GoogleError:
                result[source] = False
        return result

    def _response(self, method, url, *, limit=MAX_JSON_BYTES, **options):
        # All URLs are constructed internally. Never accept a returned download URL.
        allowed = (url == TOKEN and method == "POST") or (method == "GET" and (url.startswith(DRIVE + "/") or url.startswith(GMAIL + "/")))
        if not allowed:
            raise GoogleError("INVALID_CONFIGURATION")
        try:
            with self._client.stream(method, url, timeout=HTTP_TIMEOUT, follow_redirects=False, **options) as response:
                status = response.status_code
                # A filtered partial-field list can have no representation.
                # Treat only this read-only collection response as an empty page.
                if status == 204 and method == "GET" and url in (GMAIL + "/messages", DRIVE + "/files"):
                    return b"{}"
                if 300 <= status < 400:
                    raise GoogleError("UNEXPECTED_REDIRECT")
                if status != 200:
                    code = {401: "AUTH_REQUIRED", 403: "ACCESS_DENIED", 404: "SOURCE_UNAVAILABLE", 429: "RATE_LIMITED"}.get(status)
                    if url == TOKEN and status == 400:
                        code = "AUTH_REQUIRED"
                    raise GoogleError(code or ("SERVICE_UNAVAILABLE" if status >= 500 else "REQUEST_FAILED"))
                header = response.headers.get("content-length")
                if header is not None and (not header.isdecimal() or int(header) > limit):
                    raise GoogleError("RESPONSE_TOO_LARGE")
                content, size = [], 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > limit:
                        raise GoogleError("RESPONSE_TOO_LARGE")
                    content.append(chunk)
                return b"".join(content)
        except GoogleError:
            raise
        except (httpx.HTTPError, OSError, ValueError):
            raise GoogleError("NETWORK_ERROR") from None

    def _json(self, method, url, *, limit=MAX_JSON_BYTES, **options):
        data = self._response(method, url, limit=limit, **options)
        try:
            result = json.loads(data)
        except (ValueError, UnicodeError, RecursionError):
            raise GoogleError("INVALID_RESPONSE") from None
        if not isinstance(result, dict):
            raise GoogleError("INVALID_RESPONSE")
        return result

    def _headers(self, source):
        cached = self._tokens.get(source)
        if cached and cached[1] > time.monotonic() + 30:
            return {"Authorization": "Bearer " + cached[0]}
        client_id, secret, token, scope, _ = self._config(source)
        result = self._json("POST", TOKEN, limit=65536, data={"client_id": client_id, "client_secret": secret, "refresh_token": token, "grant_type": "refresh_token"})
        access, expiry = result.get("access_token"), result.get("expires_in")
        token_type = result.get("token_type", "Bearer")
        if (not isinstance(access, str) or not re.fullmatch(r"[A-Za-z0-9._~+/=\-]{1,8192}", access)
                or type(expiry) is not int or not 30 < expiry <= 86400
                or not isinstance(token_type, str) or token_type.casefold() != "bearer"):
            raise GoogleError("INVALID_RESPONSE")
        if result.get("scope") is not None and result["scope"] != scope:
            raise GoogleError("UNEXPECTED_SCOPE")
        self._tokens[source] = (access, time.monotonic() + expiry)
        return {"Authorization": "Bearer " + access}

    def _get(self, source, path, **options):
        base = DRIVE if source == "drive" else GMAIL
        return self._json("GET", base + path, headers=self._headers(source), **options)

    def _verify(self, source):
        if source in self._verified:
            return
        _, _, _, _, expected = self._config(source)
        if source == "drive":
            profile = self._get(source, "/about", params={"fields": "user(emailAddress)"})
            email = profile.get("user", {}).get("emailAddress") if isinstance(profile.get("user"), dict) else None
            folder = self._get(source, "/files/" + self._env["DRIVE_FOLDER_ID"], params={"fields": "id,mimeType,trashed", "supportsAllDrives": "true"})
            if (folder.get("id") != self._env["DRIVE_FOLDER_ID"] or folder.get("mimeType") != "application/vnd.google-apps.folder" or folder.get("trashed") is not False):
                raise GoogleError("FOLDER_UNAVAILABLE")
        else:
            profile = self._get(source, "/profile", params={"fields": "emailAddress"})
            email = profile.get("emailAddress")
        if not isinstance(email, str) or (expected and email.casefold() != expected.casefold()):
            raise GoogleError("ACCOUNT_MISMATCH")
        self._verified.add(source)

    def status(self):
        result = []
        for source in ("drive", "gmail"):
            configured, code = False, None
            try:
                self._config(source)
                configured = True
                self._verify(source)
                state = "ready"
            except GoogleError as error:
                code = error.code
                state = "not_configured" if code == "NOT_CONFIGURED" else "error"
            result.append({"source": source, "configured": configured, "state": state, "error": code})
        return result

    def _pages(self, source, path, params, key):
        entries, seen, cursor = [], set(), None
        for _ in range(MAX_PAGES):
            options = dict(params)
            if cursor:
                options["pageToken"] = cursor
            page = self._get(source, path, params=options)
            items = page.get(key, [])
            if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
                raise GoogleError("INVALID_RESPONSE")
            entries.extend(items)
            if len(entries) > MAX_ENTRIES:
                raise GoogleError("PAGINATION_LIMIT")
            cursor = page.get("nextPageToken")
            if not cursor:
                return entries
            if not isinstance(cursor, str) or len(cursor) > 2048 or cursor in seen:
                raise GoogleError("PAGINATION_LIMIT")
            seen.add(cursor)
        raise GoogleError("PAGINATION_LIMIT")

    def _drive_entries(self, parent):
        _identifier(parent)
        return self._pages("drive", "/files", {"q": "'" + parent + "' in parents and trashed=false", "pageSize": 50, "fields": "nextPageToken,files(" + _FILE_FIELDS + ")", "orderBy": "name", "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}, "files")

    def _drive_file(self, item, parent):
        file_id = _identifier(item.get("id"))
        name = _filename(item.get("name"))
        mime = _text(item.get("mimeType"), 255)
        size = _size(item.get("size", 0))
        parents = item.get("parents", [parent])
        if not isinstance(parents, list) or parent not in parents or item.get("trashed", False) is not False:
            raise GoogleError("SOURCE_CHANGED")
        revision = _digest([item.get("version"), item.get("modifiedTime"), item.get("md5Checksum"), name, mime, size])
        md5 = item.get("md5Checksum", "")
        if md5 and (not isinstance(md5, str) or not re.fullmatch(r"[a-fA-F0-9]{32}", md5)):
            raise GoogleError("INVALID_RESPONSE")
        return GoogleFile(file_id, name, mime, size, revision, parent_id=parent, md5=md5)

    def _package(self, source, external_id, claim_id, files, revision=""):
        files = tuple(files)
        code = None
        if not files:
            code = "EMPTY_SUBMISSION"
        elif len(files) > MAX_FILES:
            code = "TOO_MANY_FILES"
        elif len({item.name.casefold() for item in files}) != len(files):
            code = "UNSAFE_FILENAME"
        elif any(PurePosixPath(item.name).suffix.casefold() not in (".pdf", ".zip")
                 or item.mime_type.startswith("application/vnd.google-apps.") for item in files):
            code = "UNSUPPORTED_FILE_TYPE"
        elif any(item.size > MAX_FILE_BYTES for item in files):
            code = "FILE_TOO_LARGE"
        elif sum(item.size for item in files) > MAX_SUBMISSION_BYTES:
            code = "SUBMISSION_TOO_LARGE"
        return Submission(source, external_id, claim_id, _submission_version(files, revision), files, "unsupported" if code else "discovered", code)

    def _discover_drive(self):
        submissions = []
        root = self._env["DRIVE_FOLDER_ID"]
        for item in self._drive_entries(root):
            file_id = _identifier(item.get("id"))
            name = _text(item.get("name"), 255)
            claim_id = ""
            try:
                claim_id = _claim(name)
                if not claim_id:
                    continue
                if item.get("mimeType") == "application/vnd.google-apps.folder":
                    entries = self._drive_entries(file_id)
                    files = [self._drive_file(entry, file_id) for entry in entries]
                    submissions.append(self._package("drive", file_id, claim_id, files))
                else:
                    file = self._drive_file(item, root)
                    submissions.append(self._package("drive", file_id, claim_id, [file]))
            except GoogleError as error:
                if error.code in ("AUTH_REQUIRED", "ACCESS_DENIED", "RATE_LIMITED", "SERVICE_UNAVAILABLE", "NETWORK_ERROR"):
                    raise
                submissions.append(Submission("drive", file_id, claim_id, _digest([file_id, error.code]), (), "unsupported", error.code))
        return submissions

    def _gmail_message(self, message_id):
        return self._get("gmail", "/messages/" + _identifier(message_id), params={"format": "full", "fields": "id,internalDate,payload"})

    def _gmail_claim(self, message):
        payload = message.get("payload")
        if not isinstance(payload, dict):
            raise GoogleError("INVALID_RESPONSE")
        headers = payload.get("headers", [])
        if not isinstance(headers, list) or len(headers) > 200:
            raise GoogleError("INVALID_RESPONSE")
        subjects = [header.get("value") for header in headers if isinstance(header, dict) and str(header.get("name", "")).casefold() == "subject"]
        if len(subjects) != 1:
            raise GoogleError("AMBIGUOUS_CLAIM_ID")
        return _claim(_text(subjects[0], 1000))

    def _gmail_files(self, message):
        message_id = _identifier(message.get("id"))
        payload = message.get("payload")
        claim_id = self._gmail_claim(message)
        files, stack, part_count = [], [(payload, 0)], 0
        while stack:
            part, depth = stack.pop()
            part_count += 1
            if part_count > MAX_MIME_PARTS or depth > MAX_MIME_DEPTH or not isinstance(part, dict):
                raise GoogleError("INVALID_ATTACHMENT")
            children = part.get("parts", [])
            if not isinstance(children, list):
                raise GoogleError("INVALID_ATTACHMENT")
            stack.extend((child, depth + 1) for child in children)
            if not part.get("filename"):
                continue
            name = _filename(part["filename"])
            body = part.get("body")
            if not isinstance(body, dict):
                raise GoogleError("INVALID_ATTACHMENT")
            size = _size(body.get("size"))
            attachment_id = body.get("attachmentId", "")
            inline = body.get("data", "")
            if attachment_id:
                attachment_id = _attachment_id(attachment_id)
                inline = ""
            elif not isinstance(inline, str) or not inline or len(inline) > MAX_FILE_BYTES * 2:
                raise GoogleError("INVALID_ATTACHMENT")
            revision = _digest([message_id, part.get("partId"), size, name,
                               part.get("mimeType"), message.get("internalDate"), inline])
            files.append(GoogleFile(attachment_id or _text(part.get("partId", "inline"), 200), name, _text(part.get("mimeType"), 255), size, revision, message_id=message_id, inline_data=inline))
        attachment_claim = _claim(" ".join(file.name for file in files))
        if claim_id and attachment_claim and claim_id != attachment_claim:
            raise GoogleError("AMBIGUOUS_CLAIM_ID")
        return claim_id or attachment_claim, files

    def _discover_gmail(self):
        results = []
        messages = self._pages("gmail", "/messages", {"q": self._env["GMAIL_INTAKE_QUERY"], "maxResults": 50, "includeSpamTrash": "false", "fields": "nextPageToken,messages(id),resultSizeEstimate"}, "messages")
        for item in messages:
            message_id = _identifier(item.get("id"))
            claim_id = ""
            try:
                message = self._gmail_message(message_id)
                if message.get("id") != message_id:
                    raise GoogleError("INVALID_RESPONSE")
                claim_id = self._gmail_claim(message)
                claim_id, files = self._gmail_files(message)
                results.append(self._package("gmail", message_id, claim_id, files))
            except GoogleError as error:
                if error.code in ("AUTH_REQUIRED", "ACCESS_DENIED", "RATE_LIMITED", "SERVICE_UNAVAILABLE", "NETWORK_ERROR"):
                    raise
                results.append(Submission("gmail", message_id, claim_id, _digest([message_id, error.code]), (), "unsupported", error.code))
        return results

    def discover(self):
        self.errors = {}
        results = []
        for source in ("drive", "gmail"):
            try:
                self._config(source)
                self._verify(source)
                results.extend(self._discover_drive() if source == "drive" else self._discover_gmail())
            except GoogleError as error:
                if error.code != "NOT_CONFIGURED":
                    self.errors[source] = error.code
        return results

    def _drive_current(self, file):
        item = self._get("drive", "/files/" + _identifier(file.external_id), params={"fields": _FILE_FIELDS, "supportsAllDrives": "true"})
        current = self._drive_file(item, file.parent_id)
        if current.external_id != file.external_id or current.version != file.version:
            raise GoogleError("SOURCE_CHANGED")

    def _drive_snapshot(self, submission):
        if len(submission.files) == 1 and submission.external_id == submission.files[0].external_id:
            return
        current = [self._drive_file(item, submission.external_id) for item in self._drive_entries(submission.external_id)]
        if _submission_version(current) != submission.version:
            raise GoogleError("SOURCE_CHANGED")

    @staticmethod
    def _decode(data):
        if not isinstance(data, str) or len(data) > ((MAX_FILE_BYTES + 2) // 3) * 4 or not re.fullmatch(r"[A-Za-z0-9_-]*={0,2}", data):
            raise GoogleError("INVALID_ATTACHMENT")
        try:
            return base64.b64decode(data + "=" * (-len(data) % 4), altchars=b"-_", validate=True)
        except (ValueError, TypeError):
            raise GoogleError("INVALID_ATTACHMENT") from None

    def download(self, submission):
        if not isinstance(submission, Submission) or submission.source not in ("drive", "gmail") or submission.state != "discovered" or submission.error:
            raise GoogleError("INVALID_SUBMISSION")
        checked = self._package(submission.source, submission.external_id, submission.claim_id, submission.files)
        if checked.error:
            raise GoogleError(checked.error)
        if checked.version != submission.version:
            raise GoogleError("INVALID_SUBMISSION")
        self._config(submission.source)
        self._verify(submission.source)
        files = submission.files
        if submission.source == "drive":
            self._drive_snapshot(submission)
        else:
            claim_id, files = self._gmail_files(self._gmail_message(submission.external_id))
            if claim_id != submission.claim_id or _submission_version(files) != submission.version:
                raise GoogleError("SOURCE_CHANGED")
        result, total = {}, 0
        for file in files:
            _filename(file.name)
            if submission.source == "drive":
                self._drive_current(file)
                content = self._response("GET", DRIVE + "/files/" + _identifier(file.external_id), headers=self._headers("drive"), params={"alt": "media", "supportsAllDrives": "true"}, limit=MAX_FILE_BYTES)
                self._drive_current(file)
                if file.md5 and hashlib.md5(content, usedforsecurity=False).hexdigest().casefold() != file.md5.casefold():
                    raise GoogleError("SOURCE_CHANGED")
            else:
                if file.inline_data:
                    content = self._decode(file.inline_data)
                else:
                    attachment = self._get("gmail", "/messages/" + _identifier(file.message_id) + "/attachments/" + _attachment_id(file.external_id), limit=((MAX_FILE_BYTES + 2) // 3) * 4 + 4096)
                    content = self._decode(attachment.get("data"))
                    if _size(attachment.get("size")) != file.size:
                        raise GoogleError("SOURCE_CHANGED")
            if len(content) > MAX_FILE_BYTES:
                raise GoogleError("FILE_TOO_LARGE")
            if len(content) != file.size:
                raise GoogleError("SOURCE_CHANGED")
            total += len(content)
            if total > MAX_SUBMISSION_BYTES:
                raise GoogleError("SUBMISSION_TOO_LARGE")
            result[file.name] = content
        if submission.source == "drive":
            self._drive_snapshot(submission)
        return result
