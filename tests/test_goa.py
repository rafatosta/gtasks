import unittest
from unittest.mock import Mock

from gi.repository import GLib

from gtasks.auth.goa import GoaAuthProvider


class GoaAuthProviderTest(unittest.TestCase):
    def test_only_google_accounts_with_calendar_enabled_are_listed(self):
        def account(identity, disabled=None):
            properties = {
                "ProviderType": GLib.Variant("s", "google"),
                "PresentationIdentity": GLib.Variant("s", identity),
            }
            if disabled is not None:
                properties["CalendarDisabled"] = GLib.Variant("b", disabled)
            return {
                "org.gnome.OnlineAccounts.Account": properties,
                "org.gnome.OnlineAccounts.OAuth2Based": {},
            }

        objects = {
            "/accounts/enabled": account("enabled@example.com", False),
            "/accounts/disabled": account("disabled@example.com", True),
            "/accounts/legacy": account("legacy@example.com"),
        }
        connection = Mock()
        connection.call_sync.return_value.unpack.return_value = (objects,)
        provider = GoaAuthProvider()
        provider._connection = Mock(return_value=connection)

        self.assertEqual(
            [account.identity for account in provider.list_accounts()],
            ["enabled@example.com", "legacy@example.com"],
        )


if __name__ == "__main__":
    unittest.main()
