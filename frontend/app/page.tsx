'use client';

import { useState, useRef, useEffect, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
    Send, Trash2, Bot, User, Wrench, CheckCircle, AlertCircle,
    FileText, FolderOpen, Globe, Twitter, MessageSquare, Zap,
    ChevronDown, ChevronRight, X, RefreshCw, ExternalLink
} from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';

// ── Types ─────────────────────────────────────────────────────────────────────

interface Message {
    id: string;
    role: 'user' | 'assistant';
    content: string;
    toolEvents?: ToolEvent[];
}

interface ToolEvent {
    id: string;
    type: 'tool_call' | 'tool_result' | 'error';
    tool?: string;
    args?: Record<string, unknown>;
    result?: string;
    error?: string;
    expanded: boolean;
    server?: string;
}

interface MCPTool {
    name: string;
    server: string;
    description: string;
}

interface WorkspaceFile {
    path: string;
    size: number;
    modified: number;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function genId() { return Math.random().toString(36).slice(2); }

function getServerIcon(toolName: string): string {
    if (['list_directory', 'read_file', 'write_file', 'append_file', 'delete_file', 'create_directory', 'move_file'].includes(toolName)) return '📁';
    if (['twitter_search', 'twitter_post', 'twitter_get_user_tweets', 'reddit_get_hot', 'reddit_search', 'reddit_post', 'reddit_get_comments'].includes(toolName)) return '📱';
    return '🌐';
}

function getServerClass(toolName: string): string {
    if (['list_directory', 'read_file', 'write_file', 'append_file', 'delete_file', 'create_directory', 'move_file'].includes(toolName)) return 'fs';
    if (toolName.startsWith('twitter') || toolName.startsWith('reddit')) return 'social';
    return 'web';
}

function formatBytes(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const SUGGESTIONS = [
    '🔍 Search the web for latest AI agent news',
    '📁 List files in the workspace',
    '🐦 Search Twitter for #MCP posts',
    '📝 Write a summary and save it to a file',
    '🔴 Get hot posts from r/MachineLearning',
    '🌐 Scrape and summarize a webpage',
];

// ── Main Component ────────────────────────────────────────────────────────────

export default function Home() {
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState('');
    const [isStreaming, setIsStreaming] = useState(false);
    const [sessionId] = useState(() => genId());
    const [panel, setPanel] = useState<'activity' | 'tools'>('activity');
    const [allToolEvents, setAllToolEvents] = useState<ToolEvent[]>([]);
    const [mcpTools, setMcpTools] = useState<MCPTool[]>([]);
    const [workspaceFiles, setWorkspaceFiles] = useState<WorkspaceFile[]>([]);
    const [selectedFile, setSelectedFile] = useState<{ path: string; content: string } | null>(null);
    const [wsStatus, setWsStatus] = useState<'connecting' | 'connected' | 'disconnected'>('disconnected');

    const wsRef = useRef<WebSocket | null>(null);
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLTextAreaElement>(null);
    const currentMsgIdRef = useRef<string | null>(null);

    // ── Auto scroll ──────────────────────────────────────────────────────────────

    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages]);

    // ── Fetch tools & files ───────────────────────────────────────────────────────

    const fetchTools = useCallback(async () => {
        try {
            const r = await fetch(`${API}/api/tools`);
            if (r.ok) { const d = await r.json(); setMcpTools(d.tools ?? []); }
        } catch { /* backend not up yet */ }
    }, []);

    const fetchFiles = useCallback(async () => {
        try {
            const r = await fetch(`${API}/api/files`);
            if (r.ok) { const d = await r.json(); setWorkspaceFiles(d.files ?? []); }
        } catch { /* ignore */ }
    }, []);

    useEffect(() => { fetchTools(); fetchFiles(); }, [fetchTools, fetchFiles]);

    // ── WebSocket ────────────────────────────────────────────────────────────────

