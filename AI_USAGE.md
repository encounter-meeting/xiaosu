# AI 工具使用记录

「小苏」是公司内部 AI 助手：员工在钉钉里 @ 它问制度和业务数据，管理员在 Web 后台维护知识库。项目由我独立完成，AI 参与了大部分代码的初稿。下面只写能在仓库里查到的内容；记不清原话的地方标了【待你确认】。

## 1. 用了哪些 AI 工具，分别用在哪些环节

| 工具 | 怎么用 | 产出落在哪 | 我做了什么 |
|---|---|---|---|
| AI 编程助手（命令行 Agent，Claude Code / Codex 一类）【待你确认：具体产品名】 | 出初版实现、读 traceback、补测试骨架 | `core/knowledge.py` 切块与索引、`core/tools.py` 六个工具、`db/repos.py` 的 SQL、`im_worker.py` 的 handler | 逐文件读完再改；外部协议自己查文档核对 |
| 网页对话模型【待你确认：模型与版本】 | 解释 SDK 行为、对比 Chroma 0.5 与 1.x 客户端差异 | 不进仓库 | 当候选答案，用代码或日志验证后才采用 |
| 生成式模型 | 造测试语料 | `data/knowledge/` 6 篇（md/txt/pdf/docx）、`data/mock/` 三份 JSON | 改过退款、迟到等边界 case；PDF/DOCX 由 `scripts_gen/gen_test_docs.py` 生成并验证解析 |

分工原则：AI 写实现，我定契约——字段名、文档状态机、阈值、错误码、依赖版本。

补充一句关于语料：`data/knowledge/` 的 6 篇文档是 AI 按"公司虚构制度"生成的，里面没有真实员工数据；这一点在 README 的"已知限制"里也写明了。

## 2. 一个具体例子：那行多出来的 `NumberNotDefined`

**场景**：给 `calculator` 加"表达式非法时返回友好错误"的分支。

**Prompt（按当时意图复述，原话没留）**：用 simpleeval 写受限计算器，不要用 eval；表达式非法或计算出错时返回 `{"error": ...}`，别让异常冒到工具层。

**AI 生成的代码**（当时容器里 `/app/core/tools.py:10` 及工具函数）：

```python
# 摘录：core/tools.py（省略白名单校验与空表达式分支）
from simpleeval import EvalWithCompoundTypes, NumberNotDefined

    try:
        evaluator = EvalWithCompoundTypes()
        result = evaluator.eval(expression)
        return json.dumps({"result": result, "expression": expression}, ensure_ascii=False)
    except (NumberNotDefined, Exception) as e:
        return json.dumps({"error": f"计算失败：{str(e)}"}, ensure_ascii=False)
```

**现象**：容器里 `POST /api/chat/stream` 直接 500，日志是 `ImportError: cannot import name 'NumberNotDefined' from 'simpleeval'`。

**我改成**（当前 `core/tools.py:10`、`:304-319`）：

```python
# 摘录：core/tools.py（省略白名单校验与空表达式分支）
from simpleeval import EvalWithCompoundTypes

    try:
        evaluator = EvalWithCompoundTypes()
        result = evaluator.eval(expression)
        return json.dumps({"result": result, "expression": expression}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"计算失败：{str(e)}"}, ensure_ascii=False)
```

**为什么改**：

1. `except (NumberNotDefined, Exception)` 冗余，`Exception` 已覆盖一切，多写一个名字只让 import 更容易炸；
2. 这个名字不存在。`uv.lock` 锁的 simpleeval 1.0.8 导出的是 `NameNotDefined`；我在 venv 里跑 `python -c "from simpleeval import NumberNotDefined"`，今天仍能复现同一个 ImportError；
3. 炸点比想象靠前：`tools.py` import 失败会连累 `core/agent.py`，`api/chat.py` 的 `from core.agent import run_agent` 在函数体内，所以路由能注册、请求进来才 500。

**本地为什么没发现**：容器是 24 小时前构建的（`docker compose ps` 里 backend 的 CREATED 为 24 hours ago），我改完只起了本地 uvicorn。此后规矩：改完必须 `docker compose up -d --build`，再打一次 `/health` 和 `/api/chat/stream`。

改动范围我也刻意收窄：只动 import 行和 `except` 那一句，白名单正则、空表达式分支、`ensure_ascii=False` 全部保持原样，方便出问题时一眼看出是哪一处引起的。

## 3. 一次 AI 把我带沟里：说好的流式，其实是整块吐

**发生了什么**：要求"边生成边显示"。AI 给的 `run_agent` 在工具循环里调的是非流式 `chat()`，整段回答生成完才 `yield final_text` 一次性下发，代码里还留了句自述"直接 yield 已生成完整文本（非流式生成）"——这句注释已随旧实现删掉；前端 SSE 只是把这一整块包成一个 `data:` 帧。

**怎么发现的**：`curl -N` 打 `/api/chat/stream` 只收到一个 data 帧；回头读代码，注释自己招了。更麻烦的是 `HANDOVER.md` 第十节写着"支持真 SSE 流式"，我先信了文档。

**怎么收拾**：`core/llm.py` 的 `chat_stream` 补工具调用分片累积（协议里 `tool_calls` 按 `index` 分片下发，`arguments` 要拼字符串）；`run_agent` 改成 `async for event in chat_stream(...)`，`delta` 直接 `yield`；补回归测试 `test_agent_streams_in_multiple_frames`，断言帧数 ≥ 2 且 `"".join(frames)` 等于完整句子——只断"有输出"抓不到伪流式。

