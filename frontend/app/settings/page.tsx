"use client";

import { useEffect, useState } from "react";

interface StatusData {
  llm_model: string | null;
  llm_model_env: string | null;
  embedding_model: string | null;
  llm_configured: boolean;
  embedding_configured: boolean;
  im_platform: string;
  im_last_event_at: string | null;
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

function imActivity(last: string | null): { text: string; active: boolean } {
  if (!last) return { text: "暂无消息记录", active: false };
  const diffMs = Date.now() - new Date(last).getTime();
  const minutes = Math.floor(diffMs / 60000);
  if (minutes < 1) return { text: "刚刚收到消息", active: true };
  if (minutes < 60) return { text: `${minutes} 分钟前收到消息`, active: minutes < 10 };
  const hours = Math.floor(minutes / 60);
  return { text: `${hours} 小时前收到消息`, active: false };
}

export default function SettingsPage() {
  const [status, setStatus] = useState<StatusData | null>(null);
  const [model, setModel] = useState("");
  const [saving, setSaving] = useState(false);
  const [tip, setTip] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    try {
      const res = await fetch("/api/status");
      if (!res.ok) { setErr("后端未启动或无法访问"); return; }
      const data = (await res.json()) as StatusData;
      setStatus(data);
      setModel(data.llm_model ?? "");
      setErr("");
    } catch {
      setErr("无法连接到后端（http://localhost:8000）");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const saveModel = async () => {
    if (!model.trim() || saving) return;
    setSaving(true);
    setTip("");
    try {
      const res = await fetch("/api/settings/model", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: model.trim() }),
      });
      const data = (await res.json()) as { message?: string; detail?: string };
      if (!res.ok) { setTip(data.detail ?? "切换失败"); return; }
      setTip(data.message ?? "已切换");
      await load();
    } catch {
      setTip("切换失败：无法连接后端");
    } finally {
      setSaving(false);
    }
  };

  const im = imActivity(status?.im_last_event_at ?? null);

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
              <Row label=".env 中的默认模型" value={status.llm_model_env ?? "未配置"} />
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
              <Row
                label="IM Worker"
                value={
                  <span className="inline-flex items-center gap-2">
                    <StatusBadge ok={im.active} label={im.active ? "活跃" : "暂无活动"} />
                    <span className="text-gray-500">{im.text}</span>
                  </span>
                }
              />
              <Row label="拒答阈值" value={status.rag_threshold} />
            </tbody>
          </table>

          <div className="mt-6 pt-5 border-t border-gray-100">
            <h3 className="text-sm font-semibold text-gray-600 mb-2">切换模型</h3>
            <p className="text-xs text-gray-500 mb-3">
              只影响后续请求，不需要重启；留空或改回默认值即可恢复 .env 配置。
            </p>
            <div className="flex gap-2">
              <input
                type="text"
                value={model}
                onChange={(event) => setModel(event.target.value)}
                placeholder="例如 deepseek-chat"
                className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <button
                type="button"
                onClick={() => void saveModel()}
                disabled={saving || !model.trim()}
                className="px-4 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 disabled:opacity-50"
              >
                {saving ? "保存中…" : "保存"}
              </button>
            </div>
            {tip && <p className="text-xs text-green-600 mt-2">{tip}</p>}
          </div>

          <div className="mt-5 p-3 bg-gray-50 rounded-lg text-xs text-gray-500">
            <p>⚠️ API Key 不会在此处显示（只显示是否已配置），请通过 .env 文件管理密钥。</p>
            <p className="mt-1">IM Worker 在线状态以「最近一次收到消息」为准，更详细的日志见 logs/app.log。</p>
          </div>
        </div>
      )}
    </div>
  );
}
