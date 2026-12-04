"""工具注册表：description 精心编写，驱动 LLM 自主决策。"""

from __future__ import annotations

import json
import zoneinfo
from datetime import datetime, timedelta, date

import httpx
from simpleeval import EvalWithCompoundTypes

from core.config import get_settings
from core.logger import get_logger

log = get_logger(__name__)

# ── 工具定义（OpenAI Function Calling 格式） ──────────────

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": (
                "当用户询问公司制度、政策、规定、流程、福利、入职、报销、年假、加班、"
                "出差等信息时，从公司内部知识库文档中检索相关内容。"
                "该工具返回文档原文片段和来源，你必须基于这些内容回答，不能凭空编造。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词，尽量用问题的核心概念，如「年假天数」「报销材料」",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_employee",
            "description": (
                "当用户询问某个员工的部门、职级、姓名、联系方式等个人信息时使用。"
                "需要提供员工 ID（如 001、002）。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_id": {
                        "type": "string",
                        "description": "员工 ID，如 \"001\"",
                    }
                },
                "required": ["employee_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_attendance",
            "description": (
                "当用户询问某员工的考勤情况：是否上班、出勤天数、是否迟到、缺勤次数时使用。"
                "可以指定日期范围，默认查询最近 30 天。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_id": {"type": "string", "description": "员工 ID"},
                    "start_date": {"type": "string", "description": "开始日期 ISO 格式，如 2026-11-01"},
                    "end_date": {"type": "string", "description": "结束日期 ISO 格式，如 2026-11-30"},
                },
                "required": ["employee_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "aggregate_orders",
            "description": (
                "当用户询问订单数量、销售额、某段时间的营业情况时使用。"
                "返回指定日期范围内的订单数、总金额（退款为负数，已计入）。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {"type": "string", "description": "开始日期，如 2026-11-01"},
                    "end_date": {"type": "string", "description": "结束日期，如 2026-11-30"},
                    "status": {
                        "type": "string",
                        "description": "过滤订单状态：completed / refund / cancelled，不传则全部",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "current_time",
            "description": "当用户询问现在几点、今天日期、当前时间时使用。返回 Asia/Shanghai 时区的当前时间。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": (
                "当用户需要做数学计算，如加减乘除、百分比、幂运算时使用。"
                "输入数学表达式字符串，支持 +、-、*、/、**、%、()。不能执行代码。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "数学表达式，如 \"(1280 + 960) * 0.85\"",
                    }
                },
                "required": ["expression"],
            },
        },
    },
]


# ── 工具执行 ──────────────────────────────────────────────

async def execute_tool(name: str, arguments_json: str) -> str:
    """执行工具，返回 JSON 字符串结果。"""
    try:
        args = json.loads(arguments_json) if arguments_json else {}
    except json.JSONDecodeError:
        return json.dumps({"error": "参数解析失败"}, ensure_ascii=False)

    log.info("tool.execute", name=name, args=list(args.keys()))

    try:
        if name == "search_knowledge":
            return await _tool_search_knowledge(args.get("query", ""))
        elif name == "get_employee":
            return await _tool_get_employee(args.get("employee_id", ""))
        elif name == "query_attendance":
            return await _tool_query_attendance(
                args.get("employee_id", ""),
                args.get("start_date"),
                args.get("end_date"),
            )
        elif name == "aggregate_orders":
            return await _tool_aggregate_orders(
                args.get("start_date"),
                args.get("end_date"),
                args.get("status"),
            )
        elif name == "current_time":
            return _tool_current_time()
        elif name == "calculator":
            return _tool_calculator(args.get("expression", ""))
        else:
            return json.dumps({"error": f"未知工具：{name}"}, ensure_ascii=False)
    except Exception as e:
        log.error("tool.error", name=name, error=str(e))
        return json.dumps({"error": f"工具执行失败：{str(e)}"}, ensure_ascii=False)


# ── 各工具实现 ────────────────────────────────────────────

