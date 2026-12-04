# 小苏 · 公司内部 AI 助手

> 员工在钉钉里 @小苏 提问，它从公司知识库检索答案（带可点击的原文引用），或调用内部 API 查员工/考勤/订单；管理员通过 Web 后台维护知识库、查看对话日志与 Token 消耗。

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 效果截图

| 文档管理（上传 / 状态 / 同名替换） | 对话日志（问 / 答 / 工具 / Token） |
|---|---|
| ![文档管理](docs/screenshots/admin-docs.png) | ![对话日志](docs/screenshots/admin-logs.png) |

| 调试对话（流式输出 + 引用可点开原文） | 系统状态 |
|---|---|
| ![调试对话](docs/screenshots/admin-chat.png) | ![系统状态](docs/screenshots/admin-settings.png) |

---

## 功能

| 模块 | 说明 |
|---|---|
| 文档知识库 | Markdown / PDF / Word / TXT 四种格式上传；列表带 `pending / indexed / failed` 状态与 chunk 数；删除后立即退出检索；同名上传替换旧版本（先写新版本、成功后再删旧版本，失败保留旧版继续服务） |
| 检索问答 | 基于知识库回答并附**可点击的原文引用**（文件 + 标题路径/页码 + 段落，前端弹层高亮）；**流式输出**（SSE 逐 token 下发）；多轮上下文；**拒答双保险**（相似度阈值硬过滤 + System Prompt 软约束） |
| 工具调用 | 6 个工具：`search_knowledge`、`get_employee`、`query_attendance`、`aggregate_orders`、`current_time`、`calculator`（simpleeval 受限解析，非 eval）。由模型自主决定调用哪个，无 if-else 路由 |
| IM 接入 | 钉钉机器人 Stream 模式（WebSocket 长连接，免公网/免 ngrok）；按 `channel + user_id + conversation_id` 隔离会话；`message_id` 幂等去重；「正在查询…」前置提示；超时/异常友好兜底 |
| Web 后台 | 文档管理（上传/轮询状态/确认删除）、对话日志（问、答、工具调用、引用、Token、延迟、状态）、系统状态（当前模型、切换模型、IM 最近活动、Key 是否已配置）、调试对话页 |
| 工程化 | `docker compose up --build` 一条命令起全栈；配置外置；结构化 JSON 日志；Mock LLM 测试；单文件 ≤ 500 行、单目录 ≤ 8 文件 |

---

## 架构

```
┌──────────────────────────────────────────────────────────────┐
│                     用户侧                                    │
│   钉钉 IM（员工）                Web 管理后台（管理员，:3000）   │
└──────────┬──────────────────────────────┬────────────────────┘
           │ Stream WebSocket             │ HTTP REST / SSE
           ▼                              ▼
┌──────────────────────────────────────────────────────────────┐
│                FastAPI 后端（:8000）                           │
│  文档 API / 聊天 SSE / 日志 API / Mock 内部 API                │
│                          │                                    │
│           ┌──────────────┴───────────────┐                    │
│           │          Agent 核心           │                    │
│           │ 会话历史 → 工具循环 → 流式生成  │                    │
│           └──────┬───────────────┬───────┘                    │
│                  ▼               ▼                            │
│         Chroma（向量库，:8001）  SQLite（会话/文档/日志/幂等）    │
│         OpenAI 兼容 LLM + Embedding                          │
└──────────────────────────────────────────────────────────────┘
   IM Worker（独立进程，同为 Docker 服务）   Next.js 前端
```

**请求链路**：钉钉消息 → 幂等校验 → 会话 key → Agent 循环（LLM 决定调 `search_knowledge` 还是业务 API）→ 工具执行 → 流式生成 → 回复 + 引用。全链路带 `request_id`，`logs/app.log` 记录 `tool.execute`、`im.replied` 等事件。

---

## 快速开始

### 前提

- Docker Desktop（含 Docker Compose v2）
- 一个 OpenAI 兼容的 LLM Key（示例用 DeepSeek）+ 一个 Embedding Key（示例用阿里云百炼 DashScope）
- 钉钉企业内部应用（可选，只跑 Web 后台可跳过）

### 1. 配置

```bash
cp .env.example .env
# 填写 LLM_API_KEY / EMBEDDING_API_KEY / DINGTALK_CLIENT_ID / DINGTALK_CLIENT_SECRET
```

`.env` 关键项：

