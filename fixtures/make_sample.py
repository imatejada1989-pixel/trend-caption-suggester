"""Write fictional, offline GTA 6 trend rows in the shapes the trend merge script reads.

No network. Timestamps are computed at write time so a 24h window still works later.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def write_fixtures(now: float | None = None) -> dict[str, Path]:
    now = time.time() if now is None else now
    h = 3600
    d = 86400

    tiktok = {
        "output": {
            "videos": [
                {"aweme_info": {
                    "desc": "Nova Plays was not ready for this GTA 6 crash in Vice City",
                    "share_url": "https://www.tiktok.com/@clips/video/1001",
                    "author": {"unique_id": "sample_clips_one"},
                    "create_time": int(now - 2 * h),
                    "statistics": {"play_count": 1_200_000, "digg_count": 80_000,
                                   "comment_count": 1_200, "share_count": 4_000},
                }},
                {"aweme_info": {
                    "desc": "giveaway comment AI for my GTA 6 course free download",
                    "share_url": "https://www.tiktok.com/@spam/video/1002",
                    "author": {"unique_id": "spammy"},
                    "create_time": int(now - 4 * h),
                    "statistics": {"play_count": 500, "digg_count": 12,
                                   "comment_count": 3, "share_count": 0},
                }},
                {"aweme_info": {
                    "desc": "Old GTA 6 leak from last month still circulating",
                    "share_url": "https://www.tiktok.com/@old/video/999",
                    "author": {"unique_id": "oldaccount"},
                    "create_time": int(now - 10 * d),
                    "statistics": {"play_count": 9_000_000, "digg_count": 400_000,
                                   "comment_count": 20_000, "share_count": 50_000},
                }},
            ]
        }
    }

    x = {
        "output": [
            {
                "text": "Nova Plays was not ready for this GTA 6 crash in Vice City wow",
                "url": "https://x.com/watcher/status/2001",
                "authorUsername": "watcher",
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3 * h)),
                "viewCount": 220_000, "likeCount": 5_400, "replyCount": 310, "retweetCount": 890,
            },
            {
                "text": "Pixel Pilot vs the open world, he will not stop exploring Leonida",
                "url": "https://x.com/sample_fan_two/status/2002",
                "authorUsername": "sample_fan_two",
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 5 * h)),
                "viewCount": 40_000, "likeCount": 900, "replyCount": 40, "retweetCount": 70,
            },
            {
                # Duplicate URL of the first TikTok, should be dropped by merge.
                "text": "repost of the nova crash clip",
                "url": "https://www.tiktok.com/@clips/video/1001",
                "authorUsername": "reposter",
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 1 * h)),
                "viewCount": 100, "likeCount": 2, "replyCount": 0, "retweetCount": 0,
            },
        ]
    }

    youtube = {
        "output": {
            "videos": [
                {
                    "title": "Don't look away from Retro Riley in GTA 6",
                    "video_id": "rileyface",
                    "publishedTimeText": "3 hours ago",
                    "viewCountText": "110,617 views",
                    "channel": {"name": "sample_channel_three"},
                },
                {
                    "title": "Replay this Combo Casey getaway chase in GTA 6",
                    "video_id": "caseychase",
                    "publishedTimeText": "6 hours ago",
                    "viewCountText": "88,000 views",
                    "channel": {"name": "sample_channel_four"},
                },
            ]
        }
    }

    reddit = {
        "output": {
            "data": [
                {"data": {
                    "title": "Arcade Ari reaction to the Vice City crash is unfiltered",
                    "subreddit": "GTA6",
                    "id": "abc123",
                    "created_utc": int(now - 8 * h),
                    "ups": 2_400,
                    "num_comments": 410,
                    "permalink": "/r/GTA6/comments/abc123/arcade_ari_reaction/",
                    "author": "redditor1",
                }},
                {"data": {
                    "title": "Already shown in yesterday's scroll",
                    "subreddit": "GTA6",
                    "id": "seen999",
                    "created_utc": int(now - 2 * h),
                    "ups": 500,
                    "num_comments": 20,
                    "permalink": "/r/GTA6/comments/seen999/already_shown/",
                    "author": "redditor2",
                    "url": "https://www.reddit.com/r/GTA6/comments/seen999/already_shown",
                }},
            ]
        }
    }

    hn = {
        "output": [
            {
                "title": "Show HN: a GTA 6 map explorer that is not a clip",
                "hn_url": "https://news.ycombinator.com/item?id=1",
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 7 * h)),
                "points": 80,
                "num_comments": 40,
                "author": "hnuser",
            }
        ]
    }

    paths = {
        "tiktok": HERE / "tiktok.json",
        "x": HERE / "x.json",
        "youtube": HERE / "youtube.json",
        "reddit": HERE / "reddit.json",
        "hn": HERE / "hn.json",
    }
    HERE.mkdir(parents=True, exist_ok=True)
    mapping = {"tiktok": tiktok, "x": x, "youtube": youtube, "reddit": reddit, "hn": hn}
    for name, doc in mapping.items():
        paths[name].write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    seen = HERE / "seen.json"
    seen.write_text(json.dumps([
        "https://www.reddit.com/r/GTA6/comments/seen999/already_shown",
    ], indent=2) + "\n", encoding="utf-8")
    paths["seen"] = seen
    return paths


if __name__ == "__main__":
    written = write_fixtures()
    for k, p in written.items():
        print(f"{k}: fixtures/{p.name}")
