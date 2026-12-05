"""Read-only, owner-authorized reports from the YouTube Analytics API."""

import re
from datetime import date
from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)
CHANNEL_METRICS = (
    "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
    "subscribersGained,subscribersLost,likes,comments,shares"
)
TRAFFIC_METRICS = "views,estimatedMinutesWatched"
REPORT_DOCS = "https://developers.google.com/youtube/analytics/channel_reports"
COVERAGE = (
    "Dates are inclusive and follow Pacific time. YouTube can end a report before the requested end date "
    "while its metrics are processing. Small audiences and low-traffic breakdowns can produce "
    "omitted rows. An empty result does not establish zero activity."
)
DAY_FORMAT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
VIDEO_ID = re.compile(r"[0-9A-Za-z_-]{11}")


def _parse_date(value: str) -> date:
    if DAY_FORMAT.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("Enter a valid calendar date in YYYY-MM-DD format.")


def _period(start_date: str, end_date: str, metrics: str) -> dict:
    if _parse_date(end_date) < _parse_date(start_date):
        raise ValueError("end_date must be on or after start_date.")
    return {"ids": "channel==MINE", "startDate": start_date, "endDate": end_date, "metrics": metrics}


def _filter_video(params: dict, video_id: str | None) -> None:
    if video_id is None:
        return
    if not VIDEO_ID.fullmatch(video_id):
        raise ValueError("Supply the 11-character YouTube video ID.")
    current = params.get("filters")
    video_filter = f"video=={video_id}"
    params["filters"] = f"{current};{video_filter}" if current else video_filter


def _report(api, params: dict, note: str) -> dict[str, Any]:
    raw = api.get_report(params)
    # Bind values using Google's actual column order and preserve Google's numeric types.
    columns = raw.get("columnHeaders", [])
    names = [header["name"] for header in columns]
    rows = [dict(zip(names, values, strict=True)) for values in raw.get("rows", [])]
    return {
        "source": "YouTube Analytics API v2 reports.query",
        "documentation": REPORT_DOCS,
        "query": params,
        "columns": columns,
        "rows": rows,
        "coverage": COVERAGE,
        "interpretation": note,
    }


def register(mcp, api) -> None:
    @mcp.tool(annotations=READ_ONLY)
    def get_channel_analytics(
        start_date: str,
        end_date: str,
        granularity: Literal["total", "day"] = "total",
        video_id: str | None = None,
    ) -> dict[str, Any]:
        """Owner's period totals or daily views, watch time, engagement and subscriptions. Dates are YYYY-MM-DD. Daily requests cover up to 366 days each."""
        params = _period(start_date, end_date, CHANNEL_METRICS)
        _filter_video(params, video_id)
        if granularity == "day":
            days = _parse_date(end_date) - _parse_date(start_date)
            if days.days >= 366:
                raise ValueError("Use a daily range of up to 366 days per call, or request totals.")
            params.update(dimensions="day", sort="day")
        note = "Watch time is in minutes, average view duration in seconds, and average view percentage in percent."
        if video_id:
            note += " Subscriber gains and losses are attributed to this video's watch page."
        return _report(api, params, note)

    @mcp.tool(annotations=READ_ONLY)
    def get_top_videos(
        start_date: str,
        end_date: str,
        limit: Annotated[int, Field(ge=1, le=200)] = 10,
        order_by: Literal["views", "estimatedMinutesWatched", "subscribersGained"] = "views",
    ) -> dict[str, Any]:
        """Owner's top videos over the requested period. Returns video IDs for lookup with get_videos. Limit is 1–200."""
        params = _period(start_date, end_date, CHANNEL_METRICS)
        params.update(dimensions="video", sort=f"-{order_by}", maxResults=limit)
        return _report(api, params, "Subscriber gains and losses are attributed to each video’s watch page. Use get_videos for titles and tags.")

    @mcp.tool(annotations=READ_ONLY)
    def get_traffic_sources(start_date: str, end_date: str, video_id: str | None = None) -> dict[str, Any]:
        """Owner's views and watch minutes by traffic source, optionally for one video."""
        params = _period(start_date, end_date, TRAFFIC_METRICS)
        params["dimensions"] = "insightTrafficSourceType"
        _filter_video(params, video_id)
        return _report(api, params, "Each source is a route viewers took to this channel's videos. YT_SEARCH means YouTube Search.")

    @mcp.tool(annotations=READ_ONLY)
    def get_search_terms(
        start_date: str,
        end_date: str,
        limit: Annotated[int, Field(ge=1, le=25)] = 10,
        video_id: str | None = None,
    ) -> dict[str, Any]:
        """Top YouTube search terms that led to views of the owner's videos, optionally for one video. Returns at most 25 reported terms."""
        params = _period(start_date, end_date, TRAFFIC_METRICS)
        params.update(
            dimensions="insightTrafficSourceDetail", filters="insightTrafficSourceType==YT_SEARCH",
            sort="-views", maxResults=limit,
        )
        _filter_video(params, video_id)
        return _report(api, params, "Each term is ranked by views attributed to that search on your content. Platform-wide query volume is unavailable here. YouTube can withhold rare terms.")

    @mcp.tool(annotations=READ_ONLY)
    def get_video_retention(video_id: str, start_date: str, end_date: str) -> dict[str, Any]:
        """Owner's retention curve for one video, grouped by the fraction of the video's runtime elapsed."""
        params = _period(start_date, end_date, "audienceWatchRatio,relativeRetentionPerformance")
        params["dimensions"] = "elapsedVideoTimeRatio"
        _filter_video(params, video_id)
        return _report(api, params, "Elapsed ratio 0.5 means halfway through the video. Audience watch ratio can exceed 1 when viewers replay a segment. Relative retention compares videos of similar length.")
