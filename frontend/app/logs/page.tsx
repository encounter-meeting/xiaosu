"use client";

import { useEffect, useState } from "react";
import CitationList, { type Citation } from "../../components/CitationList";

interface LogEntry {
  id: string;
  user_id: string;
  channel: string;
  content: string;
  answer: string | null;
  status: string;
  tool_calls: string | null;
  citations: string | null;
  tokens_used: number | null;
  latency_ms: number | null;
  created_at: string;
}

export default function LogsPage() {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await fetch("/api/logs?limit=100");
        if (!res.ok) return;
        const data = await res.json() as { logs: LogEntry[] };
        setLogs(data.logs);
      } catch {
        /* ignore */
      }
    })();
  }, []);

  const parseJson = (s: string | null) => {
    if (!s) return null;
    try { return JSON.parse(s) as unknown; } catch { return null; }
  };

  const fmtTime = (iso: string) => new Date(iso).toLocaleString("zh-CN");

  return (
    <div className="p-6 max-w-5xl">
      <h2 className="text-xl font-bold mb-4">对话日志</h2>
      <p className="text-sm text-gray-500 mb-5">显示所有员工的提问记录，含工具调用和 Token 消耗。</p>

      <div className="space-y-3">
        {logs.length === 0 && (
          <p className="text-gray-400 text-sm py-10 text-center">暂无对话记录</p>
        )}
        {logs.map((log) => {
          const tools = parseJson(log.tool_calls) as Array<{
            name: string;
            arguments?: string;
            result_preview?: string;
          }> | null;
          const citations = parseJson(log.citations) as Citation[] | null;
          const isOpen = expanded === log.id;
          const channelLabel = log.channel === "dingtalk" ? "钉钉" : log.channel === "web" ? "Web 调试" : log.channel;

          return (
            <div key={log.id} className="bg-white rounded-xl border border-gray-200 overflow-hidden">
              <button
                className="w-full text-left px-5 py-4 hover:bg-gray-50 transition-colors"
                onClick={() => setExpanded(isOpen ? null : log.id)}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <p className="font-medium text-gray-800 truncate">问：{log.content}</p>
                    <p className="text-sm text-gray-500 mt-0.5 truncate">
                      答：{log.answer ?? "（处理中/无回答）"}
                    </p>
                    <p className="text-xs text-gray-400 mt-1">
                      {channelLabel} · 用户 {log.user_id} · {fmtTime(log.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 shrink-0 text-xs">
                    {tools && tools.length > 0 && (
                      <span className="bg-blue-50 text-blue-600 px-2 py-0.5 rounded">
                        工具×{tools.length}
                      </span>
                    )}
                    <span className={`px-2 py-0.5 rounded ${
                      log.status === "ok" ? "bg-green-50 text-green-600" :
                      log.status === "rejected" ? "bg-yellow-50 text-yellow-600" :
                      "bg-red-50 text-red-600"
                    }`}>
                      {log.status ?? "ok"}
                    </span>
                    <span className="text-gray-400">
                      {log.tokens_used != null ? `${log.tokens_used} tokens` : "tokens: N/A"}
                    </span>
                    <span className="text-gray-400">
                      {log.latency_ms != null ? `${log.latency_ms}ms` : ""}
                    </span>
                  </div>
                </div>
              </button>

              {isOpen && (
                <div className="border-t border-gray-100 px-5 py-4 text-sm space-y-3">
                  <div>
                    <p className="text-xs font-semibold text-gray-500 mb-1">完整回答</p>
                    <p className="text-gray-800 whitespace-pre-wrap bg-gray-50 rounded-lg px-3 py-2">
                      {log.answer ?? "（无回答）"}
                    </p>
                  </div>
                  {tools && tools.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold text-gray-500 mb-1">工具调用</p>
                      <ul className="space-y-1">
                        {tools.map((tool, i) => (
                          <li key={i} className="text-xs bg-gray-50 rounded px-3 py-2">
                            <span className="font-medium text-blue-700">🔧 {tool.name ?? "未知工具"}</span>
                            {tool.arguments && (
                              <span className="text-gray-500 ml-2">参数：{tool.arguments}</span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {citations && citations.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold text-gray-500 mb-1">引用来源</p>
                      <CitationList citations={citations} query={log.content} compact />
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