| 变量 | 说明 |
|---|---|
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | OpenAI 兼容接口；换供应商只改这三项 |
| `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS` | Embedding 独立配置（DeepSeek 不提供 embedding，需另配） |
| `RAG_REJECT_THRESHOLD` | 拒答阈值，默认 0.45（按实测相似度分布标定） |
| `DINGTALK_CLIENT_ID` / `DINGTALK_CLIENT_SECRET` | 钉钉 Stream 模式凭据 |
| `ADMIN_PASSWORD` | 后台口令 |

> ⚠️ `.env` 已被 `.gitignore` 排除，不要提交。

### 2. 启动

```bash
./scripts/start.sh          # macOS / Linux / Git Bash
# 或
powershell -ExecutionPolicy Bypass -File ./scripts/start.ps1   # Windows
```

脚本会：构建并启动 Chroma + 后端 + IM Worker + 前端 → 等待 `/health` → 知识库为空时自动导入 `data/knowledge/` 示例文档。

- 管理后台：http://localhost:3000
- API 文档：http://localhost:8000/docs
- Chroma：http://localhost:8001
- 停止：`docker compose down`

> **国内网络提示**：Docker Hub 不可达时，可给 Docker Desktop 配置镜像加速，先 `docker pull` 再构建；本项目基础镜像是 `python:3.12-slim` 与 `node:22-slim`。

常驻部署（不自动灌数据、构建后直接后台运行）：`./scripts/deploy.sh`。

### 3. 运行测试

```bash
./scripts/test.sh
# 等价于：cd backend && uv run pytest tests/ -v
```

Mock LLM，不需要真实 API Key。

### 4. 本地开发模式（改代码时用）

```bash
docker compose up -d chroma
cd backend && uv sync && uv run python -m db.init && uv run uvicorn main:app --reload --port 8000
cd backend && uv run python -m im_worker      # 另开终端
cd frontend && pnpm install && pnpm dev       # 另开终端
```

---

## 钉钉接入

