import base64
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

from gtasks.auth.browser import BrowserAuthProvider, TASKS_SCOPE, browser_code
from gtasks.models.google_account import GoogleAccount


class BrowserOAuthTest(unittest.TestCase):
    def test_loopback_validates_state_and_uses_pkce(self):
        seen = {}
        statuses = []
        threads = []

        def open_browser(url):
            seen.update({key: values[0] for key, values in parse_qs(urlsplit(url).query).items()})

            def callback():
                for state in ("invalid", seen["state"]):
                    callback_url = seen["redirect_uri"] + "?" + urlencode({"code": "example", "state": state})
                    try:
                        with urlopen(callback_url, timeout=3) as reply:
                            statuses.append(reply.status)
                    except HTTPError as error:
                        statuses.append(error.code)

            worker = Thread(target=callback)
            worker.start()
            threads.append(worker)

        code, redirect, verifier = browser_code("desktop-client", open_browser, lambda: False)
        for thread in threads:
            thread.join(timeout=4)
        self.assertEqual(statuses, [400, 200])
        self.assertEqual(code, "example")
        self.assertEqual(redirect, seen["redirect_uri"])
        self.assertEqual(seen["code_challenge_method"], "S256")
        self.assertEqual(seen["code_challenge"], base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode())
        self.assertIn(TASKS_SCOPE, seen["scope"].split())

    def test_browser_login_preserves_goa_identity_and_keeps_tokens_in_keyring(self):
        goa_account = GoogleAccount("goa-42", "test@example.org", "/goa/42")
        goa = Mock()
        ring = Mock()
        ring.load.return_value = "private-refresh-token"
        with TemporaryDirectory() as folder:
            database = Path(folder) / "test.db"
            with patch("gtasks.auth.browser.oauth_client", return_value={
                    "client_id": "example.apps.googleusercontent.com", "client_secret": "desktop"}), \
                 patch("gtasks.auth.browser.browser_code", return_value=("code", "redirect", "verifier")), \
                 patch("gtasks.auth.browser._google_json", side_effect=[
                    {"access_token": "private-access-token", "refresh_token": "private-refresh-token",
                     "scope": TASKS_SCOPE},
                    {"sub": "stable-subject", "email": "test@example.org", "email_verified": True},
                    {"access_token": "refreshed", "expires_in": 3600},
                 ]) as http:
                provider = BrowserAuthProvider(database, Mock(), keyring=lambda: ring)
                provider.sign_in([goa_account], lambda: False)
                ring.save.assert_called_once_with(
                    "example.apps.googleusercontent.com:stable-subject", "private-refresh-token")
                self.assertNotIn(b"private-refresh-token", database.read_bytes())
                restarted = BrowserAuthProvider(database, Mock(), keyring=lambda: ring)
                (account, auth), = restarted.merge([goa_account], goa)
                self.assertEqual(account.source, goa_account.source)
                self.assertIs(auth, restarted)
                self.assertEqual(auth.get_access_token(account), "refreshed")
                self.assertEqual(auth.get_access_token(account), "refreshed")
                self.assertEqual(http.call_count, 3)
                restarted.disconnect(account.object_path)
                self.assertEqual(restarted.merge([goa_account], goa), [(goa_account, goa)])
                ring.remove.assert_called_once_with("example.apps.googleusercontent.com:stable-subject")
