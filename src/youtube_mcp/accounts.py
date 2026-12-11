"""Several signed-in YouTube channels in one server.

Each channel added with `youtube-studio-mcp login` keeps its own token in
<config>/channels/<channel id>/; the Google client file is shared. A tool call acts as the
channel named in its `channel` argument, else YOUTUBE_MCP_CHANNEL, else the only signed-in
channel. With several channels and no choice it refuses rather than guesses.

While no channel has been added this way, the single <config>/token.json sign-in works as
it did before.
"""

import contextvars
import functools
import inspect
import json
import os
import shutil
import tempfile
from pathlib import Path

from youtube_mcp.auth import DEFAULT_CONFIG_DIR, TOKEN_FILE, AuthError, YouTubeAuth

# The channel asked for, and the one actually used, during the current tool call
_call = contextvars.ContextVar("youtube_call", default=None)


def _key(value: str) -> str:
    return value.strip().lstrip("@").casefold()


def _identify(session: YouTubeAuth) -> dict:
    """Ask YouTube which channel a sign-in belongs to."""
    service = session.build_youtube_service()
    items = service.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not items:
        raise AuthError("That sign-in has no YouTube channel, so nothing was saved.")
    snippet = items[0]["snippet"]
    handle = snippet.get("customUrl", "")
    return {"id": items[0]["id"], "title": snippet["title"], "handle": handle}


class Channels:
    """Stands in for YouTubeAuth and hands each call to the right channel's sign-in."""

    def __init__(
        self,
        config_dir: str | Path | None = None,
        client_secret_path: str | Path | None = None,
        default: str | None = None,
    ):
        self.config_dir = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
        self.root = self.config_dir / "channels"
        self.client_secret_path = Path(client_secret_path or self.config_dir / "client_secret.json")
        self.default = default

    def _single(self, interactive: bool = True) -> YouTubeAuth:
        """The one token.json sign-in used while no channel has been added."""
        return YouTubeAuth(
            client_secret_path=self.client_secret_path,
            config_dir=self.config_dir,
            interactive=interactive,
        )

    def status(self) -> dict:
        return self._single().status()

    def signed_in(self) -> list[dict]:
        channels = []
        for folder in sorted(self.root.glob("*")):
            info = folder / "channel.json"
            if info.exists() and (folder / "token.json").exists():
                channels.append(json.loads(info.read_text(encoding="utf-8")))
        return channels

    def find(self, wanted: str | None = None) -> dict:
        """Return the one channel meant by a handle, title or ID."""
        channels = self.signed_in()
        if not channels:
            raise AuthError("No channel is signed in yet. Run `youtube-studio-mcp login`.")
        names = ", ".join(c["handle"] or c["title"] for c in channels)
        if wanted:
            key = _key(wanted)
            matches = [
                c for c in channels if key in {_key(c["id"]), _key(c["handle"]), _key(c["title"])}
            ]
            if len(matches) == 1:
                return matches[0]
            raise AuthError(
                f"'{wanted}' does not pick out one signed-in channel. Signed in: {names}"
            )
        if len(channels) == 1:
            return channels[0]
        raise AuthError(f"Several channels are signed in ({names}). Say which with `channel`.")

    def session(self) -> YouTubeAuth:
        """The sign-in for the current call. For an added channel it never opens a browser."""
        call = _call.get()
        wanted = (call and call["requested"]) or self.default
        if not wanted and not self.signed_in():
            return self._single()
        channel = self.find(wanted)
        if call is not None:
            call["used"] = channel["handle"] or channel["title"]
        return YouTubeAuth(
            client_secret_path=self.client_secret_path,
            config_dir=self.root / channel["id"],
            interactive=False,
        )

    # What the tools call

    @property
    def credentials(self):
        return self.session().credentials

    def build_youtube_service(self):
        return self.session().build_youtube_service()

    def build_youtube_analytics_service(self):
        return self.session().build_youtube_analytics_service()

    def build_youtube_reporting_service(self):
        return self.session().build_youtube_reporting_service()

    # Adding and removing channels

    def sign_in(self) -> dict:
        """Run Google's consent screen and store the token under the channel chosen there."""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self._keep_single_sign_in()
        staging = Path(tempfile.mkdtemp(prefix=".signin-", dir=self.config_dir))
        try:
            session = YouTubeAuth(client_secret_path=self.client_secret_path, config_dir=staging)
            channel = _identify(session)
            self._store(channel, staging / TOKEN_FILE)
            return channel
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _store(self, channel: dict, token: Path):
        folder = self.root / channel["id"]
        folder.mkdir(parents=True, exist_ok=True)
        os.replace(token, folder / TOKEN_FILE)
        (folder / "channel.json").write_text(json.dumps(channel), encoding="utf-8")

    def _keep_single_sign_in(self):
        """Before the first added channel, give an existing token.json its own folder."""
        token = self.config_dir / TOKEN_FILE
        if self.signed_in() or not token.exists():
            return
        try:
            channel = _identify(self._single(interactive=False))
        except Exception:
            return  # expired or unusable: leave the file as it is
        self._store(channel, token)

    def sign_out(self, wanted: str) -> dict:
        """Forget one channel's sign-in on this computer."""
        channel = self.find(wanted)
        shutil.rmtree(self.root / channel["id"])
        return channel


def with_channel(tool):
    """Add a `channel` argument to a tool and report which channel it acted as."""

    @functools.wraps(tool)
    def run(*args, channel: str | None = None, **kwargs):
        call = {"requested": channel, "used": None}
        reset = _call.set(call)
        try:
            result = tool(*args, **kwargs)
        finally:
            _call.reset(reset)
        if call["used"] and isinstance(result, dict):
            result["signed_in_as"] = call["used"]
        return result

    signature = inspect.signature(tool)
    extra = inspect.Parameter(
        "channel", inspect.Parameter.KEYWORD_ONLY, default=None, annotation=str | None
    )
    run.__signature__ = signature.replace(parameters=[*signature.parameters.values(), extra])
    run.__doc__ = (tool.__doc__ or "").rstrip() + (
        "\n\n    channel: Handle or name of the signed-in channel to act as. Needed when several\n"
        "        are signed in and there is no default. Ask the user rather than guessing.\n    "
    )
    return run
