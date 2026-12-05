"""Exercise the read tools through the same FastMCP validation used over stdio."""
import json
from unittest import IsolatedAsyncioTestCase

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from youtube_studio_mcp.data import register


CHANNEL = "UC" + "A" * 22
PLAYLIST = "UU" + "A" * 22
VIDEO = "dQw4w9WgXcQ"
OTHER_VIDEO = "AAAAAAAAAAA"


class FakeGoogle:
    def __init__(self):
        self.calls = []
        self.response = {"items": []}

    def get_data(self, resource, params, *, owner=False):
        self.calls.append((resource, params, owner))
        return self.response


class DataToolsTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.google = FakeGoogle()
        self.server = FastMCP("read-test")
        register(self.server, self.google)

    async def call(self, tool, **arguments):
        result = await self.server.call_tool(tool, arguments)
        content, structured = result
        self.assertEqual(structured, json.loads(content[0].text))
        return structured

    async def test_lookup_then_browse_uploads_without_search(self):
        self.google.response = {"items": [{"id": CHANNEL, "contentDetails": {"relatedPlaylists": {"uploads": PLAYLIST}}}]}
        channel = await self.call("get_channel", handle="@講演")
        resource, params, owner = self.google.calls[-1]
        self.assertEqual((resource, params["forHandle"], owner), ("channels", "講演", False))
        self.assertIn("thumbnails(default/url,medium/url)", params["fields"])
        uploads = channel["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        self.google.response = {"items": [{"contentDetails": {"videoId": VIDEO}}], "nextPageToken": "opaque_cursor"}
        page = await self.call("list_channel_videos", uploads_playlist_id=uploads, limit=8, owner=True)
        await self.call("list_channel_videos", uploads_playlist_id=uploads, page_token=page["nextPageToken"], owner=True)
        self.assertEqual([c[0] for c in self.google.calls], ["channels", "playlistItems", "playlistItems"])
        self.assertEqual(self.google.calls[1][1]["maxResults"], 8)
        self.assertIn("status", self.google.calls[1][1]["part"].split(","))
        self.assertIn("status/privacyStatus", self.google.calls[1][1]["fields"])
        self.assertEqual(self.google.calls[2][1]["pageToken"], "opaque_cursor")
        self.assertTrue(self.google.calls[2][2])
        await self.call("get_channel")
        self.assertEqual(self.google.calls[-1][1]["mine"], "true")
        self.assertTrue(self.google.calls[-1][2])

    async def test_metadata_preserves_missing_counts_ids_and_tags(self):
        video = {"id": VIDEO, "snippet": {"tags": ["merge sort"]}, "statistics": {"viewCount": "0"}}
        self.google.response = {"items": [video]}
        result = await self.call("get_videos", video_ids=[VIDEO, OTHER_VIDEO, VIDEO], owner=True)
        resource, params, owner = self.google.calls.pop()
        self.assertEqual((resource, params["id"], owner), ("videos", f"{VIDEO},{OTHER_VIDEO}", True))
        self.assertEqual(result["items"], [video])
        self.assertEqual(result["missingVideoIds"], [OTHER_VIDEO])
        self.assertFalse(self.google.calls)
        self.assertNotIn("description", params["fields"])
        self.assertIn("status", params["part"].split(","))
        self.assertIn("status/privacyStatus", params["fields"])
        await self.call("get_videos", video_ids=[VIDEO], include_descriptions=True)
        self.assertIn(",description)", self.google.calls[-1][1]["fields"])

    async def test_public_search_and_sample_boundaries(self):
        await self.call("search_videos", query="merge sort", channel_id=CHANNEL, order="date",
                        published_after="2025-04-01T02:00:00+02:00", limit=5)
        resource, params, owner = self.google.calls[-1]
        self.assertEqual((resource, params["type"], params["publishedAfter"], owner),
                         ("search", "video", "2025-04-01T00:00:00Z", False))
        self.assertEqual(params["maxResults"], 5)
        self.assertEqual(params["channelId"], CHANNEL)
        await self.call("list_video_comments", video_id=VIDEO, order="time")
        resource, params, owner = self.google.calls[-1]
        self.assertEqual((resource, params["textFormat"], params["part"], owner),
                         ("commentThreads", "plainText", "snippet", False))
        self.assertNotIn("author", params["fields"])
        self.assertNotIn("replies", params["fields"])

    async def test_invalid_input_rejected_before_request(self):
        cases = (
            ("get_channel", {"channel_id": CHANNEL, "handle": "@sample"}),
            ("get_channel", {"handle": "https://youtube.com/@sample"}),
            ("get_videos", {"video_ids": []}),
            ("get_videos", {"video_ids": [VIDEO] * 51}),
            ("get_videos", {"video_ids": ["invalid"]}),
            ("search_videos", {"query": "xx", "published_after": "2025-02-31T00:00:00Z"}),
            ("search_videos", {"query": "xx", "order": "watchTime"}),
            ("search_videos", {"query": " "}),
            ("list_channel_videos", {"uploads_playlist_id": PLAYLIST, "limit": 0}),
            ("list_video_comments", {"video_id": VIDEO, "page_token": "\n"}),
        )
        for tool, arguments in cases:
            with self.subTest(tool=tool, arguments=arguments), self.assertRaises(ToolError):
                await self.call(tool, **arguments)
        self.assertFalse(self.google.calls)
