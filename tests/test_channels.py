"""Several signed-in channels in one server."""

import asyncio
import json
from unittest.mock import MagicMock, patch

import pytest

from youtube_mcp import server
from youtube_mcp.accounts import Channels
from youtube_mcp.auth import SCOPES, AuthError, YouTubeAuth

FLOW = "youtube_mcp.auth.InstalledAppFlow.from_client_secrets_file"
BUILD = "youtube_mcp.auth.build"
REFRESH = "google.oauth2.credentials.Credentials.refresh"


def write_token(folder, name, expiry="2099-01-01T00:00:00Z"):
    folder.mkdir(parents=True, exist_ok=True)
    token = {
        "token": f"token-{name}",
        "refresh_token": "r",
        "client_id": "c",
        "client_secret": "s",
        "scopes": SCOPES,
        "expiry": expiry,
    }
    (folder / "token.json").write_text(json.dumps(token))


def add_channel(config, channel_id, handle, title, **token):
    folder = config / "channels" / channel_id
    write_token(folder, channel_id, **token)
    info = {"id": channel_id, "title": title, "handle": handle}
    (folder / "channel.json").write_text(json.dumps(info), encoding="utf-8")


def youtube_returning(channel_id):
    service = MagicMock()
    items = [{"id": channel_id, "snippet": {"title": channel_id}, "statistics": {}}]
    service.channels().list().execute.return_value = {
        "items": [] if channel_id == "none" else items
    }
    return service


def youtube_for_credentials(*args, credentials, **kwargs):
    """A fake API that knows each channel by its token."""
    return youtube_returning(credentials.token.removeprefix("token-"))


def sign_in(config, channel_id):
    (config / "client_secret.json").write_text("{}")
    creds = MagicMock(valid=True, token=f"token-{channel_id}")
    creds.to_json.return_value = json.dumps({"token": f"token-{channel_id}"})
    flow = MagicMock()
    flow.run_local_server.return_value = creds
    with patch(FLOW, return_value=flow), patch(BUILD, side_effect=youtube_for_credentials):
        Channels(config_dir=config).sign_in()
    return flow


def ids(config):
    return [channel["id"] for channel in Channels(config_dir=config).signed_in()]


@pytest.fixture
def two(tmp_path):
    add_channel(tmp_path, "UCaaa", "@first", "First Channel")
    add_channel(tmp_path, "UCbbb", "@second", "Zweiter Kanal Ü")
    return tmp_path


@pytest.fixture
def served(two, monkeypatch):
    """Point the running server at the two test channels."""
    monkeypatch.setattr(server.auth, "config_dir", two)
    monkeypatch.setattr(server.auth, "root", two / "channels")
    monkeypatch.setattr(server.auth, "default", None)
    return server.auth


def call(name, arguments):
    return asyncio.run(server.mcp.call_tool(name, arguments))


def test_finds_a_channel_by_handle_title_or_id(two):
    channels = Channels(config_dir=two)
    for wanted in ("@second", "SECOND", "UCbbb", "zweiter kanal ü"):
        assert channels.find(wanted)["id"] == "UCbbb"


def test_refuses_to_guess_between_channels(two):
    with pytest.raises(AuthError, match="Several channels"):
        Channels(config_dir=two).find()


def test_default_channel_and_unknown_default(two):
    assert Channels(config_dir=two, default="first").session().config_dir.name == "UCaaa"
    with pytest.raises(AuthError, match="does not pick out"):
        Channels(config_dir=two, default="third").session()


def test_single_channel_needs_no_choice(tmp_path):
    add_channel(tmp_path, "UCaaa", "@first", "First Channel")
    assert Channels(config_dir=tmp_path).session().config_dir.name == "UCaaa"


def test_without_added_channels_the_single_sign_in_works_as_before(tmp_path):
    session = Channels(config_dir=tmp_path).session()
    assert session.config_dir == tmp_path and session.interactive


def test_first_login_keeps_the_existing_sign_in(tmp_path):
    write_token(tmp_path, "UCold")
    sign_in(tmp_path, "UCnew")
    assert ids(tmp_path) == ["UCnew", "UCold"]
    assert not (tmp_path / "token.json").exists()


def test_unusable_old_sign_in_is_left_alone(tmp_path):
    write_token(tmp_path, "UCold", expiry="2000-01-01T00:00:00Z")
    with patch(REFRESH, side_effect=Exception("revoked")):
        sign_in(tmp_path, "UCnew")
    assert ids(tmp_path) == ["UCnew"]
    assert (tmp_path / "token.json").exists()


def test_each_sign_in_is_kept_under_the_chosen_channel(tmp_path):
    for channel_id in ("UCaaa", "UCbbb"):
        flow = sign_in(tmp_path, channel_id)
        assert flow.run_local_server.call_args.kwargs["prompt"] == "consent select_account"
    assert ids(tmp_path) == ["UCaaa", "UCbbb"]
    token = (tmp_path / "channels" / "UCbbb" / "token.json").read_text()
    assert "UCbbb" in token and "UCaaa" not in token
    assert not list(tmp_path.glob(".signin-*"))


def test_sign_in_without_a_channel_saves_nothing(tmp_path):
    with pytest.raises(AuthError, match="no YouTube channel"):
        sign_in(tmp_path, "none")
    assert ids(tmp_path) == []
    assert not list(tmp_path.glob(".signin-*"))


def test_dead_channel_sign_in_never_opens_a_browser(tmp_path):
    add_channel(tmp_path, "UCaaa", "@first", "First", expiry="2000-01-01T00:00:00Z")
    with patch(REFRESH, side_effect=Exception("revoked")), patch(FLOW) as flow:
        with pytest.raises(AuthError, match="login"):
            Channels(config_dir=tmp_path).credentials
    flow.assert_not_called()


def test_sign_in_prompt_stays_off_stdout(tmp_path, capsys):
    secret = tmp_path / "client_secret.json"
    secret.write_text("{}")
    creds = MagicMock()
    creds.to_json.return_value = "{}"
    flow = MagicMock()
    flow.run_local_server.side_effect = lambda **kw: print("visit consent page") or creds
    with patch(FLOW, return_value=flow):
        YouTubeAuth(client_secret_path=secret, config_dir=tmp_path).authenticate()
    out = capsys.readouterr()
    assert out.out == ""
    assert "consent page" in out.err


def test_sign_out_removes_only_that_channel(two):
    Channels(config_dir=two).sign_out("@first")
    assert ids(two) == ["UCbbb"]


def test_tool_call_acts_as_the_channel_it_was_given(served):
    with patch(BUILD, side_effect=youtube_for_credentials) as build:
        result = call("youtube_get_channel", {"mine": True, "channel": "@second"})
    assert build.call_args.kwargs["credentials"].token == "token-UCbbb"
    assert "signed_in_as" in str(result) and "@second" in str(result)


def test_choice_does_not_carry_over_to_the_next_call(served):
    with patch(BUILD, side_effect=youtube_for_credentials) as build:
        call("youtube_get_channel", {"mine": True, "channel": "@second"})
        build.reset_mock()
        with pytest.raises(Exception, match="Several channels"):
            call("youtube_get_channel", {"mine": True})
    build.assert_not_called()


def test_every_signed_in_tool_takes_a_channel():
    tools = asyncio.run(server.mcp.list_tools())
    without = {t.name for t in tools if "channel" not in t.inputSchema.get("properties", {})}
    assert without == {"youtube_auth", "youtube_auth_status", "youtube_search_suggestions"}
