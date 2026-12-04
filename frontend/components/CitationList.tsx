"use client";

import { useState } from "react";

export interface Citation {
  chunk_id?: string;
  doc_id?: string;
  filename?: string;
  locator?: string;
  source?: string;
  text?: string;
  similarity?: number | null;
}

interface ChunkDetail extends Citation {
  document_deleted?: boolean;
  document_status?: string;
}

const STOP_GRAMS = new Set(["什么", "怎么", "多少", "哪些", "需要", "是否", "请问", "我们", "公司", "可以", "一个"]);

/** 把问题切成 2 字片段，用于在原文里做最简高亮（找不到就原样展示）。 */
function bigrams(query: string): string[] {
  const clean = query.replace(/[^\u4e00-\u9fa5a-zA-Z0-9]/g, "");
  const grams = new Set<string>();
  for (let i = 0; i + 2 <= clean.length && grams.size < 24; i++) {
    const gram = clean.slice(i, i + 2);
    if (!STOP_GRAMS.has(gram)) grams.add(gram);
  }
  return [...grams];
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function Highlighted({ text, query }: { text: string; query?: string }) {
  const grams = query ? bigrams(query) : [];
  if (grams.length === 0) return <>{text}</>;

  const pattern = `(${grams.map(escapeRegExp).join("|")})`;
  const matcher = new RegExp(`^${pattern}$`);
  return (
    <>
      {text.split(new RegExp(pattern, "g")).map((part, index) =>
        part && matcher.test(part) ? (
          <mark key={index} className="bg-yellow-200 rounded px-0.5">
            {part}
          </mark>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </>
  );
}

export default function CitationList({
  citations,
  query,
  compact = false,
}: {
  citations: Citation[] | null | undefined;
  query?: string;
  compact?: boolean;
}) {
  const [active, setActive] = useState<Citation | null>(null);
  const [detail, setDetail] = useState<ChunkDetail | null>(null);
  const [loading, setLoading] = useState(false);

  if (!citations || citations.length === 0) return null;

  const open = async (citation: Citation) => {
    setActive(citation);
    setDetail(null);
    if (!citation.chunk_id) return;
    setLoading(true);
    try {
      const res = await fetch(`/api/documents/chunks/${encodeURIComponent(citation.chunk_id)}`);
      if (res.ok) setDetail((await res.json()) as ChunkDetail);
    } catch {
      /* 忽略：退回显示 citation.text 预览 */
    } finally {
      setLoading(false);
    }
  };

  const close = () => {
    setActive(null);
    setDetail(null);
  };

  const excerpt = detail?.text ?? active?.text ?? "";

  return (
    <div className={compact ? "mt-2" : "mt-3"}>
      <p className="text-xs font-semibold text-gray-500 mb-1">引用来源（点击查看原文）</p>
      <ul className="space-y-1">
        {citations.slice(0, 5).map((citation, index) => (
          <li key={`${citation.chunk_id ?? citation.source ?? index}-${index}`}>
            <button
              type="button"
              onClick={() => void open(citation)}
              className="text-left text-xs text-blue-600 hover:text-blue-800 hover:underline"
            >
              📄 {citation.source ?? citation.filename ?? "未知来源"}
              {citation.similarity != null && (
                <span className="text-gray-400 ml-1">· 相似度 {citation.similarity.toFixed(2)}</span>
              )}
            </button>
          </li>
        ))}
      </ul>

      {active && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          onClick={close}
          role="presentation"
        >
          <div
            className="bg-white rounded-xl shadow-xl max-w-2xl w-full max-h-[80vh] overflow-auto p-6"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4 mb-3">
              <div>
                <h3 className="font-semibold text-gray-900">📄 {active.filename ?? detail?.filename}</h3>
                <p className="text-xs text-gray-500 mt-1">
                  定位：{active.locator ?? detail?.locator ?? "未知"}
                  {detail?.document_deleted && (
                    <span className="ml-2 text-red-500">（来源文档已删除，仅历史记录可见）</span>
                  )}
                </p>
              </div>
              <button
                type="button"
                onClick={close}
                className="text-gray-400 hover:text-gray-600 text-lg leading-none"
                aria-label="关闭"
              >
                ✕
              </button>
            </div>
            {loading ? (
              <p className="text-sm text-gray-400">加载原文中…</p>
            ) : (
              <pre className="whitespace-pre-wrap break-words text-sm leading-7 bg-yellow-50/60 border border-yellow-200 rounded-lg p-4">
                <Highlighted text={excerpt} query={query} />
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
