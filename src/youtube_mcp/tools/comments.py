"""Comment tools — list, post, and reply to comments."""

from youtube_mcp.server import READ_ONLY, WRITE_ADDS, WRITE_DELETES, auth, mcp, quota


@mcp.tool(annotations=READ_ONLY)
def youtube_list_comments(
    video_id: str,
    max_results: int = 20,
    order: str = "relevance",
) -> dict:
    """List top-level comments on a video.

    Args:
        video_id: YouTube video ID
        max_results: Number of comment threads to return. Values above 100
            are served by paging through results; pass 0 or a negative value
            to fetch every top-level comment thread.
        order: Sort order: "relevance" or "time"
    """
    youtube = auth.build_youtube_service()
    target = max_results if (max_results and max_results > 0) else None

    comments = []
    page_token = None
    response = {}
    while True:
        page_size = 100 if target is None else min(100, target - len(comments))
        if page_size <= 0:
            break
        quota.consume("list")
        response = (
            youtube.commentThreads()
            .list(
                part="snippet",
                videoId=video_id,
                maxResults=page_size,
                order=order,
                pageToken=page_token,
            )
            .execute()
        )
        for item in response.get("items", []):
            top = item["snippet"]["topLevelComment"]["snippet"]
            comments.append({
                "comment_id": item["snippet"]["topLevelComment"]["id"],
                "thread_id": item["id"],
                "author": top.get("authorDisplayName"),
                "text": top.get("textDisplay"),
                "likes": top.get("likeCount", 0),
                "published_at": top.get("publishedAt"),
                "reply_count": item["snippet"].get("totalReplyCount", 0),
            })
        page_token = response.get("nextPageToken")
        if not page_token:
            break
        if target is not None and len(comments) >= target:
            break

    return {
        "video_id": video_id,
        "comments": comments,
        "total": response.get("pageInfo", {}).get("totalResults", len(comments)),
    }


@mcp.tool(annotations=WRITE_ADDS)
def youtube_post_comment(video_id: str, text: str) -> dict:
    """Post a new top-level comment on a video.

    Args:
        video_id: YouTube video ID to comment on
        text: Comment text
    """
    quota.consume("insert")
    youtube = auth.build_youtube_service()

    body = {
        "snippet": {
            "videoId": video_id,
            "topLevelComment": {
                "snippet": {
                    "textOriginal": text,
                },
            },
        },
    }

    response = youtube.commentThreads().insert(part="snippet", body=body).execute()

    top = response["snippet"]["topLevelComment"]["snippet"]
    return {
        "comment_id": response["snippet"]["topLevelComment"]["id"],
        "thread_id": response["id"],
        "text": top.get("textDisplay"),
        "video_id": video_id,
        "posted": True,
    }


@mcp.tool(annotations=WRITE_ADDS)
def youtube_reply_to_comment(parent_id: str, text: str) -> dict:
    """Reply to an existing comment.

    Args:
        parent_id: The comment ID to reply to (from youtube_list_comments)
        text: Reply text
    """
    quota.consume("insert")
    youtube = auth.build_youtube_service()

    body = {
        "snippet": {
            "parentId": parent_id,
            "textOriginal": text,
        },
    }

    response = youtube.comments().insert(part="snippet", body=body).execute()

    return {
        "reply_id": response["id"],
        "parent_id": parent_id,
        "text": response["snippet"].get("textDisplay"),
        "posted": True,
    }


@mcp.tool(annotations=WRITE_DELETES)
def youtube_delete_comment(comment_id: str) -> dict:
    """Delete a comment. This action is irreversible.

    Works on both top-level comments and replies. Deleting a top-level
    comment also removes its replies.

    Args:
        comment_id: The comment ID to delete (from youtube_list_comments,
            youtube_post_comment, or youtube_reply_to_comment)
    """
    quota.consume("delete")
    youtube = auth.build_youtube_service()

    youtube.comments().delete(id=comment_id).execute()

    return {"comment_id": comment_id, "deleted": True}