async def _tool_search_knowledge(query: str) -> str:
    """RAG 检索，返回 Top-K 片段。"""
    from core.knowledge import search
    from db import repos

    s = get_settings()
    results = await search(query)

    if not results:
        return json.dumps({"found": False, "message": "知识库中未找到相关内容"}, ensure_ascii=False)

    # 过滤掉正在删除的文档（deleting 状态的向量仍可能在 Chroma 中，用状态过滤兜底；
    # 注意 failed 的新版重索引失败时旧版 chunk 仍在服务，不应排除）
    deleting_docs = {
        d["id"] for d in await repos.list_documents()
        if d.get("status") == "deleting"
    }
    results = [r for r in results if r["doc_id"] not in deleting_docs]

    # 拒答阈值过滤
    top_results = [r for r in results if r["similarity"] >= s.rag_reject_threshold]

    if not top_results:
        return json.dumps(
            {"found": False, "message": "知识库中未找到相关内容，相似度低于阈值"},
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "found": True,
            "results": [
                {
                    "chunk_id": r["chunk_id"],
                    "doc_id": r["doc_id"],
                    "filename": r["filename"],
                    "locator": r["locator"],
                    "text": r["text"],
                    "source": f"{r['filename']} · {r['locator']}",
                    "similarity": r["similarity"],
                }
                for r in top_results[: s.rag_top_k]
            ],
        },
        ensure_ascii=False,
    )


async def _call_internal_api(path: str, params: dict | None = None) -> dict:
    """调用内部 Mock API（后端容器内是 localhost；IM Worker 容器内是 http://backend:8000）。

    trust_env=False：内部调用不应走系统代理，否则本机开着 Clash 之类的代理时，
    localhost 请求会被转发到代理端口，表现为「连接失败 / 502」。
    """
    s = get_settings()
    base_url = s.internal_api_base
    async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
        resp = await client.get(f"{base_url}/api/internal{path}", params=params)
        resp.raise_for_status()
        return resp.json()


async def _tool_get_employee(employee_id: str) -> str:
    if not employee_id:
        return json.dumps({"error": "未提供员工 ID"}, ensure_ascii=False)
    try:
        data = await _call_internal_api(f"/employee/{employee_id}")
        return json.dumps(data, ensure_ascii=False)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return json.dumps({"error": f"员工 {employee_id} 不存在"}, ensure_ascii=False)
        raise


async def _tool_query_attendance(
    employee_id: str, start_date: str | None, end_date: str | None
) -> str:
    if not employee_id:
        return json.dumps({"error": "未提供员工 ID"}, ensure_ascii=False)

    # 模型常忘记传日期：默认最近 7 天（而不是 30 天），避免把"上周"答成月统计
    tz = zoneinfo.ZoneInfo("Asia/Shanghai")
    if not end_date:
        end_date = datetime.now(tz).date().isoformat()
    if not start_date:
        start = datetime.now(tz).date() - timedelta(days=6)
        start_date = start.isoformat()

    params: dict = {"emp_id": employee_id, "start_date": start_date, "end_date": end_date}
    data = await _call_internal_api("/attendance", params)
    # 统计出勤天数
    records = data.get("records", [])
    present = sum(1 for r in records if r.get("status") in ("normal", "late"))
    absent = sum(1 for r in records if r.get("status") == "absent")
    data["summary"] = {
        "date_range": f"{start_date} ~ {end_date}",
        "present_days": present,
        "absent_days": absent,
        "total_records": len(records),
    }
    return json.dumps(data, ensure_ascii=False)


async def _tool_aggregate_orders(
    start_date: str | None, end_date: str | None, status: str | None
) -> str:
    params: dict = {}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    if status:
        params["status"] = status
    data = await _call_internal_api("/orders", params)
    return json.dumps(data, ensure_ascii=False)


def _tool_current_time() -> str:
    tz = zoneinfo.ZoneInfo("Asia/Shanghai")
    now = datetime.now(tz)
    return json.dumps(
        {
            "datetime": now.strftime("%Y-%m-%d %H:%M:%S"),
            "timezone": "Asia/Shanghai",
            "weekday": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()],
        },
        ensure_ascii=False,
    )


def _tool_calculator(expression: str) -> str:
    """受限算术解析，不用 eval，防止代码注入。"""
    if not expression.strip():
        return json.dumps({"error": "表达式为空"}, ensure_ascii=False)

    # 白名单：只允许数字、运算符、空格和括号
    import re
    if not re.match(r"^[\d\s\+\-\*\/\(\)\.\%\*\*]+$", expression):
        return json.dumps({"error": "表达式包含不允许的字符"}, ensure_ascii=False)

    try:
        evaluator = EvalWithCompoundTypes()
        result = evaluator.eval(expression)
        return json.dumps({"result": result, "expression": expression}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"计算失败：{str(e)}"}, ensure_ascii=False)
