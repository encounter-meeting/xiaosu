import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "小苏管理后台",
  description: "公司内部 AI 助手管理系统",
};

const navItems = [
  { href: "/documents", label: "📄 文档管理" },
  { href: "/logs", label: "💬 对话日志" },
  { href: "/settings", label: "⚙️ 系统状态" },
  { href: "/chat", label: "🤖 调试对话" },
];

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN">
      <body className="flex h-screen bg-gray-50 text-gray-900">
        {/* 侧边栏 */}
        <aside className="w-52 bg-white border-r border-gray-200 flex flex-col shrink-0">
          <div className="px-5 py-4 border-b border-gray-100">
            <h1 className="text-lg font-bold text-blue-600">小苏后台</h1>
            <p className="text-xs text-gray-400 mt-0.5">AI 助手管理系统</p>
          </div>
          <nav className="flex-1 py-3">
            {navItems.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="flex items-center px-5 py-2.5 text-sm text-gray-700 hover:bg-blue-50 hover:text-blue-700 transition-colors"
              >
                {item.label}
              </Link>
            ))}
          </nav>
          <div className="px-5 py-3 border-t border-gray-100 text-xs text-gray-400">
            v0.1.0
          </div>
        </aside>
        {/* 主内容区 */}
        <main className="flex-1 overflow-auto">{children}</main>
      </body>
    </html>
  );
}
