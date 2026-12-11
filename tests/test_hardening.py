"""Safety: no delete tools and explicit upload declarations."""

import asyncio

from youtube_mcp.server import mcp


def _tools():
    return {tool.name: tool for tool in asyncio.run(mcp.list_tools())}


def test_delete_tools_are_not_exposed():
    names = set(_tools())
    assert not {"youtube_delete_video", "youtube_delete_comment", "youtube_delete_playlist"} & names
    assert "youtube_upload_video" in names


def test_upload_requires_both_declarations():
    required = set(_tools()["youtube_upload_video"].inputSchema["required"])
    assert {"made_for_kids", "contains_synthetic_media"} <= required