    const connectWS = useCallback(() => {
        if (wsRef.current?.readyState === WebSocket.OPEN) return;

        setWsStatus('connecting');
        const ws = new WebSocket(`${WS_URL}/api/ws/chat`);
        wsRef.current = ws;

        ws.onopen = () => setWsStatus('connected');
        ws.onclose = () => { setWsStatus('disconnected'); wsRef.current = null; };
        ws.onerror = () => setWsStatus('disconnected');

        ws.onmessage = (e) => {
            const event = JSON.parse(e.data);
            const msgId = currentMsgIdRef.current;
            if (!msgId) return;

            if (event.type === 'text') {
                setMessages(prev => prev.map(m => m.id === msgId
                    ? { ...m, content: m.content + event.content }
                    : m
                ));
            } else if (event.type === 'tool_call') {
                const te: ToolEvent = {
                    id: genId(), type: 'tool_call',
                    tool: event.tool, args: event.args, expanded: true,
                    server: getServerClass(event.tool),
                };
                setAllToolEvents(prev => [...prev, te]);
                setMessages(prev => prev.map(m => m.id === msgId
                    ? { ...m, toolEvents: [...(m.toolEvents ?? []), te] }
                    : m
                ));
            } else if (event.type === 'tool_result') {
                const te: ToolEvent = {
                    id: genId(), type: 'tool_result',
                    tool: event.tool, result: event.result, expanded: false,
                    server: getServerClass(event.tool),
                };
                setAllToolEvents(prev => [...prev, te]);
                setMessages(prev => prev.map(m => m.id === msgId
                    ? { ...m, toolEvents: [...(m.toolEvents ?? []), te] }
                    : m
                ));
                fetchFiles(); // refresh file tree on tool results
            } else if (event.type === 'done' || event.type === 'error') {
                setIsStreaming(false);
                if (event.type === 'error') {
                    setMessages(prev => prev.map(m => m.id === msgId
                        ? { ...m, content: m.content + `\n\n❌ Error: ${event.content}` }
                        : m
                    ));
                }
            }
        };
    }, [fetchFiles]);

    useEffect(() => {
        connectWS();
        return () => wsRef.current?.close();
    }, [connectWS]);

    // ── Send message ─────────────────────────────────────────────────────────────

