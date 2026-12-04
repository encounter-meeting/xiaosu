"use client";

import { useRef, useState } from "react";
import CitationList, { type Citation } from "../../components/CitationList";

interface Meta {
  citations?: Citation[];
  tool_calls?: Array<{ name: string; arguments: string }>;
  tokens_used?: number | null;
  latency_ms?: number | null;
  status?: string;
}

interface Message {
  role: "user" | "assistant";
  content: string;
  meta?: Meta;
  query?: string;
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const updateLast = (patch: (prev: Message) => Message) => {
    setMessages((prev) => [...prev.slice(0, -1), patch(prev[prev.length - 1])]);
  };

  const send = async () => {
    if (!input.trim() || loading) return;
    const text = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setLoading(true);

    let assistantText = "";
    let meta: Meta = {};
    setMessages((prev) => [...prev, { role: "assistant", content: "▌", query: text }]);

    const applyMeta = () => {
      updateLast((prev) => ({ ...prev, content: assistantText, meta, query: text }));
    };

    try {
      const res = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, session_id: "admin-debug", user_id: "admin" }),
      });

      if (!res.body) throw new Error("No stream");

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const handleFrame = (payload: string) => {
        if (payload === "[DONE]") return;
        // meta 帧是 JSON 对象；普通文本帧直接追加
        if (payload.startsWith("{")) {
          try {
            const parsed = JSON.parse(payload) as Meta & { type?: string };
            if (parsed.type === "meta") {
              meta = parsed;
              applyMeta();
              return;
            }
          } catch {
            /* 不是 JSON，按文本处理 */
          }
        }
        assistantText += payload;
        updateLast((prev) => ({ ...prev, content: assistantText + "▌" }));
        bottomRef.current?.scrollIntoView({ behavior: "smooth" });
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary = buffer.indexOf("\n\n");
        while (boundary >= 0) {
          const frame = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          for (const line of frame.split("\n")) {
            if (line.startsWith("data: ")) handleFrame(line.slice(6));
          }
          boundary = buffer.indexOf("\n\n");
        }
      }

      updateLast((prev) => ({ ...prev, content: assistantText || prev.content, meta, query: text }));
    } catch {
      updateLast(() => ({
        role: "assistant",
        content: "❌ 连接失败，请检查后端是否启动。",
        query: text,
      }));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-screen">
      <div className="bg-white border-b border-gray-200 px-6 py-4 shrink-0">
        <h2 className="text-xl font-bold">调试对话</h2>
        <p className="text-xs text-gray-400 mt-0.5">管理员专用 · 真流式 SSE · 引用可点击查看原文 · 会话 ID: admin-debug</p>
      </div>

      <div className="flex-1 overflow-auto px-6 py-4 space-y-4">
        {messages.length === 0 && (
          <p className="text-gray-400 text-sm text-center mt-10">
            发送消息开始调试。可尝试：「员工每年有几天年假？」「员工001是哪个部门的？」
          </p>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-2xl px-4 py-3 rounded-2xl text-sm whitespace-pre-wrap ${
                msg.role === "user"
                  ? "bg-blue-600 text-white rounded-tr-sm"
                  : "bg-white border border-gray-200 text-gray-800 rounded-tl-sm"
              }`}
            >
              {msg.content}
              {msg.role === "assistant" && msg.meta && (
                <div className="mt-2 pt-2 border-t border-gray-100">
                  {msg.meta.tool_calls && msg.meta.tool_calls.length > 0 && (
                    <div className="flex flex-wrap gap-1 mb-2">
                      {msg.meta.tool_calls.map((tool, index) => (
                        <span
                          key={`${tool.name}-${index}`}
                          className="text-[11px] bg-blue-50 text-blue-700 px-2 py-0.5 rounded"
                          title={tool.arguments}
                        >
                          🔧 {tool.name}
                        </span>
                      ))}
                    </div>
                  )}
                  <CitationList citations={msg.meta.citations} query={msg.query} compact />
                  <p className="text-[11px] text-gray-400 mt-2">
                    {msg.meta.tokens_used != null ? `本次消耗 ${msg.meta.tokens_used} tokens` : "Token: N/A"}
                    {msg.meta.latency_ms != null ? ` · ${msg.meta.latency_ms}ms` : ""}
                    {msg.meta.status === "rejected" ? " · 已拒答" : ""}
                  </p>
                </div>
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      <div className="bg-white border-t border-gray-200 px-6 py-4 shrink-0">
        <div className="flex gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send();
              }
            }}
            placeholder="输入问题，按 Enter 发送..."
            className="flex-1 border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            disabled={loading}
          />
          <button
            onClick={() => void send()}
            disabled={loading || !input.trim()}
            className="px-5 py-2.5 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            {loading ? "..." : "发送"}
          </button>
        </div>
      </div>
    </div>
  );
}
