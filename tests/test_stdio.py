"""Exercise the packaged command's MCP surface through a real stdio subprocess."""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio_tools_and_skills(tmp_path):
    asyncio.run(_check_server(tmp_path))


async def _check_server(tmp_path):
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "youtube_studio_mcp", "serve"],
        cwd=tmp_path,
        env={
            "YOUTUBE_STUDIO_MCP_CONFIG_DIR": str(tmp_path),
            "YOUTUBE_API_KEY": "",
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
            # This test expects zero outbound requests even on a configured machine.
            "HTTPS_PROXY": "http://127.0.0.1:1",
        },
    )
    async with asyncio.timeout(20):
        async with stdio_client(server) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert {tool.name for tool in tools} == {
                "connection_status", "get_channel", "list_channel_videos", "get_videos",
                "search_videos", "list_video_comments", "get_channel_analytics", "get_top_videos",
                "get_traffic_sources", "get_search_terms", "get_video_retention",
            }
            assert all(tool.annotations and tool.annotations.readOnlyHint for tool in tools)
            result = await client.call_tool("connection_status", {})
            assert not result.isError
            info = result.structuredContent or json.loads(result.content[0].text)
            assert info["publicApiKeyConfigured"] is False
            assert info["ownerTokenSaved"] is False
            assert info["googleRequestsThisProcess"] == {}

            for name, args, message in [
                ("get_search_terms", {"start_date": "2025-02-01", "end_date": "2025-02-28"}, "login"),
                ("search_videos", {"query": "three-way quicksort"}, "YOUTUBE_API_KEY"),
            ]:
                error = await client.call_tool(name, args)
                assert error.isError
                assert any(message in content.text for content in error.content)
            status = await client.call_tool("connection_status", {})
            info = status.structuredContent or json.loads(status.content[0].text)
            assert info["googleRequestsThisProcess"] == {}

            prompts = {p.name: p for p in (await client.list_prompts()).prompts}
            assert set(prompts) == {"channel_review", "topic_research", "video_packaging"}
            focus = "Choose a lesson about repeated pivots."
            rendered = await client.get_prompt("topic_research", {"focus": focus})
            guide = "\n".join(message.content.text for message in rendered.messages)
            assert focus in guide
            assert "get_search_terms" in guide

            resources = {str(resource.uri) for resource in (await client.list_resources()).resources}
            assert resources == {
                "youtube-studio://skills/channel-review",
                "youtube-studio://skills/topic-research",
                "youtube-studio://skills/video-packaging",
            }
            pack = await client.read_resource("youtube-studio://skills/video-packaging")
            assert any("get_videos" in item.text for item in pack.contents)
