"""
Core Agentic Loop using Google Gemini + MCP Client.
Uses the new google.genai SDK (google-genai package).
Connects to all three MCP servers, discovers their tools,
and runs an agentic loop until the task is complete.
"""
import asyncio
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import AsyncGenerator, Any

from google import genai
from google.genai import types as genai_types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import get_settings

settings = get_settings()

SYSTEM_PROMPT = """You are an intelligent AI assistant with access to powerful tools for:
1. **File System** — reading, writing, listing, and managing files in a workspace
2. **Social Media** — searching and posting to Twitter/X and Reddit
3. **Web** — searching the web and scraping URLs

When given a task:
- Break it down into clear steps
- Use the available tools to complete each step
- Explain what you're doing as you go
- Summarize your results clearly at the end

Always be helpful, accurate, and thorough."""


class MCPAgent:
    """
    Agentic AI powered by Gemini 2.0 Flash with multi-server MCP tool access.
    Supports streaming responses via async generators.
    """

    def __init__(self):
        self.sessions: list[ClientSession] = []
        self.tool_schemas: list[dict] = []   # Raw MCP tool schemas
        self.tool_map: dict[str, tuple[ClientSession, str]] = {}
        self.exit_stack = AsyncExitStack()
        self._initialized = False
        self._client: genai.Client | None = None

    async def initialize(self):
        if self._initialized:
            return

        # Create Gemini client
        self._client = genai.Client(api_key=settings.gemini_api_key or "placeholder")

        servers = [
            ("filesystem", Path(__file__).parent.parent / "mcp_servers" / "server_filesystem.py"),
            ("social",     Path(__file__).parent.parent / "mcp_servers" / "server_social.py"),
            ("web",        Path(__file__).parent.parent / "mcp_servers" / "server_web.py"),
        ]

        for server_name, script_path in servers:
            try:
                params = StdioServerParameters(
                    command=sys.executable,
                    args=[str(script_path)],
                    env=None,
                )
                stdio_transport = await self.exit_stack.enter_async_context(
                    stdio_client(params)
                )
                read, write = stdio_transport
                session = await self.exit_stack.enter_async_context(
                    ClientSession(read, write)
                )
                await session.initialize()

                tool_list = await session.list_tools()
                for tool in tool_list.tools:
                    schema = tool.inputSchema or {"type": "object", "properties": {}}
                    # Remove additionalProperties if present (Gemini doesn't support it)
                    schema.pop("additionalProperties", None)
                    self.tool_schemas.append({
                        "name": tool.name,
                        "description": tool.description or "",
                        "parameters": schema,
                    })
                    self.tool_map[tool.name] = (session, server_name)

                self.sessions.append(session)
                print(f"[Agent] Connected to {server_name} server ({len(tool_list.tools)} tools)", file=sys.stderr)

            except Exception as e:
                print(f"[Agent] Warning: Could not start {server_name} server: {e}", file=sys.stderr)

        self._initialized = True

    def _build_gemini_tools(self) -> list[genai_types.Tool]:
        """Convert MCP tool schema list into Gemini Tool format."""
        if not self.tool_schemas:
            return []

        declarations = [
            genai_types.FunctionDeclaration(
                name=t["name"],
                description=t["description"],
                parameters=t["parameters"],
            )
            for t in self.tool_schemas
        ]
        return [genai_types.Tool(function_declarations=declarations)]

    async def _call_mcp_tool(self, tool_name: str, arguments: dict) -> str:
        if tool_name not in self.tool_map:
            return f"Tool '{tool_name}' not found."
        session, _ = self.tool_map[tool_name]
        try:
            result = await session.call_tool(tool_name, arguments)
            texts = [c.text for c in (result.content or []) if hasattr(c, "text")]
            return "\n".join(texts) or "(no output)"
        except Exception as e:
            return f"Error calling {tool_name}: {e}"

    async def chat_stream(
        self,
        message: str,
        history: list[dict],
    ) -> AsyncGenerator[dict, None]:
        """Stream agentic events: text | tool_call | tool_result | done | error"""
        await self.initialize()
        assert self._client is not None

        # Build conversation history for Gemini
        contents: list[genai_types.Content] = []
        for msg in history:
            role = "user" if msg["role"] == "user" else "model"
            contents.append(genai_types.Content(
                role=role,
                parts=[genai_types.Part.from_text(text=msg["content"])]
            ))
        # Add current user message
        contents.append(genai_types.Content(
            role="user",
            parts=[genai_types.Part.from_text(text=message)]
        ))

        config = genai_types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=self._build_gemini_tools() or None,
        )

        try:
            max_iterations = 10
            iteration = 0

            while iteration < max_iterations:
                iteration += 1

                response = await asyncio.to_thread(
                    self._client.models.generate_content,
                    model="gemini-2.5-flash",
                    contents=contents,
                    config=config,
                )

                candidate = response.candidates[0]
                content = candidate.content

                text_parts = []
                function_calls = []

                for part in (content.parts or []):
                    if part.text:
                        text_parts.append(part.text)
                    if part.function_call:
                        function_calls.append(part.function_call)

                if text_parts:
                    yield {"type": "text", "content": "".join(text_parts)}

                if not function_calls:
                    break

                # Add model response to history
                contents.append(content)

                # Execute tools + collect responses
                tool_response_parts = []
                for fc in function_calls:
                    tool_name = fc.name
                    tool_args = dict(fc.args) if fc.args else {}

                    yield {"type": "tool_call", "tool": tool_name, "args": tool_args}

                    result_text = await self._call_mcp_tool(tool_name, tool_args)

                    yield {"type": "tool_result", "tool": tool_name, "result": result_text}

                    tool_response_parts.append(
                        genai_types.Part.from_function_response(
                            name=tool_name,
                            response={"result": result_text},
                        )
                    )

                # Feed tool results back
                contents.append(genai_types.Content(
                    role="user",
                    parts=tool_response_parts,
                ))

            yield {"type": "done"}

        except Exception as e:
            yield {"type": "error", "content": str(e)}

    async def chat(self, message: str, history: list[dict]) -> dict:
        texts = []
        tool_calls = []
        async for event in self.chat_stream(message, history):
            if event["type"] == "text":
                texts.append(event["content"])
            elif event["type"] == "tool_call":
                tool_calls.append({"tool": event["tool"], "args": event["args"]})
            elif event["type"] == "error":
                return {"response": f"Error: {event['content']}", "tool_calls": tool_calls}
        return {"response": "".join(texts), "tool_calls": tool_calls}

    async def list_tools(self) -> list[dict]:
        await self.initialize()
        return [
            {
                "name": name,
                "server": server,
                "description": next((t["description"] for t in self.tool_schemas if t["name"] == name), ""),
            }
            for name, (_, server) in self.tool_map.items()
        ]

    async def close(self):
        await self.exit_stack.aclose()


_agent: MCPAgent | None = None


async def get_agent() -> MCPAgent:
    global _agent
    if _agent is None:
        _agent = MCPAgent()
        await _agent.initialize()
    return _agent
