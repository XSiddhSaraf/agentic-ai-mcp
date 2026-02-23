"""
FastAPI main application.
Provides REST and WebSocket endpoints for the agent.
"""
import asyncio
import json
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import get_settings
from agent.agent import get_agent
from agent.memory import memory

settings = get_settings()

app = FastAPI(
    title="Agentic AI MCP Server",
    description="AI agent with MCP tool access to filesystem, social media, and the web.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure workspace exists
Path(settings.workspace_dir).mkdir(parents=True, exist_ok=True)


# ── Pydantic Models ──────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ClearRequest(BaseModel):
    session_id: str


# ── REST Endpoints ────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


@app.get("/api/tools")
async def list_tools():
    """List all MCP tools available to the agent."""
    agent = await get_agent()
    tools = await agent.list_tools()
    return {"tools": tools, "count": len(tools)}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Single-turn chat (blocking, non-streaming)."""
    session_id = req.session_id or str(uuid.uuid4())

    memory.add_message(session_id, "user", req.message)
    history = memory.get_history_for_gemini(session_id)[:-1]  # exclude current msg

    agent = await get_agent()
    result = await agent.chat(req.message, history)

    memory.add_message(session_id, "assistant", result["response"])

    return {
        "session_id": session_id,
        "response": result["response"],
        "tool_calls": result["tool_calls"],
    }


@app.post("/api/clear")
async def clear_history(req: ClearRequest):
    """Clear conversation history for a session."""
    memory.clear(req.session_id)
    return {"cleared": True, "session_id": req.session_id}


@app.get("/api/files")
async def list_files():
    """List all files in the workspace."""
    workspace = Path(settings.workspace_dir)
    files = []
    for p in sorted(workspace.rglob("*")):
        if p.is_file() and ".sessions" not in str(p):
            stat = p.stat()
            files.append({
                "path": str(p.relative_to(workspace)),
                "size": stat.st_size,
                "modified": stat.st_mtime,
            })
    return {"files": files, "workspace": str(workspace.resolve())}


@app.get("/api/files/read")
async def read_file(path: str):
    """Read a file from the workspace."""
    workspace = Path(settings.workspace_dir).resolve()
    target = (workspace / path).resolve()

    if not str(target).startswith(str(workspace)):
        raise HTTPException(status_code=403, detail="Access denied")
    if not target.exists():
        raise HTTPException(status_code=404, detail="File not found")

    content = target.read_text(encoding="utf-8", errors="replace")
    return {"path": path, "content": content}


# ── WebSocket Streaming ───────────────────────────────────────────────────────

@app.websocket("/api/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket endpoint for streaming agentic responses.
    
    Client sends: {"message": "...", "session_id": "..."}
    Server streams: {"type": "text"|"tool_call"|"tool_result"|"done"|"error", ...}
    """
    await websocket.accept()

    try:
        agent = await get_agent()

        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)

            message = payload.get("message", "")
            session_id = payload.get("session_id") or str(uuid.uuid4())

            if not message.strip():
                await websocket.send_json({"type": "error", "content": "Empty message"})
                continue

            memory.add_message(session_id, "user", message)
            history = memory.get_history_for_gemini(session_id)[:-1]

            full_response = []

            async for event in agent.chat_stream(message, history):
                await websocket.send_json(event)

                if event["type"] == "text":
                    full_response.append(event["content"])

                if event["type"] in ("done", "error"):
                    break

            final_text = "".join(full_response)
            if final_text:
                memory.add_message(session_id, "assistant", final_text)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_json({"type": "error", "content": str(e)})
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.app_port, reload=settings.debug)
