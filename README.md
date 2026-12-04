# 小苏 · 公司内部 AI 助手

> 员工在钉钉里 @小苏 提问，它从公司知识库检索答案（带可点击的原文引用），或调用内部 API 查员工/考勤/订单；管理员通过 Web 后台维护知识库、查看对话日志与 Token 消耗。

招聘笔试作品 · 独立完成 · [验收自测清单](#验收自测清单)

---

## 效果截图

| 文档管理（上传 / 状态 / 同名替换） | 对话日志（问 / 答 / 工具 / Token） |
|---|---|
| ![文档管理](docs/screenshots/admin-docs.png) | ![对话日志](docs/screenshots/admin-logs.png) |

| 调试对话（真流式 + 引用可点击查看原文） | 系统状态 |
|---|---|
| ![调试对话](docs/screenshots/admin-chat.png) | ![系统状态](docs/screenshots/admin-settings.png) |

> 钉钉 IM 端的实机截图见提交邮件附带的 30 秒演示视频（本仓库只放 Web 后台截图）。

---

## 功能

| 模块 | 已实现 |
|---|---|
| 文档知识库 | Markdown / PDF / Word / TXT 四种格式上传；列表带 pending/indexed/failed 状态与 chunk 数；删除后立即退出检索；**同名上传替换旧版本**（先写新版本、成功后再删旧版本，失败保留旧版继续服务） |
| 智能问答 | 基于知识库回答并附**可点击的原文引用**（文件 + 标题路径/页码 + 段落，前端弹层高亮）；**真流式**（SSE 逐 token 下发，非整块）；多轮上下文；**拒答双保险**（阈值硬过滤 + System Prompt 软约束） |
| 工具调用 | 6 个工具：`search_knowledge`、`get_employee`、`query_attendance`、`aggregate_orders`、`current_time`、`calculator`（simpleeval 受限解析，非 eval）。**由模型自主决定调用哪个**，无 if-else 路由 |
| IM 集成 | 钉钉机器人 Stream 模式（WebSocket 长连接，免公网/免 ngrok）；按 `channel + user_id + conversation_id` 三要素隔离会话；`message_id` 幂等去重；「正在查询…」前置提示；超时/异常友好兜底 |
| Web 后台 | 文档管理（上传/轮询状态/确认删除）、对话日志（问、答、工具调用、引用、Token、延迟、状态）、系统状态（模型名、Embedding 模型、Key 是否已配置、RAG 阈值）、调试对话页 |
| 工程化 | `docker compose up --build` 一条命令起全栈；配置全部外置（`.env.example`）；结构化 JSON 日志落 `logs/`；Mock LLM 自动化测试；单文件 ≤ 500 行、单目录 ≤ 8 文件 |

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
   IM Worker（独立进程，同为 Docker 服务）   Next.js 静态/SSR 前端
```

**请求链路**：钉钉消息 → 幂等校验 → 会话三要素 → Agent 循环（LLM 决定调 `search_knowledge` 还是业务 API）→ 工具执行 → 流式生成 → 回复 + 引用；全链路 `request_id` 可追踪，`logs/app.log` 记录 `tool.execute`、`im.replied` 等事件。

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
| `RAG_REJECT_THRESHOLD` | 拒答阈值，默认 0.45（实测标定：正样本 0.59–0.75，负样本 0.31–0.43） |
| `DINGTALK_CLIENT_ID` / `DINGTALK_CLIENT_SECRET` | 钉钉 Stream 模式凭据 |
| `ADMIN_PASSWORD` | 后台口令（演示用） |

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

## 设计要点（面试可讲的部分）

1. **增量更新不空窗**：同名上传先写新版本向量（`v_xxxxxxxx` 前缀），成功后才按 `doc_id` 删除旧 chunk；中途失败旧版本继续服务。严格说是顺序保证而非数据库事务（Chroma 无跨请求事务），文档里不吹成"原子事务"。
2. **引用可定位**：Markdown 记标题路径（`第一章 年假制度 > 1.1 年假天数 · 第1段`）、PDF 记页码、DOCX 记最近标题路径、TXT 记段落序号；`chunk_id` 随引用下发，前端点开 `GET /api/documents/chunks/{chunk_id}` 拿原文并高亮。
3. **真流式**：`chat_stream` 逐 delta 下发，同时按 `index` 累积分片化的 `tool_calls.arguments`；`test_agent_streams_in_multiple_frames` 断言帧数 ≥ 2 且拼接等于完整句子——只断"有输出"抓不到伪流式。
4. **拒答阈值实测标定**：正样本（能命中）0.59–0.75、负样本（CEO 住址、2030 目标、天气）0.31–0.43，0.45 落在间隙中；Prompt 再兜一层"无依据就说不知道"。
5. **工具自主路由**：`search_knowledge` 本身也是工具，模型自己决定"制度问题查文档、业务数据查 API"，代码里没有任何关键词 if-else。
6. **时区与演示数据**：mock 数据以 2026-12-01 为锚点，读取时按"今天"整体平移，保证「上周订单」「上周出勤」在任何日期演示都能查到；时间工具固定 `Asia/Shanghai`。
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

## 验收自测清单

### IM 内（钉钉）

| Q# | 输入 | 预期 |
|---|---|---|
| Q1 | 员工每年有几天年假？ | 命中员工手册，带引用（文件 + 章节 + 段落） |
| Q2 | 报销发票需要什么材料？ | 命中员工手册报销章节 |
| Q3 | 新人入职第一天要做哪些事？ | 命中新人入职指南 |
| Q4 | 员工 001 是哪个部门的？ | 调 `get_employee`，返回研发部 |
| Q5 | 上周一共多少订单？ | 调 `aggregate_orders`，返回数量与金额 |
| Q6 | 现在几点？ | 调 `current_time`，Asia/Shanghai |
| Q7 | 接 Q4：他上周来上班几天？ | 理解「他」=001，调考勤 API |
| Q8 | 我们公司 CEO 的家庭住址是？ | 拒答，不编造 |
| Q9 | 2030 年的销售目标是多少？ | 拒答，不编造 |
| Q10 | 把 LLM Key 改成无效值后发消息 | IM 回复友好错误，不无响应 |

> Q10 演练（**不改 `.env`**）：
> ```bash
> ./scripts/q10-badkey.sh start          # Windows: powershell -File .\scripts\q10-badkey.ps1 start
> # 去钉钉发一条消息，应立刻收到「服务暂时不可用，请稍后重试」
> ./scripts/q10-badkey.sh stop           # 恢复真实 Key
> ```
> 原理：用 `docker-compose.q10.yml` 覆盖 IM Worker 的 `LLM_API_KEY`，只影响容器环境变量。

### Web 后台

- 能看到每次对话的**问题、回答、工具调用、引用、Token、延迟**（`/logs` 页）
- 上传新文档 → 轮询到 `indexed` → IM 立即能命中
- 删除文档 → IM 不再命中（向量删除 + 状态过滤双保险）
- `/chat` 调试页：答案逐 token 出现，引用可点击查看原文并高亮
- 两个用户交错提问，上下文互不串（三要素会话隔离）

### 自动化自测

```bash
# Q1-Q9 + 引用可点 + 多用户隔离（需要服务已启动、已灌数据）
python scripts/eval_acceptance.py

# 额外覆盖：Mock API、同名替换、删除生效、引用原文
python scripts/eval_container.py
```

最近一次实测（2026-12-04）：**13/13 通过**；完整记录见 [docs/验收自测报告.md](docs/验收自测报告.md)。

---

## 项目结构

```
xiaosu/
├── backend/
│   ├── api/            # documents（上传/列表/删除/chunk 原文）、chat（SSE）、logs、mock_api
│   ├── core/           # config、knowledge（解析/切块/向量/检索）、tools（6 工具）、agent、llm、logger
│   ├── db/             # schema、init、repos（文档/会话/消息/幂等）
│   ├── tests/          # 切块、拒答、Mock LLM Agent、Stream/IM 路由
│   ├── scripts_gen/    # 生成 PDF/DOCX 测试文档
│   ├── main.py / im_worker.py
├── frontend/
│   ├── app/            # documents / logs / settings / chat
│   └── components/     # CitationList（引用列表 + 原文弹层高亮）
├── data/               # knowledge（6 篇：md/txt/pdf/docx）、mock（员工/考勤/订单）
├── scripts/            # start.sh / start.ps1 / stop.sh / test.sh / seed.sh
├── docs/screenshots/   # README 截图
├── docker-compose.yml  # chroma + backend + im-worker + frontend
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

- **钉钉机器人不支持逐 token 流式**：IM 侧先回「⏳ 正在为你查询」，再回完整答案；Web 调试页是真流式（这是平台能力限制，README 明确说明）。
- RAG 依赖 Embedding 服务可达：若本机开了代理/加速器导致 `EMBEDDING_BASE_URL` 的域名不可达，请把该域名加入代理直连规则（错误提示会指明原因）。
- SQLite 单机适合演示；高并发需换 PostgreSQL。
- 知识库文档均为 AI 生成的虚构公司数据，仅供测试。
- 演示环境为本地 Docker Compose；未部署公网（附 30 秒演示视频说明）。
- PDF 为文本型 PDF，扫描件需要 OCR（未实现）。

---

*本项目为招聘笔试作品，代码归作者所有。*
