"""
In-memory conversation history manager with optional JSON persistence.
"""
import json
from pathlib import Path
from datetime import datetime
from typing import Optional


class ConversationMemory:
    """
    Stores chat history per session_id.
    Each message: {"role": "user"|"assistant", "content": str, "timestamp": str}
    """

    def __init__(self, persist_dir: Optional[str] = None):
        self._history: dict[str, list[dict]] = {}
        self._persist_dir = Path(persist_dir) if persist_dir else None
        if self._persist_dir:
            self._persist_dir.mkdir(parents=True, exist_ok=True)

    def add_message(self, session_id: str, role: str, content: str) -> None:
        if session_id not in self._history:
            self._history[session_id] = []
        self._history[session_id].append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
        })
        if self._persist_dir:
            self._save(session_id)

    def get_history(self, session_id: str) -> list[dict]:
        if self._persist_dir and session_id not in self._history:
            self._load(session_id)
        return self._history.get(session_id, [])

    def get_history_for_gemini(self, session_id: str) -> list[dict]:
        """Return history without timestamps (clean for LLM APIs)."""
        return [
            {"role": msg["role"], "content": msg["content"]}
            for msg in self.get_history(session_id)
        ]

    def clear(self, session_id: str) -> None:
        self._history.pop(session_id, None)
        if self._persist_dir:
            path = self._persist_dir / f"{session_id}.json"
            path.unlink(missing_ok=True)

    def list_sessions(self) -> list[str]:
        return list(self._history.keys())

    def _save(self, session_id: str) -> None:
        path = self._persist_dir / f"{session_id}.json"
        path.write_text(json.dumps(self._history[session_id], indent=2), encoding="utf-8")

    def _load(self, session_id: str) -> None:
        path = self._persist_dir / f"{session_id}.json"
        if path.exists():
            self._history[session_id] = json.loads(path.read_text(encoding="utf-8"))


# Global memory instance
memory = ConversationMemory(persist_dir="./workspace/.sessions")
