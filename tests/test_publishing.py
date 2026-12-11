"""Tests for publishing tools with mocked YouTube API."""

from unittest.mock import MagicMock, patch

import pytest


class TestUploadVideo:
    @patch("youtube_mcp.tools.publishing.MediaFileUpload")
    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    @patch("os.path.exists", return_value=True)
    def test_upload_success(self, mock_exists, mock_quota, mock_auth, mock_media):
        from youtube_mcp.tools.publishing import youtube_upload_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt
        mock_yt.videos().insert().execute.return_value = {
            "id": "new123",
            "snippet": {"title": "My Video"},
            "status": {"privacyStatus": "private"},
        }

        result = youtube_upload_video(
            file_path="/tmp/video.mp4",
            title="My Video",
            description="A test",
            made_for_kids=True,
            contains_synthetic_media=True,
        )
        assert result["id"] == "new123"
        assert result["url"] == "https://www.youtube.com/watch?v=new123"
        assert result["quota_cost"] == 1
        mock_quota.consume.assert_called_once_with("video_insert")
        status = mock_yt.videos().insert.call_args.kwargs["body"]["status"]
        assert status["selfDeclaredMadeForKids"] is True
        assert status["containsSyntheticMedia"] is True
        assert status["privacyStatus"] == "private"

    @patch("youtube_mcp.tools.publishing.quota")
    def test_upload_file_not_found(self, mock_quota):
        from youtube_mcp.tools.publishing import youtube_upload_video

        result = youtube_upload_video(
            file_path="/nonexistent/video.mp4",
            title="Test",
            made_for_kids=False,
            contains_synthetic_media=False,
        )
        assert "error" in result
        mock_quota.consume.assert_not_called()


class TestUpdateVideo:
    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_update_title(self, mock_quota, mock_auth):
        from youtube_mcp.tools.publishing import youtube_update_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt

        # Mock the initial fetch
        mock_yt.videos().list().execute.return_value = {
            "items": [{
                "id": "vid1",
                "snippet": {
                    "title": "Old Title",
                    "description": "Desc",
                    "tags": ["tag1"],
                    "categoryId": "22",
                },
                "status": {"privacyStatus": "public"},
            }]
        }

        # Mock the update
        mock_yt.videos().update().execute.return_value = {
            "id": "vid1",
            "snippet": {"title": "New Title"},
            "status": {"privacyStatus": "public"},
        }

        result = youtube_update_video(video_id="vid1", title="New Title")
        assert result["title"] == "New Title"
        assert result["updated"] is True

    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_update_not_found(self, mock_quota, mock_auth):
        from youtube_mcp.tools.publishing import youtube_update_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt
        mock_yt.videos().list().execute.return_value = {"items": []}

        result = youtube_update_video(video_id="nope", title="X")
        assert "error" in result

    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")

    def test_update_schedule_on_private_video(self, mock_quota, mock_auth):
        from youtube_mcp.tools.publishing import youtube_update_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt
        mock_yt.videos().list().execute.return_value = {
            "items": [{
                "id": "vid1",
                "snippet": {"title": "T", "description": "D", "tags": [], "categoryId": "22"},
                "status": {"privacyStatus": "private"},
            }]
        }
        mock_yt.videos().update().execute.return_value = {
            "id": "vid1",
            "snippet": {"title": "T"},
            "status": {"privacyStatus": "private", "publishAt": "2026-05-01T16:00:00Z"},
        }

        result = youtube_update_video(video_id="vid1", publish_at="2026-05-01T16:00:00Z")
        assert result["publish_at"] == "2026-05-01T16:00:00Z"
        assert result["privacy"] == "private"

        # Verify the body sent to update() included status.publishAt
        call_kwargs = mock_yt.videos().update.call_args.kwargs
        assert call_kwargs["part"] == "snippet,status"
        assert call_kwargs["body"]["status"]["publishAt"] == "2026-05-01T16:00:00Z"
        assert call_kwargs["body"]["status"]["privacyStatus"] == "private"

    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_update_made_for_kids(self, mock_quota, mock_auth):
        from youtube_mcp.tools.publishing import youtube_update_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt
        mock_yt.videos().list().execute.return_value = {
            "items": [{
                "id": "vid1",
                "snippet": {"title": "T", "description": "D", "tags": [], "categoryId": "22"},
                "status": {"privacyStatus": "private"},
            }]
        }
        mock_yt.videos().update().execute.return_value = {
            "id": "vid1",
            "snippet": {"title": "T"},
            "status": {"privacyStatus": "private"},
        }

        result = youtube_update_video(video_id="vid1", made_for_kids=False)
        assert result["updated"] is True

        call_kwargs = mock_yt.videos().update.call_args.kwargs
        assert call_kwargs["part"] == "snippet,status"
        assert call_kwargs["body"]["status"]["selfDeclaredMadeForKids"] is False
        assert call_kwargs["body"]["status"]["privacyStatus"] == "private"

    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_update_schedule_rejects_public(self, mock_quota, mock_auth):
        from youtube_mcp.tools.publishing import youtube_update_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt
        mock_yt.videos().list().execute.return_value = {
            "items": [{
                "id": "vid1",
                "snippet": {"title": "T", "description": "D", "tags": [], "categoryId": "22"},
                "status": {"privacyStatus": "public"},
            }]
        }

        result = youtube_update_video(video_id="vid1", publish_at="2026-05-01T16:00:00Z")
        assert "error" in result
        mock_yt.videos().update.assert_not_called()

    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_update_without_privacy_status_does_not_raise_keyerror(
        self, mock_quota, mock_auth
    ):
        """Regression: when privacy_status/publish_at/made_for_kids are all
        omitted, only part='snippet' is sent and the YouTube API response
        omits the 'status' field. The function must not raise KeyError.
        """
        from youtube_mcp.tools.publishing import youtube_update_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt

        mock_yt.videos().list().execute.return_value = {
            "items": [{
                "id": "vid1",
                "snippet": {
                    "title": "Old Title",
                    "description": "Desc",
                    "tags": ["tag1"],
                    "categoryId": "22",
                },
                "status": {"privacyStatus": "public"},
            }]
        }

        mock_yt.videos().update().execute.return_value = {
            "kind": "youtube#video",
            "etag": "abc",
            "id": "vid1",
            "snippet": {"title": "New Title"},
        }

        result = youtube_update_video(video_id="vid1", title="New Title")
        assert result["id"] == "vid1"
        assert result["title"] == "New Title"
        assert result["updated"] is True
        assert result.get("privacy") is None
        assert result.get("publish_at") is None


