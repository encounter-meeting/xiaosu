"use client";

import { useEffect, useState } from "react";

interface StatusData {
  llm_model: string | null;
  embedding_model: string | null;
  llm_configured: boolean;
  embedding_configured: boolean;
  im_platform: string;
  rag_threshold: number;
}

function StatusBadge({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium ${
      ok ? "bg-green-50 text-green-700" : "bg-red-50 text-red-600"
    }`}>
      {ok ? "✓" : "✗"} {label}
    </span>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <tr className="border-b border-gray-100 last:border-0">
      <td className="py-3 pr-6 text-sm text-gray-500 w-40">{label}</td>
      <td className="py-3 text-sm text-gray-800">{value}</td>
    </tr>
  );
}

export default function SettingsPage() {
  const [status, setStatus] = useState<StatusData | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    void (async () => {
      try {
        const res = await fetch("/api/status");
        if (!res.ok) { setErr("后端未启动或无法访问"); return; }
        setStatus(await res.json() as StatusData);
      } catch {
        setErr("无法连接到后端（http://localhost:8000）");
      }
    })();
  }, []);

  return (
    <div className="p-6 max-w-2xl">
      <h2 className="text-xl font-bold mb-4">系统状态</h2>

      {err && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-lg px-4 py-3 text-sm mb-5">
          {err}
        </div>
      )}

      {status && (
        <div className="bg-white rounded-xl border border-gray-200 p-6">
          <h3 className="text-sm font-semibold text-gray-600 mb-4">当前配置</h3>
          <table className="w-full">
            <tbody>
              <Row label="LLM 模型" value={status.llm_model ?? "未配置"} />
              <Row label="Embedding 模型" value={status.embedding_model ?? "未配置"} />
              <Row
                label="LLM API Key"
                value={<StatusBadge ok={status.llm_configured} label={status.llm_configured ? "已配置" : "未配置"} />}
              />
              <Row
                label="Embedding Key"
                value={<StatusBadge ok={status.embedding_configured} label={status.embedding_configured ? "已配置" : "未配置"} />}
              />
              <Row label="IM 平台" value={status.im_platform} />
              <Row label="拒答阈值" value={status.rag_threshold} />
            </tbody>
          </table>

          <div className="mt-5 p-3 bg-gray-50 rounded-lg text-xs text-gray-500">
            <p>⚠️ API Key 不会在此处显示（只显示是否已配置），请通过 .env 文件管理密钥。</p>
            <p className="mt-1">修改配置需重启后端。IM Worker 状态请查看 logs/app.log。</p>
          </div>
        </div>
      )}
    </div>
  );
}
