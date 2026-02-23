"""
Web MCP Server
Tools: web_search (DuckDuckGo), web_scrape, web_summarize
No API key required for DuckDuckGo search.
"""
import asyncio
import sys
from pathlib import Path
from typing import Any

import httpx
from bs4 import BeautifulSoup
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

sys.path.insert(0, str(Path(__file__).parent.parent))

app = Server("web-mcp")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )
}


async def _ddg_search(query: str, max_results: int = 8) -> list[dict]:
    """DuckDuckGo search via their HTML endpoint — no API key needed."""
    try:
        from duckduckgo_search import DDGS
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                })
        return results
    except Exception as e:
        return [{"title": "Search error", "url": "", "snippet": str(e)}]


async def _scrape_url(url: str, max_chars: int = 4000) -> str:
    """Fetch a URL and return cleaned plain text."""
    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        # Remove scripts, styles, nav
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
        # Collapse blank lines
        lines = [l for l in text.splitlines() if l.strip()]
        return "\n".join(lines)[:max_chars]


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="web_search",
            description=(
                "Search the web using DuckDuckGo. "
                "Returns titles, URLs, and snippets. No API key required."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum results to return (default 6)",
                        "default": 6,
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="web_scrape",
            description="Fetch and extract clean text content from a URL.",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to scrape"},
                    "max_chars": {
                        "type": "integer",
                        "description": "Max characters to return (default 4000)",
                        "default": 4000,
                    },
                },
                "required": ["url"],
            },
        ),
        Tool(
            name="web_get_links",
            description="Get all hyperlinks from a webpage.",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to extract links from"},
                    "max_links": {"type": "integer", "default": 20},
                },
                "required": ["url"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    try:
        if name == "web_search":
            query = arguments["query"]
            max_results = arguments.get("max_results", 6)
            results = await _ddg_search(query, max_results)
            if not results:
                return [TextContent(type="text", text="No results found.")]
            lines = [f"🔍 Search results for: **{query}**\n"]
            for i, r in enumerate(results, 1):
                lines.append(f"{i}. **{r['title']}**")
                lines.append(f"   🔗 {r['url']}")
                lines.append(f"   {r['snippet']}\n")
            return [TextContent(type="text", text="\n".join(lines))]

        elif name == "web_scrape":
            url = arguments["url"]
            max_chars = arguments.get("max_chars", 4000)
            content = await _scrape_url(url, max_chars)
            return [TextContent(type="text", text=f"📄 Content from {url}:\n\n{content}")]

        elif name == "web_get_links":
            url = arguments["url"]
            max_links = arguments.get("max_links", 20)
            async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15) as client:
                resp = await client.get(url)
                soup = BeautifulSoup(resp.text, "html.parser")
                links = []
                for a in soup.find_all("a", href=True)[:max_links]:
                    href = a["href"]
                    text = a.get_text(strip=True) or href
                    links.append(f"• [{text}]({href})")
            return [TextContent(type="text", text="\n".join(links) or "No links found.")]

        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]

    except Exception as e:
        return [TextContent(type="text", text=f"❌ Error in {name}: {e}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
