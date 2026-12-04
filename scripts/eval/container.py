"""容器内修复后的针对性验证：Mock API、引用 meta、同名替换、删除生效。"""

import json
import os
import time
from pathlib import Path

import httpx

# 本机开着系统代理时（如 127.0.0.1:7890），对 localhost 的请求会被转发到代理导致 502
os.environ.setdefault("NO_PROXY", "localhost,127.0.0.1")
os.environ.setdefault("no_proxy", "localhost,127.0.0.1")

BASE = "http://localhost:8000"
# 脚本在 scripts/eval/ 下，仓库根目录要向上三级
ROOT = Path(__file__).resolve().parent.parent.parent
KNOWLEDGE = ROOT / "data" / "knowledge"


def ask(question: str, session: str) -> dict:
    frames: list[str] = []
    with httpx.stream(
        "POST",
        f"{BASE}/api/chat/stream",
        json={"message": question, "session_id": session, "user_id": "probe"},
        timeout=180.0,
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line.startswith("data: "):
                frames.append(line[6:])

    text, meta, count = "", {}, 0
    for frame in frames:
        if frame == "[DONE]":
            continue
        if frame.startswith("{"):
            try:
                parsed = json.loads(frame)
            except json.JSONDecodeError:
                text += frame
                count += 1
                continue
            if parsed.get("type") == "meta":
                meta = parsed
                continue
        text += frame
        count += 1
    return {"text": text, "meta": meta, "frames": count}


def upload(path: Path) -> dict:
    with path.open("rb") as handle:
        response = httpx.post(
            f"{BASE}/api/documents/upload",
            files={"file": (path.name, handle, "application/octet-stream")},
            timeout=60.0,
        )
    response.raise_for_status()
    return response.json()


def wait_indexed(name: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        docs = httpx.get(f"{BASE}/api/documents", timeout=30.0).json()["documents"]
        doc = next((d for d in docs if d["filename"] == name), None)
        if doc and doc["status"] not in ("pending", "deleting"):
            return doc
        time.sleep(3)
    raise TimeoutError(f"{name} 索引超时")


def main() -> None:
    print("=== 1. Mock 内部 API ===")
    employee = httpx.get(f"{BASE}/api/internal/employee/001", timeout=20.0)
    print("  employee/001:", employee.status_code, employee.text[:120])
    orders = httpx.get(
        f"{BASE}/api/internal/orders?start_date=2026-11-23&end_date=2026-11-29",
        timeout=20.0,
    )
    print("  orders(上周):", orders.status_code, orders.json().get("count"), "单")
    attendance = httpx.get(
        f"{BASE}/api/internal/attendance?emp_id=001&start_date=2026-11-23&end_date=2026-11-29",
        timeout=20.0,
    )
    print("  attendance(上周) 记录数:", len(attendance.json().get("records", [])))

    print("\n=== 2. 全新会话逐题（避免历史污染）===")
    questions = [
        ("员工 001 是哪个部门的？", "研发部"),
        ("上周一共多少订单？", "单"),
        ("住宿标准一线城市每晚上限多少？", "600"),
        ("报销单提交后多久能到账？", "工作日"),
    ]
    for index, (question, expect) in enumerate(questions):
        result = ask(question, f"fresh-{index}")
        tools = [t["name"] for t in (result["meta"].get("tool_calls") or [])]
        sources = [c.get("source", "") for c in (result["meta"].get("citations") or [])][:3]
        ok = expect in result["text"]
        print(f"\n  Q: {question}")
        print(f"  A: {result['text'][:150].replace(chr(10), ' ')}")
        print(f"  工具={tools} 引用={sources}")
        print(f"  帧数={result['frames']} tokens={result['meta'].get('tokens_used')} => {'PASS' if ok else 'CHECK'}")

    print("\n=== 3. 同名替换（改年假天数 5→7 再换回）===")
    tmpdir = ROOT / "data" / ".eval-tmp"
    tmpdir.mkdir(parents=True, exist_ok=True)
    original = (KNOWLEDGE / "员工手册.md").read_text(encoding="utf-8")
    changed = original.replace("5 天年假", "7 天年假", 1)
    assert changed != original, "未找到可替换文本"
    # 同名文件覆盖：文件名必须仍是「员工手册.md」，才会走替换逻辑
    same_name = tmpdir / "员工手册.md"
    same_name.write_text(changed, encoding="utf-8")
    upload(same_name)
    doc = wait_indexed("员工手册.md")
    print(f"  替换后 chunks={doc['chunk_count']}")
    result = ask("入职满 1 年不满 3 年有几天年假？", "replace-check-1")
    print(f"  回答(期望出现 7 天): {result['text'][:160].replace(chr(10), ' ')}")
    print(f"  => {'PASS' if '7 天' in result['text'] else 'CHECK'}")
    # 还原
    same_name.write_text(original, encoding="utf-8")
    upload(same_name)
    wait_indexed("员工手册.md")
    result = ask("入职满 1 年不满 3 年有几天年假？", "replace-check-2")
    print(f"  还原后回答(期望 5 天): {result['text'][:160].replace(chr(10), ' ')}")
    print(f"  => {'PASS' if '5 天' in result['text'] else 'CHECK'}")

    print("\n=== 4. 删除后不再命中 ===")
    delete_doc = tmpdir / "临时食堂说明.md"
    delete_doc.write_text("# 临时说明\n\n公司食堂在 3 楼，午餐 11:30 开始。\n", encoding="utf-8")
    created = upload(delete_doc)
    wait_indexed("临时食堂说明.md")
    before = ask("公司食堂在几楼？", "delete-check-1")
    print(f"  删除前: {before['text'][:120].replace(chr(10), ' ')}")
    before_hit = "3 楼" in before["text"] or "三楼" in before["text"]
    print(f"  => {'PASS' if before_hit else 'CHECK'}")
    httpx.delete(f"{BASE}/api/documents/{created['id']}", timeout=30.0)
    time.sleep(5)
    after = ask("公司食堂在几楼？", "delete-check-2")
    print(f"  删除后: {after['text'][:120].replace(chr(10), ' ')}")
    after_hit = "3 楼" in after["text"] or "三楼" in after["text"]
    print(f"  => {'PASS' if not after_hit else 'FAIL'}")
    delete_doc.unlink(missing_ok=True)
    import shutil

    shutil.rmtree(tmpdir, ignore_errors=True)

    print("\n=== 5. 引用 chunk 详情 + 已删除标记 ===")
    result = ask("员工每年有几天年假？", "chunk-check")
    citations = result["meta"].get("citations") or []
    if citations:
        chunk_id = citations[0].get("chunk_id")
        detail = httpx.get(f"{BASE}/api/documents/chunks/{chunk_id}", timeout=30.0)
        payload = detail.json()
        print(f"  HTTP {detail.status_code} locator={payload.get('locator')} deleted={payload.get('document_deleted')}")
        print(f"  text={payload.get('text', '')[:80]!r}")


if __name__ == "__main__":
    main()
