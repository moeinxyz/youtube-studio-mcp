"""Desktop OAuth and local configuration. Nothing prompts inside an MCP request."""
import hashlib
import json
import logging
import os
import tempfile
from pathlib import Path

import requests
from dotenv import dotenv_values
from filelock import FileLock
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow


SCOPES = (
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)


class SetupError(RuntimeError):
    """A message suitable for the terminal or an MCP error."""


def config_dir():
    explicit = os.environ.get("YOUTUBE_STUDIO_MCP_CONFIG_DIR")
    if explicit:
        return Path(explicit).expanduser()
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "youtube-studio-mcp"


class Account:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else config_dir()
        self.token_file = self.root / "token.json"

    def api_key(self):
        return os.environ.get("YOUTUBE_API_KEY") or dotenv_values(
            self.root / ".env", interpolate=False
        ).get("YOUTUBE_API_KEY")

    def status(self):
        return {"publicApiKeyConfigured": bool(self.api_key()), "ownerTokenSaved": self.token_file.is_file(),
                "requestedScopes": list(SCOPES),
                "note": "Presence is checked locally. Call get_channel() to verify which channel authorized access."}

    def _lock(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        return FileLock(str(self.root / "auth.lock"), timeout=30, mode=0o600)

    def _save(self, credentials):
        fd, name = tempfile.mkstemp(dir=self.root, prefix=".oauth-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                file.write(credentials.to_json())
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, self.token_file)
        finally:
            Path(name).unlink(missing_ok=True)

    def login(self, path):
        try:
            config = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))["installed"]
            # Use only Google's service URLs. The downloaded file supplies client identity.
            installed = {k: config[k] for k in ("client_id", "client_secret", "redirect_uris")}
        except (OSError, ValueError, KeyError, TypeError):
            raise SetupError("Select the downloaded Google Cloud Desktop app OAuth client JSON.") from None
        installed.update(auth_uri="https://accounts.google.com/o/oauth2/v2/auth",
                         token_uri="https://oauth2.googleapis.com/token")
        flow = InstalledAppFlow.from_client_config({"installed": installed}, scopes=SCOPES,
                                                  autogenerate_code_verifier=True)
        # The SDK's loopback handler logs the callback URL, including its authorization code, at INFO.
        logger = logging.getLogger("google_auth_oauthlib.flow")
        previous_level = logger.level
        logger.setLevel(max(logger.getEffectiveLevel(), logging.WARNING))
        try:
            creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=300,
                                          authorization_prompt_message=None,
                                          prompt="select_account consent", access_type="offline")
        except Exception:
            raise SetupError("Google sign-in did not finish. Check the test user, Desktop client and loopback callback, then run login again.") from None
        finally:
            logger.setLevel(previous_level)
        if set(creds.granted_scopes or creds.scopes or ()) != set(SCOPES) or not creds.refresh_token:
            raise SetupError("Google did not grant exactly the two read-only scopes with offline access. Run login again with a dedicated Desktop client.")
        with self._lock():
            self._save(creds)

    def bearer(self):
        if not self.token_file.is_file():
            raise SetupError("Owner OAuth is required. Run youtube-studio-mcp login --client-secrets PATH on this computer.")
        with self._lock():
            try:
                info = json.loads(self.token_file.read_text(encoding="utf-8"))
                if not isinstance(info, dict) or not all(isinstance(info.get(k), str) and info[k]
                        for k in ("refresh_token", "client_id", "client_secret")):
                    raise SetupError("The saved Google grant is incomplete. Run login again.")
                if set(info.get("scopes", ())) != set(SCOPES):
                    raise SetupError("Sign in again using this application's two read-only scopes.")
                creds = Credentials.from_authorized_user_info(info)
                if not creds.valid:
                    creds.refresh(Request())
                    if creds.granted_scopes and set(creds.granted_scopes) != set(SCOPES):
                        raise SetupError("The granted Google scopes changed. Run login again.")
                    self._save(creds)
            except (ValueError, TypeError, KeyError, OSError, GoogleAuthError):
                raise SetupError("Could not load or refresh the Google grant. Check network access and rerun login if the grant expired.") from None
            return creds.token, hashlib.sha256(creds.refresh_token.encode()).hexdigest()

    def logout(self):
        if not self.token_file.exists():
            return
        with self._lock():
            try:
                token = json.loads(self.token_file.read_text(encoding="utf-8"))["refresh_token"]
                response = requests.post("https://oauth2.googleapis.com/revoke", data={"token": token},
                                         timeout=20, allow_redirects=False)
                payload = response.json() if response.status_code == 400 else {}
                already_invalid = isinstance(payload, dict) and payload.get("error") == "invalid_token"
                if response.status_code != 200 and not already_invalid:
                    raise SetupError("Google did not confirm revocation. Retry logout or revoke access through your Google Account.")
                self.token_file.unlink()
            except (OSError, ValueError, KeyError, TypeError, requests.RequestException):
                raise SetupError("Could not confirm the revocation and finish logout. Retry or revoke access in your Google Account.") from None
