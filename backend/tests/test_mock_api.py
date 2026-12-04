"""Mock 数据日期平移测试：必须按整周平移，否则考勤会漂到周末。"""

import asyncio
from datetime import date

from api import mock_api
from api.mock_api import DATA_ANCHOR, _shift_dates


def test_shift_preserves_weekday(monkeypatch):
    records = [{"id": "x", "date": "2026-11-24"}]  # 周二
    shifted = _shift_dates(records)

    old = date.fromisoformat(records[0]["date"])
    new = date.fromisoformat(shifted[0]["date"])

    assert (new.toordinal() - old.toordinal()) % 7 == 0
    assert new.weekday() == old.weekday()


def test_shift_is_week_aligned(monkeypatch):
    delta = (date.today() - DATA_ANCHOR).days
    expected = (delta // 7) * 7

    shifted = _shift_dates([{"date": DATA_ANCHOR.isoformat()}])

    actual_delta = date.fromisoformat(shifted[0]["date"]).toordinal() - DATA_ANCHOR.toordinal()
    assert actual_delta == expected


def test_shift_handles_bad_date():
    records = [{"date": "not-a-date"}]

    assert _shift_dates(records) == records


def test_attendance_skips_weekend_records(monkeypatch):
    fake = [
        {"emp_id": "001", "date": "2026-11-28", "status": "normal"},  # 周六
        {"emp_id": "001", "date": "2026-11-27", "status": "normal"},  # 周五
    ]
    monkeypatch.setattr(mock_api, "_load", lambda name: fake)
    monkeypatch.setattr(mock_api, "_shift_dates", lambda records: records)

    result = asyncio.run(mock_api.get_attendance("001", "2026-11-23", "2026-11-29"))

    assert [r["date"] for r in result["records"]] == ["2026-11-27"]
