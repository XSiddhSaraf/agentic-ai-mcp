"""
Tests for the FileSystem MCP Server.
Uses an MCP client subprocess to call each tool.
"""
import asyncio
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

# Point workspace to a temp dir for tests
import os
os.environ["WORKSPACE_DIR"] = tempfile.mkdtemp()

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.mark.asyncio
async def test_filesystem_server_tools():
    """Verify the filesystem server starts and lists tools via MCP protocol."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from contextlib import AsyncExitStack

    server_script = Path(__file__).parent.parent / "mcp_servers" / "server_filesystem.py"

    async with AsyncExitStack() as stack:
        params = StdioServerParameters(command=sys.executable, args=[str(server_script)])
        transport = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(*transport))
        await session.initialize()

        tools = await session.list_tools()
        tool_names = {t.name for t in tools.tools}

        assert "list_directory" in tool_names
        assert "read_file" in tool_names
        assert "write_file" in tool_names
        assert "delete_file" in tool_names


@pytest.mark.asyncio
async def test_write_and_read_file():
    """Write a file then read it back via MCP tools."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from contextlib import AsyncExitStack

    server_script = Path(__file__).parent.parent / "mcp_servers" / "server_filesystem.py"

    async with AsyncExitStack() as stack:
        params = StdioServerParameters(command=sys.executable, args=[str(server_script)])
        transport = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(*transport))
        await session.initialize()

        # Write
        result = await session.call_tool("write_file", {"path": "test.txt", "content": "hello MCP"})
        assert any("Written" in c.text for c in result.content if hasattr(c, "text"))

        # Read back
        result = await session.call_tool("read_file", {"path": "test.txt"})
        assert any("hello MCP" in c.text for c in result.content if hasattr(c, "text"))
