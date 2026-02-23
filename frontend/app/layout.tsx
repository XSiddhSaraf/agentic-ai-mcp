import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
    title: 'Agentic AI | MCP Assistant',
    description: 'AI agent with Model Context Protocol access to files, social media, and the web.',
    keywords: ['AI agent', 'MCP', 'Model Context Protocol', 'Gemini', 'social media AI'],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
    return (
        <html lang="en">
            <body>{children}</body>
        </html>
    );
}
