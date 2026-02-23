"""
Social Media MCP Server
Tools for Twitter/X (Tweepy) and Reddit (PRAW).
Gracefully falls back to mock data when API keys are missing.
"""
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import get_settings

settings = get_settings()
app = Server("social-mcp")

# ── Helper: check which APIs are configured ─────────────────────────────────

def _twitter_available() -> bool:
    return bool(settings.twitter_bearer_token or settings.twitter_api_key)

def _reddit_available() -> bool:
    return bool(settings.reddit_client_id and settings.reddit_client_secret)


# ── Twitter helpers ──────────────────────────────────────────────────────────

def _get_twitter_client():
    import tweepy
    client = tweepy.Client(
        bearer_token=settings.twitter_bearer_token or None,
        consumer_key=settings.twitter_api_key or None,
        consumer_secret=settings.twitter_api_secret or None,
        access_token=settings.twitter_access_token or None,
        access_token_secret=settings.twitter_access_token_secret or None,
        wait_on_rate_limit=True,
    )
    return client


MOCK_TWEETS = [
    {"id": "1001", "text": "🤖 AI agents are revolutionizing productivity! #AI #MCP", "author": "ai_enthusiast", "likes": 142, "retweets": 38},
    {"id": "1002", "text": "Just shipped a new feature using Model Context Protocol. Mind blown! 🚀", "author": "dev_rockstar", "likes": 89, "retweets": 21},
    {"id": "1003", "text": "The future of agentic AI is here and it's more accessible than ever.", "author": "futurist_jane", "likes": 305, "retweets": 97},
]

MOCK_REDDIT_POSTS = [
    {"id": "abc1", "title": "How I built an AI agent with MCP in a weekend", "subreddit": "MachineLearning", "score": 1842, "comments": 234, "url": "https://reddit.com/r/MachineLearning/abc1", "author": "weekend_hacker"},
    {"id": "abc2", "title": "Model Context Protocol is the missing link for AI tooling", "subreddit": "artificial", "score": 967, "comments": 112, "url": "https://reddit.com/r/artificial/abc2", "author": "protocol_fan"},
    {"id": "abc3", "title": "Ask HN: What MCP servers are you running?", "subreddit": "hacking", "score": 421, "comments": 88, "url": "https://reddit.com/r/hacking/abc3", "author": "hn_mirror_bot"},
]


# ── Tool Definitions ─────────────────────────────────────────────────────────

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        # Twitter / X
        Tool(
            name="twitter_search",
            description="Search for recent tweets matching a query. Returns tweet text, author, likes, retweets.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query (supports Twitter operators)"},
                    "max_results": {"type": "integer", "default": 10, "description": "Number of tweets (1–100)"},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="twitter_post",
            description="Post a tweet. Returns the tweet ID on success.",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Tweet text (max 280 chars)"},
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="twitter_get_user_tweets",
            description="Get recent tweets from a specific Twitter user.",
            inputSchema={
                "type": "object",
                "properties": {
                    "username": {"type": "string", "description": "Twitter username (without @)"},
                    "max_results": {"type": "integer", "default": 5},
                },
                "required": ["username"],
            },
        ),
        # Reddit
        Tool(
            name="reddit_get_hot",
            description="Get the hottest posts from a subreddit.",
            inputSchema={
                "type": "object",
                "properties": {
                    "subreddit": {"type": "string", "description": "Subreddit name (without r/)"},
                    "limit": {"type": "integer", "default": 5, "description": "Number of posts"},
                },
                "required": ["subreddit"],
            },
        ),
        Tool(
            name="reddit_search",
            description="Search Reddit for posts matching a query.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "subreddit": {"type": "string", "description": "Restrict to subreddit (optional)", "default": ""},
                    "limit": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="reddit_post",
            description="Submit a new post to a subreddit.",
            inputSchema={
                "type": "object",
                "properties": {
                    "subreddit": {"type": "string", "description": "Target subreddit (without r/)"},
                    "title": {"type": "string", "description": "Post title"},
                    "text": {"type": "string", "description": "Post body (markdown)"},
                },
                "required": ["subreddit", "title", "text"],
            },
        ),
        Tool(
            name="reddit_get_comments",
            description="Get top comments from a Reddit post.",
            inputSchema={
                "type": "object",
                "properties": {
                    "post_url": {"type": "string", "description": "Full URL of the Reddit post"},
                    "limit": {"type": "integer", "default": 5},
                },
                "required": ["post_url"],
            },
        ),
    ]