class TestSetThumbnail:
    @patch("youtube_mcp.tools.publishing.MediaFileUpload")
    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    @patch("os.path.exists", return_value=True)
    def test_set_thumbnail(self, mock_exists, mock_quota, mock_auth, mock_media):
        from youtube_mcp.tools.publishing import youtube_set_thumbnail

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt
        mock_yt.thumbnails().set().execute.return_value = {
            "items": [{"default": {"url": "https://i.ytimg.com/thumb.jpg"}}]
        }

        result = youtube_set_thumbnail("vid1", "/tmp/thumb.jpg")
        assert result["updated"] is True
        mock_quota.consume.assert_called_once_with("thumbnail_set")


class TestDeleteVideo:
    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_delete(self, mock_quota, mock_auth):
        from youtube_mcp.tools.publishing import youtube_delete_video

        mock_yt = MagicMock()
        mock_auth.build_youtube_service.return_value = mock_yt

        result = youtube_delete_video("vid1")
        assert result["deleted"] is True
        mock_quota.consume.assert_called_once_with("delete")


SCHEDULED = {
    "privacyStatus": "private",
    "publishAt": "2027-01-01T10:00:00Z",
    "embeddable": False,
    "license": "youtube",
    "publicStatsViewable": True,
}


def _sent_status(mock_auth, **changes):
    from youtube_mcp.tools.publishing import youtube_update_video

    mock_yt = MagicMock()
    mock_auth.build_youtube_service.return_value = mock_yt
    mock_yt.videos().list().execute.return_value = {
        "items": [{"id": "vid1", "snippet": {"title": "T"}, "status": dict(SCHEDULED)}]
    }
    youtube_update_video(video_id="vid1", **changes)
    return mock_yt.videos().update.call_args.kwargs["body"]["status"]


class TestStatusPreservation:
    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_ai_label_keeps_schedule_and_settings(self, mock_quota, mock_auth):
        sent = _sent_status(mock_auth, contains_synthetic_media=True)
        assert sent == {**SCHEDULED, "containsSyntheticMedia": True}

    @patch("youtube_mcp.tools.publishing.auth")
    @patch("youtube_mcp.tools.publishing.quota")
    def test_setting_visibility_clears_schedule(self, mock_quota, mock_auth):
        sent = _sent_status(mock_auth, privacy_status="private")
        assert "publishAt" not in sent
