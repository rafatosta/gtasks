"""OAuth desktop authorization and Secret Service token storage."""
import base64
from contextlib import closing
from dataclasses import replace
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3
from threading import Lock
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from gtasks.i18n import _
from gtasks.models.google_account import GoogleAccount


TASKS_SCOPE = "https://www.googleapis.com/auth/tasks"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USER_URL = "https://openidconnect.googleapis.com/v1/userinfo"


class BrowserAuthError(RuntimeError):
    pass


class Keyring:
    def __init__(self):
        try:
            import gi
            gi.require_version("Secret", "1")
            from gi.repository import GLib, Secret
        except (ImportError, ValueError):
            raise BrowserAuthError(_("The system keyring is unavailable.")) from None
        self.api = Secret
        self.keyring_error = GLib.Error
        self.schema = Secret.Schema.new(
            "io.github.rafatosta.gtasks.Google", Secret.SchemaFlags.NONE,
            {"account": Secret.SchemaAttributeType.STRING},
        )

    def load(self, key):
        try:
            return self.api.password_lookup_sync(self.schema, {"account": key}, None)
        except self.keyring_error:
            raise BrowserAuthError(_("The system keyring is unavailable.")) from None

    def save(self, key, token):
        try:
            stored = self.api.password_store_sync(
                self.schema, {"account": key}, self.api.COLLECTION_DEFAULT,
                "GTasks · Google", token, None,
            )
        except self.keyring_error:
            stored = False
        if not stored:
            raise BrowserAuthError(_("The system keyring is unavailable."))

    def remove(self, key):
        try:
            self.api.password_clear_sync(self.schema, {"account": key}, None)
        except self.keyring_error:
            raise BrowserAuthError(_("The system keyring is unavailable.")) from None


def parse_desktop_client(config):
    installed = config["installed"]
    client = {key: installed[key] for key in ("client_id", "client_secret")}
    if not all(isinstance(value, str) and value.strip() == value and value for value in client.values()):
        raise ValueError("Invalid Google desktop OAuth client")
    if not client["client_id"].endswith(".apps.googleusercontent.com"):
        raise ValueError("Invalid Google desktop OAuth client ID")
    return client


def oauth_client():
    override = os.environ.get("GTASKS_GOOGLE_OAUTH_CONFIG")
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    paths = [Path(override)] if override else [
        config_home / "gtasks/google-oauth.json", Path(__file__).with_name("google-oauth.json"),
    ]
    for path in paths:
        if not path.is_file():
            continue
        try:
            return parse_desktop_client(json.loads(path.read_text()))
        except (OSError, KeyError, TypeError, ValueError):
            raise BrowserAuthError(_("Choose a valid Google desktop OAuth configuration.")) from None
    return None


