# 🤖 Agentic AI with MCP — Model Context Protocol

A full-stack agentic AI application connecting **Google Gemini 2.0 Flash** to social media platforms and your file system via the **Model Context Protocol (MCP)**.

```
┌─────────────────────────────────────────────────────────────┐
│  Next.js Frontend (Chat + Tool Viewer + File Browser)        │
├─────────────────────────────────────────────────────────────┤
│  FastAPI Backend (WebSocket + REST)                          │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  AI Agent (Gemini 2.0 Flash)                          │   │
│  │     ├── MCP: FileSystem  (read/write/list files)      │   │
│  │     ├── MCP: Social      (Twitter/X, Reddit)          │   │
│  │     └── MCP: Web         (DuckDuckGo, scrape)         │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- A [Gemini API key](https://aistudio.google.com/)

### 1. Configure environment

```bash
cp .env.example .env
# Edit .env — set GEMINI_API_KEY at minimum
```

### 2. Backend

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
mkdir -p workspace
uvicorn main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install --legacy-peer-deps
npm run dev   # http://localhost:3000
```

### 4. Docker (all-in-one)

```bash
docker-compose up --build
```

## 🧰 Available MCP Tools

| Server | Tool | Description |
|--------|------|-------------|
| FileSystem | `list_directory` | List workspace files |
| FileSystem | `read_file` | Read a file |
| FileSystem | `write_file` | Write/create a file |
| FileSystem | `append_file` | Append to a file |
| FileSystem | `delete_file` | Delete a file |
| FileSystem | `create_directory` | Create a directory |
| FileSystem | `move_file` | Move/rename a file |
| Social | `twitter_search` | Search recent tweets |
| Social | `twitter_post` | Post a tweet |
| Social | `twitter_get_user_tweets` | Get user's tweets |
| Social | `reddit_get_hot` | Hot posts from subreddit |
| Social | `reddit_search` | Search Reddit |
| Social | `reddit_post` | Submit a Reddit post |
| Social | `reddit_get_comments` | Get post comments |
| Web | `web_search` | DuckDuckGo search |
| Web | `web_scrape` | Scrape URL content |
| Web | `web_get_links` | Get all links from a URL |

## 🔑 API Keys

| Key | Required | Get it from |
|-----|----------|-------------|
| `GEMINI_API_KEY` | ✅ Yes | [Google AI Studio](https://aistudio.google.com/) |
| `TWITTER_BEARER_TOKEN` | Optional | [developer.twitter.com](https://developer.twitter.com/) |
| `REDDIT_CLIENT_ID` | Optional | [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps) |

> **Note**: Social media tools use realistic mock data when API keys are not set, so the app is fully functional for demos without any credentials.

## 🧪 Running Tests

```bash
cd backend
python -m pytest tests/ -v
```

## 📁 Project Structure

```
agentic-ai-mcp/
├── backend/
│   ├── main.py                      # FastAPI app (REST + WebSocket)
│   ├── config.py                    # Settings (Pydantic)
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── agent/
│   │   ├── agent.py                 # Gemini agentic loop + MCP client
│   │   └── memory.py                # Conversation history
│   ├── mcp_servers/
│   │   ├── server_filesystem.py     # FileSystem MCP server
│   │   ├── server_social.py         # Social Media MCP server
│   │   └── server_web.py            # Web MCP server
│   └── tests/
│       └── test_filesystem_server.py
├── frontend/
│   ├── app/
│   │   ├── page.tsx                 # Main chat UI
│   │   ├── layout.tsx
│   │   └── globals.css
│   ├── package.json
│   ├── next.config.mjs
│   └── Dockerfile
├── docker-compose.yml
└── .env.example
```

## 💬 Example Prompts

- *"Search the web for the latest AI agent news and save a summary to ai_news.txt"*
- *"Get the top 5 hot posts from r/MachineLearning"*
- *"Search Twitter for #ModelContextProtocol and summarize what people are saying"*
- *"Create a notes.md file and write my to-do list there"*
- *"Scrape https://example.com and tell me what it's about"*
