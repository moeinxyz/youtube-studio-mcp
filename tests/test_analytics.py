"""Exercise the MCP schemas and report combinations without Google credentials."""

import asyncio

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from youtube_studio_mcp.analytics import register

DATES = {"start_date": "2025-02-01", "end_date": "2025-02-28"}
VIDEO = "dQw4w9WgXcQ"


class Reports:
    def __init__(self):
        self.calls = []
        self.response = {"columnHeaders": []}

    def get_report(self, params):
        self.calls.append(params.copy())
        return self.response


@pytest.fixture
def desk():
    api = Reports()
    mcp = FastMCP("owner-reports")
    register(mcp, api)

    def call(name, **arguments):
        _, structured = asyncio.run(mcp.call_tool(name, {**DATES, **arguments}))
        return structured

    return api, call


def test_channel_totals_and_daily(desk):
    api, call = desk
    result = call("get_channel_analytics")
    assert result["rows"] == []
    assert api.calls[-1]["ids"] == "channel==MINE"
    assert api.calls[-1]["startDate"] == DATES["start_date"]
    assert "dimensions" not in api.calls[-1]
    assert "filters" not in api.calls[-1]

    headers = [
        {"name": "day", "columnType": "DIMENSION", "dataType": "STRING"},
        {"name": "views", "columnType": "METRIC", "dataType": "INTEGER"},
    ]
    api.response = {"columnHeaders": headers, "rows": [["2025-02-21", 0], ["2025-02-23", 9]]}
    result = call("get_channel_analytics", granularity="day", video_id=VIDEO)
    assert result["columns"] == headers
    assert result["rows"] == [{"day": "2025-02-21", "views": 0}, {"day": "2025-02-23", "views": 9}]
    assert api.calls[-1]["dimensions"] == "day"
    assert api.calls[-1]["sort"] == "day"
    assert api.calls[-1]["filters"] == "video==" + VIDEO


def test_top_videos_and_traffic(desk):
    api, call = desk
    call("get_top_videos", order_by="estimatedMinutesWatched", limit=200)
    assert api.calls[-1]["dimensions"] == "video"
    assert api.calls[-1]["maxResults"] == 200
    assert api.calls[-1]["sort"] == "-estimatedMinutesWatched"
    call("get_traffic_sources", video_id=VIDEO)
    assert api.calls[-1]["dimensions"] == "insightTrafficSourceType"
    assert api.calls[-1]["metrics"] == "views,estimatedMinutesWatched"
    assert api.calls[-1]["filters"] == "video==" + VIDEO


def test_search_terms_and_video_retention(desk):
    api, call = desk
    call("get_search_terms", limit=25)
    params = api.calls[-1]
    assert params["dimensions"] == "insightTrafficSourceDetail"
    assert params["filters"] == "insightTrafficSourceType==YT_SEARCH"
    assert params["sort"] == "-views"
    assert params["maxResults"] == 25

    call("get_search_terms", video_id=VIDEO)
    assert api.calls[-1]["filters"] == "insightTrafficSourceType==YT_SEARCH;video==" + VIDEO

    api.response = {
        "columnHeaders": [{"name": "elapsedVideoTimeRatio"}, {"name": "audienceWatchRatio"}],
        "rows": [[0.42, 1.12]],
    }
    result = call("get_video_retention", video_id=VIDEO)
    assert api.calls[-1]["dimensions"] == "elapsedVideoTimeRatio"
    assert api.calls[-1]["metrics"] == "audienceWatchRatio,relativeRetentionPerformance"
    assert api.calls[-1]["filters"] == "video==" + VIDEO
    assert result["rows"] == [{"elapsedVideoTimeRatio": 0.42, "audienceWatchRatio": 1.12}]


@pytest.mark.parametrize(("tool", "overrides"), [
    ("get_search_terms", {"limit": 26}),
    ("get_search_terms", {"limit": 0}),
    ("get_search_terms", {"video_id": "video;country==US"}),
    ("get_top_videos", {"limit": 201}),
    ("get_top_videos", {"order_by": "unsupported"}),
    ("get_channel_analytics", {"start_date": "2025-02-29"}),
    ("get_channel_analytics", {"start_date": "20250201"}),
    ("get_channel_analytics", {"end_date": "2025-01-31"}),
    ("get_channel_analytics", {"granularity": "week"}),
    ("get_channel_analytics", {"granularity": "day", "start_date": "2020-01-01"}),
    ("get_video_retention", {}),
])
def test_invalid_request_never_reaches_google(desk, tool, overrides):
    api, call = desk
    with pytest.raises(ToolError):
        call(tool, **overrides)
    assert api.calls == []