# ── Tool Handlers ────────────────────────────────────────────────────────────

@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    try:
        # ── Twitter ──────────────────────────────────────────────────────────

        if name == "twitter_search":
            query = arguments["query"]
            max_results = min(arguments.get("max_results", 10), 100)

            if _twitter_available():
                client = _get_twitter_client()
                response = client.search_recent_tweets(
                    query=query,
                    max_results=max_results,
                    tweet_fields=["author_id", "public_metrics", "created_at"],
                    expansions=["author_id"],
                )
                tweets = []
                users = {u.id: u.username for u in (response.includes.get("users", []) if response.includes else [])}
                for t in (response.data or []):
                    metrics = t.public_metrics or {}
                    tweets.append({
                        "id": t.id,
                        "text": t.text,
                        "author": users.get(t.author_id, "unknown"),
                        "likes": metrics.get("like_count", 0),
                        "retweets": metrics.get("retweet_count", 0),
                    })
            else:
                tweets = [t for t in MOCK_TWEETS if query.lower() in t["text"].lower()] or MOCK_TWEETS

            lines = [f"🐦 Twitter search: **{query}**\n"]
            for t in tweets:
                lines.append(f"**@{t['author']}**: {t['text']}")
                lines.append(f"   ❤️ {t['likes']}  🔁 {t['retweets']}\n")
            suffix = "" if _twitter_available() else "\n⚠️ *Using mock data — set TWITTER_BEARER_TOKEN for live results.*"
            return [TextContent(type="text", text="\n".join(lines) + suffix)]

        elif name == "twitter_post":
            text = arguments["text"]
            if len(text) > 280:
                return [TextContent(type="text", text="❌ Tweet exceeds 280 characters.")]

            if _twitter_available():
                client = _get_twitter_client()
                response = client.create_tweet(text=text)
                tweet_id = response.data["id"]
                return [TextContent(type="text", text=f"✅ Tweet posted! ID: {tweet_id}\nText: {text}")]
            else:
                mock_id = f"mock_{int(datetime.now().timestamp())}"
                return [TextContent(type="text", text=f"✅ (Mock) Tweet would be posted:\n\"{text}\"\nMock ID: {mock_id}\n\n⚠️ Set TWITTER_API_KEY for real posting.")]

        elif name == "twitter_get_user_tweets":
            username = arguments["username"].lstrip("@")
            max_results = arguments.get("max_results", 5)

            if _twitter_available():
                client = _get_twitter_client()
                user_resp = client.get_user(username=username)
                if not user_resp.data:
                    return [TextContent(type="text", text=f"User @{username} not found.")]
                tweets_resp = client.get_users_tweets(
                    user_resp.data.id, max_results=max_results,
                    tweet_fields=["public_metrics"]
                )
                lines = [f"🐦 Tweets by @{username}:\n"]
                for t in (tweets_resp.data or []):
                    m = t.public_metrics or {}
                    lines.append(f"• {t.text}")
                    lines.append(f"  ❤️ {m.get('like_count',0)}  🔁 {m.get('retweet_count',0)}\n")
            else:
                lines = [f"🐦 (Mock) Tweets by @{username}:\n"]
                for t in MOCK_TWEETS[:max_results]:
                    lines.append(f"• {t['text']}")
                    lines.append(f"  ❤️ {t['likes']}  🔁 {t['retweets']}\n")
                lines.append("⚠️ *Using mock data — set TWITTER_BEARER_TOKEN for live results.*")
            return [TextContent(type="text", text="\n".join(lines))]

        # ── Reddit ────────────────────────────────────────────────────────────

        elif name == "reddit_get_hot":
            sub = arguments["subreddit"]
            limit = arguments.get("limit", 5)

            if _reddit_available():
                import praw
                reddit = praw.Reddit(
                    client_id=settings.reddit_client_id,
                    client_secret=settings.reddit_client_secret,
                    user_agent=settings.reddit_user_agent,
                )
                posts = []
                for p in reddit.subreddit(sub).hot(limit=limit):
                    posts.append({
                        "title": p.title, "score": p.score,
                        "comments": p.num_comments, "url": p.url,
                        "author": str(p.author), "subreddit": sub,
                    })
            else:
                posts = [{**p, "subreddit": sub} for p in MOCK_REDDIT_POSTS[:limit]]

            lines = [f"🔴 Hot posts in r/{sub}:\n"]
            for i, p in enumerate(posts, 1):
                lines.append(f"{i}. **{p['title']}**")
                lines.append(f"   👤 u/{p['author']}  ⬆️ {p['score']}  💬 {p['comments']}")
                lines.append(f"   🔗 {p['url']}\n")

            suffix = "" if _reddit_available() else "\n⚠️ *Using mock data — set REDDIT_CLIENT_ID for live results.*"
            return [TextContent(type="text", text="\n".join(lines) + suffix)]

        elif name == "reddit_search":
            query = arguments["query"]
            sub = arguments.get("subreddit", "all") or "all"
            limit = arguments.get("limit", 5)

            if _reddit_available():
                import praw
                reddit = praw.Reddit(
                    client_id=settings.reddit_client_id,
                    client_secret=settings.reddit_client_secret,
                    user_agent=settings.reddit_user_agent,
                )
                posts = []
                for p in reddit.subreddit(sub).search(query, limit=limit):
                    posts.append({
                        "title": p.title, "score": p.score,
                        "comments": p.num_comments, "url": p.url,
                        "author": str(p.author), "subreddit": p.subreddit.display_name,
                    })
            else:
                posts = [p for p in MOCK_REDDIT_POSTS if query.lower() in p["title"].lower()] or MOCK_REDDIT_POSTS
                posts = posts[:limit]

            lines = [f"🔍 Reddit search: **{query}** in r/{sub}\n"]
            for i, p in enumerate(posts, 1):
                lines.append(f"{i}. **{p['title']}** (r/{p['subreddit']})")
                lines.append(f"   👤 u/{p['author']}  ⬆️ {p['score']}  💬 {p['comments']}")
                lines.append(f"   🔗 {p['url']}\n")

            suffix = "" if _reddit_available() else "\n⚠️ *Using mock data — set REDDIT_CLIENT_ID for live results.*"
            return [TextContent(type="text", text="\n".join(lines) + suffix)]

        elif name == "reddit_post":
            sub = arguments["subreddit"]
            title = arguments["title"]
            text = arguments["text"]

            if _reddit_available():
                import praw
                reddit = praw.Reddit(
                    client_id=settings.reddit_client_id,
                    client_secret=settings.reddit_client_secret,
                    user_agent=settings.reddit_user_agent,
                )
                submission = reddit.subreddit(sub).submit(title, selftext=text)
                return [TextContent(type="text", text=f"✅ Posted to r/{sub}!\n🔗 {submission.url}")]
            else:
                return [TextContent(type="text", text=f"✅ (Mock) Post would be submitted to r/{sub}:\n**{title}**\n\n{text}\n\n⚠️ Set REDDIT_CLIENT_ID for real posting.")]

        elif name == "reddit_get_comments":
            url = arguments["post_url"]
            limit = arguments.get("limit", 5)

            if _reddit_available():
                import praw
                reddit = praw.Reddit(
                    client_id=settings.reddit_client_id,
                    client_secret=settings.reddit_client_secret,
                    user_agent=settings.reddit_user_agent,
                )
                submission = reddit.submission(url=url)
                submission.comments.replace_more(limit=0)
                lines = [f"💬 Top comments:\n"]
                for c in submission.comments[:limit]:
                    lines.append(f"**u/{c.author}** (⬆️ {c.score}):")
                    lines.append(c.body[:300])
                    lines.append("")
            else:
                lines = ["💬 (Mock) Top comments:\n",
                         "**u/techie_expert** (⬆️ 342):\nThis is exactly what I've been waiting for. MCP changes everything for AI tooling.\n",
                         "**u/skeptical_sam** (⬆️ 89):\nInteresting approach, but how does it handle rate limits?\n",
                         "\n⚠️ *Using mock data — set REDDIT_CLIENT_ID for live results.*"]
            return [TextContent(type="text", text="\n".join(lines))]

        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]

    except Exception as e:
        return [TextContent(type="text", text=f"❌ Error in {name}: {e}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
