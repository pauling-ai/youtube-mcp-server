"""YouTube MCP Server — FastMCP entry point."""

import os
import sys

from mcp.server.fastmcp import FastMCP

from youtube_mcp.accounts import Channels, with_channel
from youtube_mcp.auth import AuthError
from youtube_mcp.utils.quota import QuotaTracker

# Tools in the tool modules that never use a sign-in
NO_CHANNEL = {"youtube_search_suggestions"}


class ChannelMCP(FastMCP):
    """FastMCP whose YouTube tools all take a `channel` argument."""

    def tool(self, *args, **kwargs):
        register = super().tool(*args, **kwargs)

        def decorate(func):
            signs_in = func.__module__.startswith("youtube_mcp.tools.")
            signs_in = signs_in and func.__name__ not in NO_CHANNEL
            register(with_channel(func) if signs_in else func)
            return func  # direct callers get the plain function

        return decorate


mcp = ChannelMCP(
    "YouTube MCP Server",
    instructions=(
        "Comprehensive MCP server for YouTube Data API, Analytics API, and Reporting API. "
        "Several channels can be signed in: pass `channel` to choose, and never guess it "
        "before changing anything. Results name the channel used in `signed_in_as`."
    ),
)

# Shared state
auth = Channels(
    config_dir=os.environ.get("YOUTUBE_MCP_CONFIG_DIR"),
    client_secret_path=os.environ.get("YOUTUBE_MCP_CLIENT_SECRET"),
    default=os.environ.get("YOUTUBE_MCP_CHANNEL"),
)
quota = QuotaTracker()


# --- Auth tools ---


@mcp.tool()
def youtube_auth() -> dict:
    """Sign in a YouTube channel with Google OAuth.

    Opens a browser window for consent. Run it once for each channel you want to use.
    """
    try:
        return {"status": "authenticated", "channel": auth.sign_in()}
    except Exception as e:
        return {"status": "error", "detail": str(e)}


@mcp.tool()
def youtube_auth_status() -> dict:
    """List the signed-in channels, the default channel and today's quota use."""
    channels = auth.signed_in()
    status = {"channels": channels, "default": auth.default, "quota": quota.status()}
    if not channels:
        status["auth"] = auth.status()  # the single token.json sign-in
    return status


# --- Register tool modules ---
# Import tool modules so their @mcp.tool() decorators run

from youtube_mcp.tools import channel  # noqa: E402, F401
from youtube_mcp.tools import search  # noqa: E402, F401
from youtube_mcp.tools import transcripts  # noqa: E402, F401
from youtube_mcp.tools import analytics  # noqa: E402, F401
from youtube_mcp.tools import publishing  # noqa: E402, F401
from youtube_mcp.tools import playlists  # noqa: E402, F401
from youtube_mcp.tools import comments  # noqa: E402, F401
from youtube_mcp.tools import reporting  # noqa: E402, F401


USAGE = "usage: youtube-studio-mcp [login | channels | logout <channel>]"


def main():
    args = sys.argv[1:]
    if not args:
        mcp.run()
        return
    # Channel names may not fit the Windows default encoding
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args == ["login"]:
            channel = auth.sign_in()
            print(f"Signed in: {channel['title']} {channel['handle']}")
        elif args == ["channels"]:
            if not auth.signed_in():
                print("No channels added yet. Run `youtube-studio-mcp login`.")
            for channel in auth.signed_in():
                print(f"{channel['handle']}  {channel['title']}")
        elif len(args) == 2 and args[0] == "logout":
            print(f"Removed sign-in: {auth.sign_out(args[1])['title']}")
        else:
            sys.exit(USAGE)
    except AuthError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
