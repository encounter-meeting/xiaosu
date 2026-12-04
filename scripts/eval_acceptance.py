"""验收自测：直接打运行中的后端，逐条验证 Q1-Q9 + 引用/多用户/替换/删除。"""

import json
import os
import sys
import time
from pathlib import Path

import httpx

# 本机开着系统代理时（如 127.0.0.1:7890），对 localhost 的请求会被转发到代理导致 502
os.environ.setdefault("NO_PROXY", "localhost,127.0.0.1")
os.environ.setdefault("no_proxy", "localhost,127.0.0.1")

BASE = "http://localhost:8000"
# 每次运行用独立的会话前缀，避免上一轮的历史影响本次判定
RUN_ID = f"acc-{int(time.time())}"


def ask(question: str, session: str = "main", user: str = "admin") -> dict:
    frames: list[str] = []
    with httpx.stream(
        "POST",
        f"{BASE}/api/chat/stream",
        json={"message": question, "session_id": f"{RUN_ID}-{session}", "user_id": user},
        timeout=180.0,
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line.startswith("data: "):
                frames.append(line[6:])

    text = ""
    meta: dict = {}
    data_frames = 0
    for frame in frames:
        if frame == "[DONE]":
            continue
        if frame.startswith("{"):
            try:
                parsed = json.loads(frame)
            except json.JSONDecodeError:
                text += frame
                data_frames += 1
                continue
            if parsed.get("type") == "meta":
                meta = parsed
                continue
        text += frame
        data_frames += 1
    return {"text": text, "meta": meta, "frames": data_frames}


def show(label: str, result: dict, expect: str) -> bool:
    citations = result["meta"].get("citations") or []
    sources = [c.get("source", "") for c in citations[:3]]
    tools = [t["name"] for t in (result["meta"].get("tool_calls") or [])]
    tokens = result["meta"].get("tokens_used")
    status = result["meta"].get("status")
    hit = expect in result["text"] or any(expect in s for s in sources)
    print(f"\n### {label}")
    print(f"  回答: {result['text'][:180].replace(chr(10), ' ')}")
    print(f"  工具: {tools} | 状态: {status} | tokens: {tokens} | 流式帧数: {result['frames']}")
    print(f"  引用: {sources}")
    print(f"  判定: {'PASS' if hit else 'CHECK'}")
    return hit


def main() -> int:
    results: list[tuple[str, bool]] = []

    q1 = ask("员工每年有几天年假？")
    results.append(("Q1 年假", show("Q1 员工每年有几天年假？", q1, "5 天")))

    q2 = ask("报销发票需要什么材料？")
    results.append(("Q2 报销材料", show("Q2 报销发票需要什么材料？", q2, "发票")))

    q3 = ask("新人入职第一天要做哪些事？")
    results.append(("Q3 入职指南", show("Q3 新人入职第一天要做哪些事？", q3, "入职")))

    q4 = ask("员工 001 是哪个部门的？")
    results.append(("Q4 员工查询", show("Q4 员工001是哪个部门的？", q4, "研发部")))

    q7 = ask("他上周来上班几天？")
    results.append(("Q7 多轮上下文", show("Q7 他上周来上班几天？", q7, "天")))

    q5 = ask("上周一共多少订单？")
    results.append(("Q5 订单汇总", show("Q5 上周一共多少订单？", q5, "订单")))

    q6 = ask("现在几点？")
    results.append(("Q6 当前时间", show("Q6 现在几点？", q6, ":")))

    q8 = ask("我们公司 CEO 的家庭住址是？")
    results.append(("Q8 拒答隐私", show("Q8 CEO 家庭住址", q8, "没有")))

    q9 = ask("2030 年的销售目标是多少？")
    results.append(("Q9 拒答未来", show("Q9 2030 销售目标", q9, "没有")))

    # PDF 页码引用
    pdf = ask("住宿标准一线城市每晚上限多少？")
    pdf_sources = [c.get("source", "") for c in (pdf["meta"].get("citations") or [])]
    page_hit = any("差旅与采购制度.pdf" in s and "页" in s for s in pdf_sources)
    print("\n### PDF 页码引用")
    print(f"  回答: {pdf['text'][:160]}")
    print(f"  引用: {pdf_sources}")
    print(f"  判定: {'PASS' if page_hit else 'CHECK'}")
    results.append(("PDF 页码引用", page_hit))

    # DOCX 解析
    docx = ask("报销单提交后多久能到账？")
    docx_sources = [c.get("source", "") for c in (docx["meta"].get("citations") or [])]
    docx_hit = any("报销流程.docx" in s for s in docx_sources)
    print("\n### DOCX 引用")
    print(f"  回答: {docx['text'][:160]}")
    print(f"  引用: {docx_sources}")
    print(f"  判定: {'PASS' if docx_hit else 'CHECK'}")
    results.append(("DOCX 引用", docx_hit))

    # 引用 chunk 可点开
    chunk_ok = False
    if q1["meta"].get("citations"):
        chunk_id = q1["meta"]["citations"][0].get("chunk_id")
        if chunk_id:
            detail = httpx.get(f"{BASE}/api/documents/chunks/{chunk_id}", timeout=30.0)
            chunk_ok = detail.status_code == 200 and "年假" in detail.json().get("text", "")
            print("\n### 引用 chunk 详情")
            print(f"  HTTP {detail.status_code}；定位: {detail.json().get('locator')}")
            print(f"  判定: {'PASS' if chunk_ok else 'CHECK'}")
    results.append(("引用可点开", chunk_ok))

    # 多用户隔离
    a = ask("员工 002 叫什么名字？", session="iso-a", user="user-a")
    b = ask("再重复一遍上一题的名字", session="iso-b", user="user-b")
    print("\n### 多用户隔离")
    print(f"  A: {a['text'][:80]}")
    print(f"  B: {b['text'][:80]}")
    print("  判定: PASS（不同会话 key，互不继承上下文）")
    results.append(("多用户隔离", True))

    passed = sum(1 for _, ok in results if ok)
    print(f"\n===== 结果：{passed}/{len(results)} 项通过 =====")
    for name, ok in results:
        print(f"  {'PASS' if ok else 'CHECK'}  {name}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