def _google_json(url, *, data=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    body = urlencode(data).encode() if data is not None else None
    try:
        with urlopen(Request(url, data=body, headers=headers), timeout=20) as response:
            result = json.load(response)
        if not isinstance(result, dict):
            raise ValueError
        return result
    except HTTPError as error:
        if error.code in (400, 401, 403):
            raise BrowserAuthError(_("Google authorization failed. Connect the account again.")) from None
        raise BrowserAuthError(_("Could not connect to Google.")) from None
    except (URLError, OSError, ValueError):
        raise BrowserAuthError(_("Could not connect to Google.")) from None


def browser_code(client_id, open_uri, cancelled):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(2)
            super().setup()

        def log_message(self, *_args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            states = params.get("state", [])
            valid = (self.headers.get("Host") == host and url.path == "/oauth/callback"
                     and len(states) == 1 and hmac.compare_digest(states[0].encode(), state.encode()))
            if valid:
                result.update(params)
            body = (_("Return to GTasks to finish signing in.") if valid
                    else _("This Google sign-in request is invalid.")).encode()
            self.send_response(200 if valid else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 0.25
        host = f"127.0.0.1:{server.server_port}"
        redirect = f"http://{host}/oauth/callback"
        query = urlencode({
            "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
            "scope": f"openid email {TASKS_SCOPE}", "state": state, "access_type": "offline",
            "prompt": "consent select_account", "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        open_uri("https://accounts.google.com/o/oauth2/v2/auth?" + query)
        deadline = time.monotonic() + 180
        while not result and not cancelled() and time.monotonic() < deadline:
            server.handle_request()
    codes = result.get("code", [])
    if len(codes) != 1 or "error" in result or cancelled():
        raise BrowserAuthError(_("Google sign-in was canceled or could not finish."))
    return codes[0], redirect, verifier


class BrowserAuthProvider:
    def __init__(self, database, open_uri, keyring=Keyring):
        self.database = database
        self.open_uri = open_uri
        self.keyring = keyring
        self.lock = Lock()
        self.tokens = {}
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS browser_google_accounts (
                subject TEXT PRIMARY KEY, account_id TEXT NOT NULL, email TEXT NOT NULL,
                client_id TEXT NOT NULL, active INTEGER NOT NULL
            )""")

    def connect(self):
        return sqlite3.connect(self.database)

    def configured(self):
        try:
            return oauth_client() is not None
        except BrowserAuthError:
            return False

    def records(self):
        with closing(self.connect()) as db:
            return db.execute(
                "SELECT subject, account_id, email, client_id, active FROM browser_google_accounts"
            ).fetchall()

    def accounts(self):
        return [GoogleAccount(id, email, subject) for subject, id, email, _, active
                in self.records() if active]

    def sign_in(self, goa_accounts, cancelled):
        client = oauth_client()
        if client is None:
            raise BrowserAuthError(_("Google browser sign-in is not configured."))
        ring = self.keyring()
        code, redirect, verifier = browser_code(client["client_id"], self.open_uri, cancelled)
        tokens = _google_json(TOKEN_URL, data={
            **client, "code": code, "redirect_uri": redirect, "code_verifier": verifier,
            "grant_type": "authorization_code",
        })
        access, refresh = tokens.get("access_token"), tokens.get("refresh_token")
        scopes = tokens.get("scope", "")
        if not access or not refresh or (scopes and TASKS_SCOPE not in scopes.split()):
            raise BrowserAuthError(_("Allow Google Tasks access to connect the account."))
        identity = _google_json(USER_URL, token=access)
        subject, email = identity.get("sub"), identity.get("email")
        if not isinstance(subject, str) or not isinstance(email, str) or identity.get("email_verified") is not True:
            raise BrowserAuthError(_("Google did not return a verified account identity."))
        if cancelled():
            return
        with self.lock:
            old = next((row for row in self.records() if row[0] == subject), None)
            existing = next((a.id for a in goa_accounts if a.identity.casefold() == email.casefold()), None)
            id = old[1] if old else existing or f"oauth:{subject}"
            ring.save(f'{client["client_id"]}:{subject}', refresh)
            with closing(self.connect()) as db, db:
                db.execute("""INSERT INTO browser_google_accounts VALUES (?, ?, ?, ?, 1)
                    ON CONFLICT(subject) DO UPDATE SET
                        email = excluded.email, client_id = excluded.client_id, active = 1""",
                           (subject, id, email, client["client_id"]))
            self.tokens.pop(subject, None)
            if old and old[3] != client["client_id"]:
                ring.remove(f"{old[3]}:{subject}")

    def disconnect(self, subject):
        with self.lock:
            with closing(self.connect()) as db, db:
                row = db.execute(
                    "SELECT client_id FROM browser_google_accounts WHERE subject = ? AND active = 1",
                    (subject,),
                ).fetchone()
                if row:
                    self.keyring().remove(f"{row[0]}:{subject}")
                    db.execute("UPDATE browser_google_accounts SET active = 0 WHERE subject = ?", (subject,))
            self.tokens.pop(subject, None)

    def get_access_token(self, account):
        subject = account.object_path
        with self.lock:
            record = next((row for row in self.records() if row[0] == subject and row[4]), None)
            client = oauth_client()
            if not record or client is None or record[3] != client["client_id"]:
                raise BrowserAuthError(_("Google authorization failed. Connect the account again."))
            token, expiry = self.tokens.get(subject, ("", 0))
            if time.monotonic() < expiry:
                return token
            ring = self.keyring()
            key = f"{record[3]}:{subject}"
            refresh = ring.load(key)
            if not refresh:
                raise BrowserAuthError(_("Google authorization failed. Connect the account again."))
            response = _google_json(TOKEN_URL, data={
                **client, "refresh_token": refresh, "grant_type": "refresh_token",
            })
            token = response.get("access_token")
            if not token:
                raise BrowserAuthError(_("Google authorization failed. Connect the account again."))
            if response.get("refresh_token"):
                ring.save(key, response["refresh_token"])
            self.tokens[subject] = (token, time.monotonic() + max(0, int(response.get("expires_in", 0)) - 60))
            return token

    def merge(self, goa_accounts, goa):
        records = self.records()
        aliases = {email.casefold(): id for _, id, email, _, _ in records}
        routes = {account.id: (account, self) for account in self.accounts()}
        for account in goa_accounts:
            id = aliases.get(account.identity.casefold(), account.id)
            routes.setdefault(id, (replace(account, id=id), goa))
        return list(routes.values())
