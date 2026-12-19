"""One function per source type. Each returns a list of dicts:
{source, url, title, body, posted_at}
"""
import os
from datetime import datetime, timezone

import feedparser
import httpx


def fetch_hn(src: dict) -> list[dict]:
    r = httpx.get(
        "https://hn.algolia.com/api/v1/search_by_date",
        params={"tags": "ask_hn", "query": src.get("query", ""), "hitsPerPage": src.get("limit", 50)},
        timeout=20,
    )
    r.raise_for_status()
    return [
        {
            "source": src["name"],
            "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
            "title": h.get("title") or "",
            "body": h.get("story_text") or "",
            "posted_at": h.get("created_at"),
        }
        for h in r.json()["hits"]
    ]


def fetch_reddit(src: dict) -> list[dict]:
    import praw

    reddit = praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        user_agent=os.environ["REDDIT_USER_AGENT"],
    )
    return [
        {
            "source": src["name"],
            "url": f"https://www.reddit.com{p.permalink}",
            "title": p.title,
            "body": p.selftext or "",
            "posted_at": datetime.fromtimestamp(p.created_utc, tz=timezone.utc).isoformat(),
        }
        for p in reddit.subreddit(src["subreddit"]).new(limit=src.get("limit", 50))
    ]


def fetch_rss(src: dict) -> list[dict]:
    feed = feedparser.parse(src["url"])
    return [
        {
            "source": src["name"],
            "url": e.get("link", ""),
            "title": e.get("title", ""),
            "body": e.get("summary", ""),
            "posted_at": e.get("published"),
        }
        for e in feed.entries[: src.get("limit", 30)]
        if e.get("link")
    ]


FETCHERS = {"hn": fetch_hn, "reddit": fetch_reddit, "rss": fetch_rss}
