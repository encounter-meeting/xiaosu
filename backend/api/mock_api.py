"""Mock 内部 API：员工、考勤、订单（数据来自 JSON 文件）。"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, HTTPException

from core.config import get_settings
from core.logger import get_logger

router = APIRouter(prefix="/api/internal", tags=["mock-internal-api"])
log = get_logger(__name__)

# mock 数据里的日期以 2026-12-01 为锚点。读取时按"今天"整体平移，
# 保证「上周/最近 30 天」这类问题在任何日期演示都能查到数据。
DATA_ANCHOR = date(2026, 12, 1)


def _load(filename: str) -> list[dict]:
    path = get_settings().data_dir / "mock" / filename
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _shift_dates(records: list[dict]) -> list[dict]:
    """把记录里的 date 字段整体平移到以今天为基准，避免演示数据"过期"。

    必须按**整周**平移：按天平移会让周一的考勤记录漂到周六，
    回答里就会出现"周日上班"这种一眼假的数据。
    """
    delta_days = ((date.today() - DATA_ANCHOR).days // 7) * 7
    if delta_days == 0:
        return records
    shifted: list[dict] = []
    for record in records:
        try:
            new_date = date.fromordinal(date.fromisoformat(record["date"]).toordinal() + delta_days)
            shifted.append({**record, "date": new_date.isoformat()})
        except (KeyError, ValueError):
            shifted.append(record)
    return shifted


@router.get("/employee/{employee_id}")
async def get_employee(employee_id: str):
    """查询员工基本信息。"""
    employees = _load("employees.json")
    for emp in employees:
        if str(emp.get("id")) == employee_id:
            return emp
    raise HTTPException(status_code=404, detail=f"员工 {employee_id} 不存在")


@router.get("/attendance")
async def get_attendance(
    emp_id: str,
    start_date: str | None = None,
    end_date: str | None = None,
):
    """查询考勤记录（按员工 ID 和日期范围过滤，只统计工作日）。"""
    records = _shift_dates(_load("attendance.json"))

    # 默认：最近 30 天
    if not end_date:
        end_date = date.today().isoformat()
    if not start_date:
        start_date = (date.today() - timedelta(days=30)).isoformat()

    result = []
    for record in records:
        if str(record.get("emp_id")) != emp_id:
            continue
        if not (start_date <= record.get("date", "") <= end_date):
            continue
        try:
            # 周末不计考勤，避免出现"周日上班"这类一眼假的数据
            if date.fromisoformat(record["date"]).weekday() >= 5:
                continue
        except (KeyError, ValueError):
            pass
        result.append(record)
    return {"emp_id": emp_id, "start_date": start_date, "end_date": end_date, "records": result}


@router.get("/orders")
async def get_orders(
    start_date: str | None = None,
    end_date: str | None = None,
    status: str | None = None,
):
    """查询订单列表（按日期范围和状态过滤），返回列表及汇总数据。"""
    orders = _shift_dates(_load("orders.json"))

    if not end_date:
        end_date = date.today().isoformat()
    if not start_date:
        start_date = (date.today() - timedelta(days=30)).isoformat()

    filtered = [
        o for o in orders
        if start_date <= o.get("date", "") <= end_date
        and (status is None or o.get("status") == status)
    ]

    total_amount = sum(o.get("amount", 0) for o in filtered)
    return {
        "start_date": start_date,
        "end_date": end_date,
        "count": len(filtered),
        "total_amount": round(total_amount, 2),
        "orders": filtered,
    }
