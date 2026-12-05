"""Small read-only Google HTTP boundary with a bounded, credential-scoped cache."""
import hashlib
import json
import threading
import time
from collections import OrderedDict, Counter
from copy import deepcopy

import requests

from .auth import Account, SetupError


class YouTubeAPI:
    resources = frozenset({"channels", "videos", "playlistItems", "search", "commentThreads"})

    def __init__(self, account=None, session=None, clock=time.monotonic):
        self.account = account or Account()
        self.session = session or requests.Session()
        self.clock = clock
        self.lock = threading.RLock()
        self.cache = OrderedDict()
        self.calls = Counter()
        self.cache_hits = 0

    def status(self):
        with self.lock:
            return {**self.account.status(), "googleRequestsThisProcess": dict(self.calls),
                    "cacheHitsThisProcess": self.cache_hits, "cacheTtlSeconds": 300}

    def get_data(self, resource, params, *, owner=False):
        if resource not in self.resources:
            raise ValueError("Unsupported YouTube Data API resource.")
        return self._get(resource, "https://www.googleapis.com/youtube/v3/" + resource, params, owner)

    def get_report(self, params):
        if params.get("ids") != "channel==MINE":
            raise ValueError("Analytics must use the authorized channel.")
        return self._get("reports", "https://youtubeanalytics.googleapis.com/v2/reports", params, True)

    def _get(self, resource, url, params, owner):
        with self.lock:
            # Resolve the credential before the cache, including after logout or account switch.
            public_key = None if owner else self.account.api_key()
            headers = {"Accept": "application/json"}
            if public_key:
                headers["X-Goog-Api-Key"] = public_key
                identity = "key:" + hashlib.sha256(public_key.encode()).hexdigest()
            elif owner or self.account.token_file.exists():
                access, identity = self.account.bearer()
                headers["Authorization"] = "Bearer " + access
                identity = "oauth:" + identity
            else:
                raise SetupError("Configure YOUTUBE_API_KEY for public research, or run youtube-studio-mcp login for channel access.")
            key = (identity, resource, json.dumps(params, sort_keys=True))
            cached = self.cache.get(key)
            if cached and self.clock() - cached[0] < 300:
                self.cache_hits += 1
                return deepcopy(cached[1])
            self.calls[resource] += 1
            try:
                response = self.session.get(url, params=params, headers=headers, timeout=(5, 25), allow_redirects=False)
            except requests.RequestException:
                raise SetupError("Could not reach Google's API. Check your network and try again.") from None
            if response.status_code != 200:
                raise SetupError(self._error(response))
            try:
                result = response.json()
                if not isinstance(result, dict):
                    raise ValueError
            except ValueError:
                raise SetupError("Google returned an unreadable response.") from None
            self.cache[key] = (self.clock(), result)
            self.cache.move_to_end(key)
            if len(self.cache) > 128:
                self.cache.popitem(last=False)
            return deepcopy(result)

    @staticmethod
    def _error(response):
        try:
            error = response.json()["error"]
            reasons = {x.get("reason") for x in error.get("errors", [])}
            reasons.update(x.get("reason") for x in error.get("details", []))
        except (ValueError, TypeError, KeyError, AttributeError):
            reasons = set()
        if reasons & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"} or response.status_code == 429:
            return "Google's quota or rate limit was reached. Check the project Quotas page before retrying."
        if "commentsDisabled" in reasons:
            return "Comments are disabled for this video."
        if reasons & {"accessNotConfigured", "SERVICE_DISABLED"}:
            return "Enable the required YouTube API in the Google Cloud project that issued this credential."
        if reasons & {"keyInvalid", "API_KEY_INVALID", "API_KEY_SERVICE_BLOCKED"}:
            return "Check your YouTube Data API key and its API restrictions in Google Cloud."
        if response.status_code in (401, 403):
            return "Google denied access. Check API enablement, the selected channel, OAuth scopes and account permissions."
        if response.status_code == 404:
            return "The requested YouTube resource is missing or unavailable to this account."
        return f"Google returned HTTP {response.status_code}. Check the tool arguments and the report's availability."