同类还有一次：钉钉 SDK 把连接 `ticket` 明文打进日志，`im_worker.py:29-46` 的 `DingTalkLogFilter` 换成 `[REDACTED]`，顺手修了 SDK 那条 `record.args` 是 dict 而非 tuple 的格式化异常。

还有一次更隐蔽的：钉钉里实测 Q4「员工 001 是哪个部门的？」整条挂掉，回答是「工具执行失败，连接失败」，而同样的问答在 Web 调试页一直是好的。原因是工具层用 `http://localhost:{APP_PORT}` 调自己的 Mock API——后端容器里成立，但 IM Worker 是**另一个容器**，它里面的 `localhost` 不是后端。定位方法是进 `xiaosu-im-worker-1` 里 `python -c "httpx.get('http://localhost:8000/...')"` 复现连接失败、换成 `http://backend:8000` 立刻 200。修复：新增 `INTERNAL_API_BASE_URL` 配置，compose 里给 im-worker 指向 `http://backend:8000`，并补了两条配置测试防回归。教训是"同一个函数在两种部署形态下跑"，验证必须覆盖两种形态，不能只在 Web 端跑通。

## 4. 怎么验证 AI 生成的代码是对的

1. **Mock LLM 跑循环**：`cd backend && uv run pytest tests/ -v`。四个测试文件、二十余条用例，`patch("core.agent.chat_stream")` 按轮次返回"先 tool_calls、再文本"，不需要真实 Key；`test_reject_when_similarity_below_threshold` 验 0.25 相似度被拒。
2. **契约级复现 + 容器冒烟**：先在最小上下文复现，确认根因再改；改完 `docker compose up -d --build` → `curl /health` → `POST /api/chat/stream` → `docker compose logs backend`。
3. **真实 IM 联调**：`logs/local-im-worker-verified.out.log` 里三次 `im.replied` 的 `latency_ms` 是 5453 / 7764 / 2781，`tool.execute search_knowledge` 按轮出现，`endpoint is` 行已是 `[REDACTED]`，同名 `.err.log` 0 行。
4. **数据面核查**：直接开 SQLite 看 `documents.mime_type`，当初三篇 `.md` 全是 `application/octet-stream`（`.txt` 是 `text/plain`），回查到 `api/documents.py` 的 `file.content_type or "application/octet-stream"`——浏览器上传 .md 不带 MIME。后来按扩展名兜底映射（`MIME_BY_EXTENSION`）修掉，新上传的文档 MIME 正确。
5. **阈值不拍脑袋**：实测检索分布，正样本 0.59–0.75，负样本 0.31–0.43（"CEO 的家庭住址"0.434、"2030 年的销售目标"0.377），0.45 落在空隙里；再把阈值推到 0 和 1 两端各跑一遍验边界。测量脚本没入库【待你确认：是否补成 `scripts/eval_threshold.py`】。
6. **版本对齐**：`uv.lock` 与 compose 镜像都是 chromadb 1.5.9，venv 里 `chromadb.__version__` 也是 1.5.9；但 `docker image ls` 里还躺着一个 0.5.23（24 个月前），而 `pyproject.toml` 写的是 `chromadb>=0.5.23`。
7. **看日志里的状态迁移**：改完只看接口返回不够，还要看 `logs/app.log` 里 structlog 的 event 名是否按预期出现（`document.upload` → `document.indexed`，对话侧是 `tool.execute` → `im.replied`），状态机走错时这一步最先暴露。
8. **引用能不能点开**：`GET /api/documents/chunks/{chunk_id}` 返回原文片段和 `document_deleted` 标记，用来确认"答案里引的那段原文还在"，而不是只看引用标题对不对。

## 5. 如果再做一遍

1. **先定契约再让 AI 写实现**：依赖版本、要用的符号、错误码列清楚再开工，import 行和接口签名自己写。上面那个 ImportError 就是"让 AI 顺手写 import"的代价。
2. **每个交付都要一条可执行验证**：不给 `curl` 或 `pytest` 的"已完成"不算完成——伪流式就是没有验收标准才混过去的。
3. **禁止宽泛 except**：只 catch 具体异常；面向用户的错误不回显供应商响应正文（`knowledge.py` 的 `_embedding_error_message` 按 401/403/404/429/5xx 分类）。
4. **环境一致性进流程**：改完 rebuild，版本号写死不用 `>=`，Embedding 与 LLM 的 Key / Base URL 分开（DeepSeek 不提供 embedding）。
5. **不让 AI 写"完成度声明"**：注释和文档里"支持真流式"这类话必须由代码事实支撑；现在的做法是从代码和日志摘证据写文档，写完逐条对一遍。
6. **把 AI 用成 reviewer，而不只是 author**：让它先读我的 diff 找边界漏洞（并发、空结果、超时），比让它从零写新模块产出更稳定——新模块我自己写骨架，AI 填分支。

> 本文不引用 `HANDOVER.md` 里未经代码验证的说法（如 12/3 版第十节的"支持真 SSE 流式"）。

> 本文由 AI 编程助手基于项目实际代码与日志起草，待作者核对。
