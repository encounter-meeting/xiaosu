"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type DocStatus = "pending" | "indexed" | "failed" | "deleting";

interface DocItem {
  id: string;
  filename: string;
  status: DocStatus;
  chunk_count: number;
  size_bytes: number;
  created_at: string;
  error?: string;
}

const STATUS_LABEL: Record<DocStatus, string> = {
  pending: "⏳ 索引中",
  indexed: "✅ 已索引",
  failed: "❌ 失败",
  deleting: "🗑️ 删除中",
};

const STATUS_COLOR: Record<DocStatus, string> = {
  pending: "text-yellow-600",
  indexed: "text-green-600",
  failed: "text-red-600",
  deleting: "text-gray-400",
};

export default function DocumentsPage() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const fetchDocs = useCallback(async () => {
    try {
      const res = await fetch("/api/documents");
      if (!res.ok) return;
      const data = await res.json() as { documents: DocItem[] };
      setDocs(data.documents);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    void fetchDocs();
    const id = setInterval(fetchDocs, 3000);
    return () => clearInterval(id);
  }, [fetchDocs]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) { setMessage("请选择文件"); return; }

    setUploading(true);
    setMessage("");
    const form = new FormData();
    form.append("file", file);

    try {
      const res = await fetch("/api/documents/upload", { method: "POST", body: form });
      const data = await res.json() as { filename?: string; detail?: string };
      if (res.ok) {
        setMessage(`✅ ${data.filename ?? "文件"} 上传成功，正在索引...`);
        if (fileRef.current) fileRef.current.value = "";
        await fetchDocs();
      } else {
        setMessage(`❌ 上传失败：${data.detail ?? "未知错误"}`);
      }
    } catch (err) {
      setMessage("❌ 网络错误，请检查后端是否启动");
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`确认删除「${name}」？删除后该文档不再参与问答。`)) return;
    const res = await fetch(`/api/documents/${id}`, { method: "DELETE" });
    if (res.ok) {
      setMessage(`🗑️ ${name} 正在删除...`);
      await fetchDocs();
    } else {
      setMessage("❌ 删除失败");
    }
  };

  const fmtSize = (bytes: number) =>
    bytes < 1024 * 1024
      ? `${(bytes / 1024).toFixed(1)} KB`
      : `${(bytes / 1024 / 1024).toFixed(2)} MB`;

  return (
    <div className="p-6 max-w-5xl">
      <h2 className="text-xl font-bold mb-4">文档管理</h2>

      {/* 上传区域 */}
      <form
        onSubmit={(e) => { void handleUpload(e); }}
        className="bg-white rounded-xl border border-gray-200 p-5 mb-5"
      >
        <h3 className="text-sm font-semibold text-gray-700 mb-3">上传文档</h3>
        <p className="text-xs text-gray-400 mb-3">支持格式：.md / .pdf / .docx / .txt，最大 20 MB</p>
        <div className="flex gap-3 items-center flex-wrap">
          <input
            ref={fileRef}
            type="file"
            accept=".md,.pdf,.docx,.txt"
            className="text-sm text-gray-600 file:mr-3 file:py-1 file:px-3 file:rounded file:border-0 file:bg-blue-50 file:text-blue-700 file:text-sm"
          />
          <button
            type="submit"
            disabled={uploading}
            className="px-4 py-1.5 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            {uploading ? "上传中..." : "上传"}
          </button>
        </div>
        {message && <p className="mt-2 text-sm text-gray-700">{message}</p>}
      </form>

      {/* 文档列表 */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-600 text-xs">
            <tr>
              <th className="text-left px-5 py-3 font-medium">文件名</th>
              <th className="text-left px-4 py-3 font-medium">状态</th>
              <th className="text-right px-4 py-3 font-medium">块数</th>
              <th className="text-right px-4 py-3 font-medium">大小</th>
              <th className="text-left px-4 py-3 font-medium">上传时间</th>
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {docs.length === 0 && (
              <tr>
                <td colSpan={6} className="text-center py-10 text-gray-400 text-sm">
                  暂无文档，上传第一个文档开始使用
                </td>
              </tr>
            )}
            {docs.map((doc) => (
              <tr key={doc.id} className="hover:bg-gray-50">
                <td className="px-5 py-3 font-medium text-gray-800">{doc.filename}</td>
                <td className={`px-4 py-3 ${STATUS_COLOR[doc.status as DocStatus]}`}>
                  {STATUS_LABEL[doc.status as DocStatus]}
                  {doc.error && (
                    <span className="ml-1 text-xs text-red-400" title={doc.error}>ⓘ</span>
                  )}
                </td>
                <td className="px-4 py-3 text-right text-gray-500">{doc.chunk_count ?? "—"}</td>
                <td className="px-4 py-3 text-right text-gray-500">{fmtSize(doc.size_bytes)}</td>
                <td className="px-4 py-3 text-gray-500">
                  {new Date(doc.created_at).toLocaleString("zh-CN")}
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    onClick={() => { void handleDelete(doc.id, doc.filename); }}
                    className="text-xs text-red-500 hover:text-red-700"
                    disabled={doc.status === "deleting"}
                  >
                    删除
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
