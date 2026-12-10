"""Every tool carries MCP annotations; only the listed tools may change anything."""

import asyncio

from youtube_mcp.server import mcp

# Hand-written, not derived from the code: the tools that create, change or delete data on YouTube
# (or write the local OAuth token). Everything else must be served read-only.
ADDS = {
    "youtube_auth",
    "youtube_upload_video",
    "youtube_create_playlist",
    "youtube_add_to_playlist",
    "youtube_post_comment",
    "youtube_reply_to_comment",
    "youtube_reporting_create_job",
}
OVERWRITES = {"youtube_update_video", "youtube_set_thumbnail", "youtube_update_playlist"}
DELETES = {
    "youtube_delete_video",
    "youtube_delete_playlist",
    "youtube_remove_from_playlist",
    "youtube_delete_comment",
}


def _tools():
    return {t.name: t for t in asyncio.run(mcp.list_tools())}


def test_every_tool_is_annotated():
    tools = _tools()
    assert tools, "no tools registered"
    missing = [n for n, t in tools.items() if t.annotations is None]
    assert not missing, f"tools without annotations: {missing}"


def test_only_the_listed_tools_are_not_read_only():
    tools = _tools()
    not_read_only = {n for n, t in tools.items() if not t.annotations.readOnlyHint}
    assert not_read_only == ADDS | OVERWRITES | DELETES


def test_destructive_hint_matches_the_effect():
    tools = _tools()
    for name in ADDS:
        assert tools[name].annotations.destructiveHint is False, name
    for name in OVERWRITES | DELETES:
        assert tools[name].annotations.destructiveHint is True, name
