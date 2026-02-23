"""
FileSystem MCP Server
Exposes tools to read, write, list, delete, and move files
within the configured workspace directory.
"""
import asyncio
import os
import shutil
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool,
    TextContent,
    Resource,
    ResourceContents,
)

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import get_settings

settings = get_settings()
WORKSPACE = Path(settings.workspace_dir).resolve()
WORKSPACE.mkdir(parents=True, exist_ok=True)

app = Server("filesystem-mcp")


def _safe_path(rel_path: str) -> Path:
    """Resolve a relative path inside the workspace, blocking traversal."""
    resolved = (WORKSPACE / rel_path).resolve()
    if not str(resolved).startswith(str(WORKSPACE)):
        raise ValueError(f"Path traversal denied: {rel_path!r}")
    return resolved


# ── Resources ──────────────────────────────────────────────────────────────────

@app.list_resources()
async def list_resources() -> list[Resource]:
    resources = []
    for p in WORKSPACE.rglob("*"):
        if p.is_file():
            rel = p.relative_to(WORKSPACE)
            resources.append(
                Resource(
                    uri=f"file://{rel}",
                    name=str(rel),
                    description=f"File: {rel}",
                    mimeType="text/plain",
                )
            )
    return resources


@app.read_resource()
async def read_resource(uri: str) -> ResourceContents:
    rel = uri.removeprefix("file://")
    path = _safe_path(rel)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {rel}")
    content = path.read_text(encoding="utf-8", errors="replace")
    return ResourceContents(uri=uri, text=content, mimeType="text/plain")


# ── Tools ───────────────────────────────────────────────────────────────────────

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="list_directory",
            description="List files and folders inside the workspace directory.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path inside workspace (default: root '.')",
                        "default": ".",
                    }
                },
                "required": [],
            },
        ),
        Tool(
            name="read_file",
            description="Read the contents of a file in the workspace.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path to the file"}
                },
                "required": ["path"],
            },
        ),
        Tool(
            name="write_file",
            description="Write or overwrite a file in the workspace.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path to the file"},
                    "content": {"type": "string", "description": "Text content to write"},
                },
                "required": ["path", "content"],
            },
        ),
        Tool(
            name="append_file",
            description="Append text to an existing file (creates it if absent).",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path to the file"},
                    "content": {"type": "string", "description": "Text to append"},
                },
                "required": ["path", "content"],
            },
        ),
        Tool(
            name="delete_file",
            description="Delete a file from the workspace.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path to the file"}
                },
                "required": ["path"],
            },
        ),
        Tool(
            name="create_directory",
            description="Create a directory (and any missing parents) inside the workspace.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path of the new directory"}
                },
                "required": ["path"],
            },
        ),
        Tool(
            name="move_file",
            description="Move or rename a file within the workspace.",
            inputSchema={
                "type": "object",
                "properties": {
                    "source": {"type": "string", "description": "Source relative path"},
                    "destination": {"type": "string", "description": "Destination relative path"},
                },
                "required": ["source", "destination"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    try:
        if name == "list_directory":
            rel = arguments.get("path", ".")
            target = _safe_path(rel)
            if not target.exists():
                return [TextContent(type="text", text=f"Directory '{rel}' does not exist.")]
            entries = []
            for item in sorted(target.iterdir()):
                kind = "📁" if item.is_dir() else "📄"
                entries.append(f"{kind} {item.relative_to(WORKSPACE)}")
            return [TextContent(type="text", text="\n".join(entries) or "(empty)")]

        elif name == "read_file":
            path = _safe_path(arguments["path"])
            return [TextContent(type="text", text=path.read_text(encoding="utf-8", errors="replace"))]

        elif name == "write_file":
            path = _safe_path(arguments["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(arguments["content"], encoding="utf-8")
            return [TextContent(type="text", text=f"✅ Written {path.relative_to(WORKSPACE)}")]

        elif name == "append_file":
            path = _safe_path(arguments["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(arguments["content"])
            return [TextContent(type="text", text=f"✅ Appended to {path.relative_to(WORKSPACE)}")]

        elif name == "delete_file":
            path = _safe_path(arguments["path"])
            path.unlink(missing_ok=True)
            return [TextContent(type="text", text=f"🗑️ Deleted {arguments['path']}")]

        elif name == "create_directory":
            path = _safe_path(arguments["path"])
            path.mkdir(parents=True, exist_ok=True)
            return [TextContent(type="text", text=f"📁 Created {arguments['path']}")]

        elif name == "move_file":
            src = _safe_path(arguments["source"])
            dst = _safe_path(arguments["destination"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            return [TextContent(type="text", text=f"✅ Moved {arguments['source']} → {arguments['destination']}")]

        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]

    except Exception as e:
        return [TextContent(type="text", text=f"❌ Error: {e}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