    const sendMessage = useCallback((text?: string) => {
        const msg = (text ?? input).trim();
        if (!msg || isStreaming) return;

        setInput('');

        const userMsg: Message = { id: genId(), role: 'user', content: msg };
        const assistantMsg: Message = { id: genId(), role: 'assistant', content: '', toolEvents: [] };
        currentMsgIdRef.current = assistantMsg.id;

        setMessages(prev => [...prev, userMsg, assistantMsg]);
        setIsStreaming(true);

        if (wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ message: msg, session_id: sessionId }));
        } else {
            // Fallback to REST
            fetch(`${API}/api/chat`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: msg, session_id: sessionId }),
            })
                .then(r => r.json())
                .then(d => {
                    setMessages(prev => prev.map(m => m.id === assistantMsg.id
                        ? { ...m, content: d.response }
                        : m
                    ));
                    setIsStreaming(false);
                    fetchFiles();
                })
                .catch(err => {
                    setMessages(prev => prev.map(m => m.id === assistantMsg.id
                        ? { ...m, content: `❌ Could not reach backend: ${err.message}. Please ensure backend is running.` }
                        : m
                    ));
                    setIsStreaming(false);
                });
        }
    }, [input, isStreaming, sessionId, fetchFiles]);

    const clearChat = useCallback(() => {
        setMessages([]);
        setAllToolEvents([]);
        fetch(`${API}/api/clear`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId }),
        }).catch(() => { });
    }, [sessionId]);

    // ── File viewer ───────────────────────────────────────────────────────────────

    const openFile = async (path: string) => {
        try {
            const r = await fetch(`${API}/api/files/read?path=${encodeURIComponent(path)}`);
            if (r.ok) {
                const d = await r.json();
                setSelectedFile({ path, content: d.content });
            }
        } catch { /* ignore */ }
    };

    // ── Keyboard ─────────────────────────────────────────────────────────────────

    const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    };

    const adjustHeight = (el: HTMLTextAreaElement) => {
        el.style.height = 'auto';
        el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
    };

    // ── Tool event toggle ─────────────────────────────────────────────────────────

    const toggleEvent = (msgId: string, eventId: string) => {
        setMessages(prev => prev.map(m => m.id === msgId
            ? { ...m, toolEvents: m.toolEvents?.map(te => te.id === eventId ? { ...te, expanded: !te.expanded } : te) }
            : m
        ));
    };

    // ── Render ────────────────────────────────────────────────────────────────────

    return (
        <div className="app-shell">
            {/* ── Sidebar ── */}
            <aside className="sidebar">
                <div className="sidebar-header">
                    <div className="logo-icon">🤖</div>
                    <span className="logo-text">AgentMCP</span>
                </div>

                <div className="sidebar-section">
                    <div className="sidebar-section-label">Workspace Files</div>
                    <button className="sidebar-nav-item" onClick={fetchFiles}>
                        <RefreshCw size={14} className="nav-icon" />
                        Refresh
                    </button>
                </div>

                <div className="file-tree">
                    {workspaceFiles.length === 0 ? (
                        <div className="empty-state" style={{ padding: '20px 10px' }}>
                            <div className="empty-state-icon">📂</div>
                            <div className="empty-state-text">No files yet</div>
                        </div>
                    ) : (
                        workspaceFiles.map(f => (
                            <div
                                key={f.path}
                                className={`file-item ${selectedFile?.path === f.path ? 'selected' : ''}`}
                                onClick={() => openFile(f.path)}
                                title={f.path}
                            >
                                <FileText size={12} />
                                <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis' }}>{f.path}</span>
                                <span style={{ fontSize: 10, color: 'var(--text-muted)', flexShrink: 0 }}>{formatBytes(f.size)}</span>
                            </div>
                        ))
                    )}
                </div>
            </aside>

            {/* ── Main ── */}
            <div className="main-content">
                {/* Header */}
                <header className="top-header">
                    <div>
                        <div className="header-title">Agentic AI Assistant</div>
                        <div className="header-subtitle">Powered by Gemini 2.0 Flash + MCP</div>
                    </div>
                    <div className="header-badges">
                        <div className={`badge ${wsStatus === 'connected' ? 'badge-online' : ''}`} style={wsStatus !== 'connected' ? { background: 'rgba(244,63,94,0.1)', borderColor: 'rgba(244,63,94,0.25)', color: 'var(--rose)' } : {}}>
                            <div className="pulse-dot" style={wsStatus !== 'connected' ? { background: 'var(--rose)' } : {}} />
                            {wsStatus === 'connected' ? 'Live' : wsStatus}
                        </div>
                        <div className="badge badge-model">
                            <Zap size={10} />gemini-1.5-flash
                        </div>
                        <div className="badge" style={{ background: 'rgba(16,185,129,0.1)', borderColor: 'rgba(16,185,129,0.25)', color: 'var(--emerald)', gap: 4 }}>
                            <Wrench size={10} />
                            {mcpTools.length} tools
                        </div>
                    </div>
                </header>

                <div className="content-area">
                    {/* Chat */}
                    <div className="chat-area">
                        <div className="messages-container">
                            {messages.length === 0 ? (
                                <div className="welcome-screen">
                                    <div className="welcome-orb">🤖</div>
                                    <h1 className="welcome-title">Agentic AI with MCP</h1>
                                    <p className="welcome-subtitle">
                                        Your AI assistant can browse the web, manage files, and post to social media — all powered by the Model Context Protocol.
                                    </p>
                                    <div className="suggestion-chips">
                                        {SUGGESTIONS.map(s => (
                                            <button key={s} className="chip" onClick={() => sendMessage(s.replace(/^[^\s]+\s/, ''))}>
                                                {s}
                                            </button>
                                        ))}
                                    </div>
                                </div>
                            ) : (
                                messages.map(msg => (
                                    <div key={msg.id} className="message">
                                        <div className={`message-avatar ${msg.role}`}>
                                            {msg.role === 'user' ? <User size={16} /> : <Bot size={16} />}
                                        </div>
                                        <div className="message-body">
                                            <div className="message-role">
                                                {msg.role === 'user' ? 'You' : 'Agent'}
                                            </div>

                                            {/* Tool events inline (call badges) */}
                                            {msg.toolEvents && msg.toolEvents.length > 0 && (
                                                <div style={{ marginBottom: 8, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                                                    {msg.toolEvents.filter(te => te.type === 'tool_call').map(te => (
                                                        <div key={te.id} style={{
                                                            display: 'inline-flex', alignItems: 'center', gap: 4,
                                                            background: 'rgba(6,182,212,0.1)', border: '1px solid rgba(6,182,212,0.2)',
                                                            borderRadius: 99, padding: '3px 10px', fontSize: 11,
                                                            color: 'var(--cyan)', fontFamily: 'JetBrains Mono, monospace',
                                                        }}>
                                                            <Wrench size={10} /> {te.tool}
                                                        </div>
                                                    ))}
                                                </div>
                                            )}

                                            <div className={`message-bubble ${msg.role === 'user' ? 'user-bubble' : ''}`}>
                                                {msg.role === 'assistant' && msg.content === '' && isStreaming && currentMsgIdRef.current === msg.id ? (
                                                    <div className="thinking-dots">
                                                        <span /><span /><span />
                                                    </div>
                                                ) : (
                                                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                                        {msg.content || ' '}
                                                    </ReactMarkdown>
                                                )}
                                            </div>
                                        </div>
                                    </div>
                                ))
                            )}
                            <div ref={messagesEndRef} />
                        </div>

                        {/* Input */}
                        <div className="input-area">
                            <div className="input-wrapper">
                                <textarea
                                    ref={inputRef}
                                    className="chat-input"
                                    placeholder="Ask me to search the web, manage files, post to social media…"
                                    value={input}
                                    onChange={e => { setInput(e.target.value); adjustHeight(e.target); }}
                                    onKeyDown={handleKeyDown}
                                    rows={1}
                                    disabled={isStreaming}
                                />
                                <button
                                    className="send-btn"
                                    onClick={() => sendMessage()}
                                    disabled={!input.trim() || isStreaming}
                                    aria-label="Send message"
                                >
                                    {isStreaming
                                        ? <div className="spinner" />
                                        : <Send size={16} />
                                    }
                                </button>
                            </div>
                            <div className="input-footer">
                                <span className="input-hint">⏎ Send &nbsp;&nbsp; ⇧⏎ New line</span>
                                <div style={{ display: 'flex', gap: 8 }}>
                                    <button className="clear-btn" onClick={clearChat} title="Clear conversation">
                                        <Trash2 size={12} style={{ display: 'inline', marginRight: 4 }} />
                                        Clear
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>

                    {/* ── Right Panel ── */}
                    <div className="tool-panel">
                        <div className="tab-bar">
                            <button className={`tab-btn ${panel === 'activity' ? 'active' : ''}`} onClick={() => setPanel('activity')}>
                                Activity {allToolEvents.length > 0 && <span className="panel-count" style={{ marginLeft: 6 }}>{allToolEvents.length}</span>}
                            </button>
                            <button className={`tab-btn ${panel === 'tools' ? 'active' : ''}`} onClick={() => setPanel('tools')}>
                                MCP Tools {mcpTools.length > 0 && <span className="panel-count" style={{ marginLeft: 6 }}>{mcpTools.length}</span>}
                            </button>
                        </div>

                        {panel === 'activity' ? (
                            <div className="tool-events-list">
                                {allToolEvents.length === 0 ? (
                                    <div className="empty-state">
                                        <div className="empty-state-icon">⚡</div>
                                        <div className="empty-state-text">Tool calls will appear here as the agent works</div>
                                    </div>
                                ) : (
                                    allToolEvents.map((ev, i) => (
                                        <div key={ev.id ?? i} className={`tool-event ${ev.type === 'tool_call' ? 'call' : ev.type === 'tool_result' ? 'result' : 'error'}`}>
                                            <div
                                                className="tool-event-header"
                                                onClick={() => setAllToolEvents(prev => prev.map(te => te.id === ev.id ? { ...te, expanded: !te.expanded } : te))}
                                            >
                                                <div className="tool-event-icon">
                                                    {ev.type === 'tool_call' ? <Wrench size={11} /> : ev.type === 'tool_result' ? <CheckCircle size={11} /> : <AlertCircle size={11} />}
                                                </div>
                                                <span className="tool-event-name">{ev.tool ?? 'error'}</span>
                                                <span className="tool-event-server">{ev.server ?? '?'}</span>
                                                {ev.expanded ? <ChevronDown size={12} style={{ color: 'var(--text-muted)', flexShrink: 0 }} /> : <ChevronRight size={12} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />}
                                            </div>
                                            {ev.expanded && (
                                                <div className="tool-event-body">
                                                    {ev.type === 'tool_call' && ev.args
                                                        ? JSON.stringify(ev.args, null, 2)
                                                        : ev.result ?? ev.error ?? ''}
                                                </div>
                                            )}
                                        </div>
                                    ))
                                )}
                            </div>
                        ) : (
                            <div className="tool-list-scroll">
                                {mcpTools.length === 0 ? (
                                    <div className="empty-state">
                                        <div className="empty-state-icon">🔧</div>
                                        <div className="empty-state-text">
                                            Start the backend to see available MCP tools
                                        </div>
                                    </div>
                                ) : (
                                    mcpTools.map(t => (
                                        <div key={t.name} className="tool-list-item">
                                            <div className={`tool-list-icon ${getServerClass(t.name)}`}>
                                                {getServerIcon(t.name)}
                                            </div>
                                            <div style={{ flex: 1, minWidth: 0 }}>
                                                <div className="tool-list-name">{t.name}</div>
                                                <div className="tool-list-desc">{t.description}</div>
                                                <div style={{ marginTop: 4, fontSize: 10, color: 'var(--text-muted)' }}>
                                                    {t.server} server
                                                </div>
                                            </div>
                                        </div>
                                    ))
                                )}
                            </div>
                        )}
                    </div>
                </div>
            </div>

            {/* ── File Modal ── */}
            {selectedFile && (
                <div className="file-modal-overlay" onClick={() => setSelectedFile(null)}>
                    <div className="file-modal" onClick={e => e.stopPropagation()}>
                        <div className="file-modal-header">
                            <span className="file-modal-title">📄 {selectedFile.path}</span>
                            <button className="close-btn" onClick={() => setSelectedFile(null)} aria-label="Close">
                                <X size={14} />
                            </button>
                        </div>
                        <div className="file-modal-content">{selectedFile.content}</div>
                    </div>
                </div>
            )}
        </div>
    );
}