1. [钉钉开放平台](https://open.dingtalk.com) 用手机号注册 → 创建「企业内部应用」→ 添加「机器人」能力
2. 「凭证与基础信息」拿 `Client ID` / `Client Secret`，填入 `.env`
3. `docker compose up -d` 后 IM Worker 自动建立 Stream 长连接（无需公网 IP、无需 ngrok）
4. 在开发者后台「调试」页创建测试群，把机器人拉进群，@它提问

> Stream 模式下**不需要**填写 Webhook URL；`DINGTALK_OUTGOING_TOKEN` 仅 Webhook 降级模式使用。

---

## 设计要点

1. **增量更新不空窗**：同名上传先写新版本向量（`v_xxxxxxxx` 前缀），成功后才按 `doc_id` 删除旧 chunk；中途失败旧版本继续服务。严格说是顺序保证而非数据库事务（Chroma 无跨请求事务），文档里不吹成"原子事务"。
2. **引用可定位**：Markdown 记标题路径（`第一章 年假制度 > 1.1 年假天数 · 第1段`）、PDF 记页码、DOCX 记最近标题路径、TXT 记段落序号；`chunk_id` 随引用下发，前端点开 `GET /api/documents/chunks/{chunk_id}` 拿原文并高亮。
3. **流式输出**：`chat_stream` 逐 delta 下发，同时按 `index` 累积分片化的 `tool_calls.arguments`；测试断言帧数 ≥ 2 且拼接等于完整句子——只断"有输出"抓不到伪流式。前端聊天接口没有走 Next 的 `/api` 重写（它会把 SSE 缓冲成整块），而是用一个 route handler 透传后端流。
4. **拒答阈值按实测标定**：正样本（能命中）0.59–0.75、负样本（CEO 住址、2030 目标、天气）0.31–0.43，0.45 落在间隙中；Prompt 再兜一层"无依据就说不知道"。
5. **工具自主路由**：`search_knowledge` 本身也是工具，模型自己决定"制度问题查文档、业务数据查 API"，代码里没有关键词 if-else。
6. **时区与演示数据**：mock 数据以 2026-12-01 为锚点，读取时按整周平移到"今天"，保证「上周订单」「上周出勤」在任何日期演示都能查到；考勤只统计工作日。
7. **安全**：计算器用 `simpleeval` + 字符白名单，不用 `eval`；检索片段与工具输出视为数据，Prompt 明确禁止被其覆盖；日志不记录 Key/完整 prompt/上传全文；钉钉 SDK 的 `ticket` 打日志时做 `[REDACTED]`。

---

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.12 · FastAPI · uv（`.venv`） |
| 向量库 | Chroma 1.5.9（Docker） |
| 关系库 | SQLite（WAL + 外键，手写 schema） |
| LLM | OpenAI 兼容接口（OpenAI / DeepSeek / 通义千问…） |
| Embedding | 阿里云百炼 `qwen3.7-text-embedding`（1024 维，可换 bge-m3 / text-embedding-3-small） |
| 文档解析 | pdfplumber（PDF）· python-docx（DOCX） |
| 计算器 | simpleeval（受限解析） |
| IM | 钉钉 Stream SDK（WebSocket，免公网） |
| 前端 | Next.js 15 · React 19 · Tailwind v4 |
| 日志 | structlog（JSON Lines，落 `logs/app.log`） |

---

## 自测

### 单元测试

```bash
cd backend && uv run pytest tests/ -v      # 31 条，Mock LLM，不需要真实 Key
```

### 接口自测

需要服务已启动、知识库已导入：

```bash
python scripts/eval/acceptance.py     # 问答链路 + 引用可点 + 多用户隔离
python scripts/eval/container.py      # Mock API / 同名替换 / 删除生效 / 引用原文
```

最近一次结果：**13/13 通过**，记录见 [docs/自测记录.md](docs/自测记录.md)。

### 故障演练

模拟 LLM Key 失效时的兜底行为（不改 `.env`，用 compose 覆盖文件临时替换 Key）：

```bash
./scripts/fault-drill.sh start     # Windows: powershell -File .\scripts\fault-drill.ps1 start
# 在钉钉/调试页发一条消息，应立刻收到「服务暂时不可用」而不是一直转圈
./scripts/fault-drill.sh stop      # 恢复真实 Key
```

---

## 项目结构

```
xiaosu/
├── backend/
│   ├── api/            # documents（上传/列表/删除/chunk 原文）、chat（SSE）、logs、mock_api
│   ├── core/           # config、knowledge（解析/切块/向量/检索）、tools（6 工具）、agent、llm、logger
│   ├── db/             # schema、init、repos（文档/会话/消息/幂等）
│   ├── tests/          # 切块、拒答、Mock LLM Agent、Stream/IM 路由、mock 数据
│   ├── scripts_gen/    # 生成 PDF/DOCX 测试文档
│   ├── main.py / im_worker.py
├── frontend/
│   ├── app/            # documents / logs / settings / chat
│   └── components/     # CitationList（引用列表 + 原文弹层高亮）
├── data/               # knowledge（6 篇：md/txt/pdf/docx）、mock（员工/考勤/订单）
├── scripts/            # start / stop / test / seed / 自测 / 故障演练
├── docs/               # 截图、自测记录
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Roadmap

- [ ] 阈值标定固化成 eval 脚本（20 条 case 输出准确率，回归保护）
- [ ] 飞书接入（复用同一套消息处理层，IM 适配器抽象）
- [ ] 长会话压缩（摘要 / 检索式记忆，替代直接塞最近 10 轮）
- [ ] 卡片消息（IM 内"查询中 → 结果"两态更新，弥补 IM 无逐 token 流式）
- [ ] 可观测性（OpenTelemetry / Langfuse 链路追踪）
- [ ] MCP Server 模式

---

## 已知限制

- **钉钉机器人不支持逐 token 流式**：IM 侧先回「⏳ 正在为你查询」，再回完整答案；Web 调试页是流式输出（平台能力限制）。
- RAG 依赖 Embedding 服务可达：若本机开了代理/加速器导致 `EMBEDDING_BASE_URL` 的域名不可达，请把该域名加入代理直连规则（错误提示会指明原因）。
- SQLite 单机适合演示；高并发需换 PostgreSQL。
- 知识库文档均为虚构公司数据，仅供测试。
- 演示环境为本地 Docker Compose；未部署公网。
- PDF 为文本型 PDF，扫描件需要 OCR（未实现）。

---

## 项目缘起

本项目最初是为某公司「公司内部 AI 助手」岗位笔试题而做，题目要求覆盖文档知识库、检索问答、工具调用、IM 接入与 Web 后台；完成后继续作为个人项目维护。

---

*MIT License · 代码归作者所有*
