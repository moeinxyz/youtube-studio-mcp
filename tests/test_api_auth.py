"""Offline coverage of Google request boundaries, account changes and desktop OAuth."""
import json
import os
import stat
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import requests
from google.oauth2.credentials import Credentials

from youtube_studio_mcp.api import YouTubeAPI
from youtube_studio_mcp.auth import Account, SCOPES, SetupError


def reply(code=200, body=None):
    response = Mock(status_code=code)
    response.json.return_value = {"items": []} if body is None else body
    return response


def grant(label, scopes=SCOPES):
    expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)
    return Credentials(
        token=f"fixture-access-{label}", refresh_token=f"fixture-refresh-{label}",
        client_id="fixture-client", client_secret="fixture-client-secret",
        token_uri="https://oauth2.googleapis.com/token", scopes=scopes, granted_scopes=scopes, expiry=expiry,
    )


class AccountAndApiTest(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"YOUTUBE_API_KEY": ""}))
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.client = self.folder / "desktop.json"
        self.client.write_text(json.dumps({"installed": {
            "client_id": "fixture-client", "client_secret": "fixture-client-secret",
            "redirect_uris": ["http://localhost"],
            "auth_uri": "https://example.invalid/ignored", "token_uri": "https://example.invalid/ignored",
        }}))
        self.account = Account(self.folder / "profile")
        self.session = Mock(spec=requests.Session)
        self.session.get.return_value = reply()
        self.clock = 0
        self.api = YouTubeAPI(self.account, self.session, lambda: self.clock)

    def sign_in(self, label, scopes=SCOPES):
        with patch("youtube_studio_mcp.auth.InstalledAppFlow.from_client_config") as factory:
            flow = factory.return_value
            flow.run_local_server.return_value = grant(label, scopes)
            self.account.login(self.client)
            config = factory.call_args.args[0]["installed"]
            self.assertEqual(config["auth_uri"], "https://accounts.google.com/o/oauth2/v2/auth")
            self.assertEqual(config["token_uri"], "https://oauth2.googleapis.com/token")
            self.assertEqual(set(factory.call_args.kwargs["scopes"]), set(SCOPES))
            self.assertTrue(factory.call_args.kwargs["autogenerate_code_verifier"])
            self.assertEqual(flow.run_local_server.call_args.kwargs["host"], "127.0.0.1")
            self.assertEqual(flow.run_local_server.call_args.kwargs["port"], 0)
            self.assertIsNone(flow.run_local_server.call_args.kwargs["authorization_prompt_message"])
            self.assertIn("select_account", flow.run_local_server.call_args.kwargs["prompt"].split())

    def test_saved_grant_logout_and_switch_cannot_read_prior_cache(self):
        self.sign_in("first")
        self.assertEqual(stat.S_IMODE(self.account.token_file.stat().st_mode), 0o600)
        self.assertEqual(list(self.account.root.glob(".oauth-*")), [])
        # A fresh Account, analogous to an independently started MCP server.
        reopened = Account(self.account.root)
        self.assertEqual(reopened.bearer()[0], "fixture-access-first")
        self.assertTrue(reopened.status()["ownerTokenSaved"])
        self.session.get.return_value = reply(body={"items": [{"id": "first-channel"}]})
        query = {"mine": "true", "part": "snippet"}
        first = self.api.get_data("channels", query, owner=True)
        self.assertEqual(first, self.api.get_data("channels", query, owner=True))
        self.assertEqual(self.session.get.call_count, 1)

        with patch("youtube_studio_mcp.auth.requests.post", return_value=reply()) as revoke:
            reopened.logout()
        self.assertEqual(revoke.call_args.args[0], "https://oauth2.googleapis.com/revoke")
        self.assertFalse(revoke.call_args.kwargs["allow_redirects"])
        self.assertFalse(self.account.token_file.exists())
        with self.assertRaises(SetupError):
            self.api.get_data("channels", query, owner=True)
        self.sign_in("second")
        self.session.get.return_value = reply(body={"items": [{"id": "second-channel"}]})
        second = self.api.get_data("channels", query, owner=True)
        self.assertEqual(second["items"][0]["id"], "second-channel")
        self.assertEqual(self.session.get.call_count, 2)
        self.assertEqual(self.session.get.call_args.kwargs["headers"]["Authorization"], "Bearer fixture-access-second")
        self.assertNotIn("fixture-", json.dumps(self.api.status()))

    def test_scope_rejection_and_failed_revocation_preserve_original_grant(self):
        self.sign_in("first")
        original = self.account.token_file.read_bytes()
        with self.assertRaises(SetupError):
            self.sign_in("overbroad", (*SCOPES, "https://www.googleapis.com/auth/youtube.upload"))
        self.assertEqual(original, self.account.token_file.read_bytes())
        with patch("youtube_studio_mcp.auth.requests.post", side_effect=requests.Timeout("fixture-secret")):
            with self.assertRaises(SetupError) as caught:
                self.account.logout()
        self.assertNotIn("fixture-secret", str(caught.exception))
        self.assertEqual(original, self.account.token_file.read_bytes())

    def test_public_and_private_routes_choose_credentials_before_network(self):
        self.account.root.mkdir()
        (self.account.root / ".env").write_text("YOUTUBE_API_KEY=fixture-public-key\n")
        self.api.get_data("videos", {"id": "example"})
        call = self.session.get.call_args
        self.assertEqual(call.args, ("https://www.googleapis.com/youtube/v3/videos",))
        self.assertNotIn("Authorization", call.kwargs["headers"])
        self.assertEqual(call.kwargs["headers"]["X-Goog-Api-Key"], "fixture-public-key")
        self.assertNotIn("key", call.kwargs["params"])
        self.assertFalse(call.kwargs["allow_redirects"])
        with self.assertRaises(SetupError):
            self.api.get_data("channels", {"mine": "true"}, owner=True)
        with self.assertRaises(SetupError):
            self.api.get_report({"ids": "channel==MINE"})
        for bad_resource in ("../videos", "https://example.invalid", "videos/insert"):
            with self.assertRaises(ValueError):
                self.api.get_data(bad_resource, {})
        with self.assertRaises(ValueError):
            self.api.get_report({"ids": "channel==other"})
        self.assertEqual(self.session.get.call_count, 1)
        self.sign_in("same-account")
        self.api.get_data("videos", {"id": "example"}, owner=True)
        self.assertEqual(self.session.get.call_count, 2)
        self.assertEqual(self.session.get.call_args.kwargs["headers"]["Authorization"], "Bearer fixture-access-same-account")
        self.assertNotIn("fixture-public-key", str(self.session.get.call_args))
        self.api.get_report({"ids": "channel==MINE"})
        self.assertEqual(self.session.get.call_args.args, ("https://youtubeanalytics.googleapis.com/v2/reports",))
        self.session.post.assert_not_called()
        self.session.patch.assert_not_called()
        self.session.delete.assert_not_called()

    def test_upstream_failures_do_not_leak_secrets_or_cache_failure(self):
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": "fixture-secret"}):
            for code, reason, expected in [(302, "redirect", "302"), (403, "quotaExceeded", "quota"),
                                           (403, "commentsDisabled", "comments"), (403, "SERVICE_DISABLED", "enable")]:
                with self.subTest(code=code, reason=reason):
                    self.session.get.return_value = reply(code, {"error": {
                        "message": "sensitive user or API key fixture-secret", "details": [{"reason": reason}],
                    }})
                    with self.assertRaises(SetupError) as caught:
                        self.api.get_data("channels", {})
                    self.assertIn(expected, str(caught.exception).lower())
                    self.assertNotIn("fixture-secret", str(caught.exception))
                    self.assertFalse(self.session.get.call_args.kwargs["allow_redirects"])
            self.session.get.side_effect = requests.ConnectionError("GET ?key=fixture-secret")
            with self.assertRaises(SetupError) as caught:
                self.api.get_data("channels", {})
            self.assertNotIn("fixture-secret", str(caught.exception))
            self.assertEqual(self.api.status()["googleRequestsThisProcess"], {"channels": 5})
            self.assertEqual(self.api.status()["cacheHitsThisProcess"], 0)

    def test_cache_bound_expiry_isolation_and_result_copy(self):
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": "fixture-A"}):
            self.session.get.return_value = reply(body={"items": [{"id": "original"}]})
            result = self.api.get_data("videos", {"id": "one"})
            result["items"].clear()
            self.assertEqual(self.api.get_data("videos", {"id": "one"})["items"][0]["id"], "original")
            self.clock = 301
            self.api.get_data("videos", {"id": "one"})
            self.assertEqual(self.session.get.call_count, 2)
            with patch.dict(os.environ, {"YOUTUBE_API_KEY": "fixture-B"}):
                self.api.get_data("videos", {"id": "one"})
                self.assertEqual(self.session.get.call_count, 3)
            for i in range(129):
                self.api.get_data("videos", {"id": str(i)})
            self.assertLessEqual(len(self.api.cache), 128)
            self.api.get_data("videos", {"id": "one"})
            self.assertEqual(self.api.status()["googleRequestsThisProcess"]["videos"], 133)
            self.assertNotIn("fixture-", str(self.api.cache.keys()))
