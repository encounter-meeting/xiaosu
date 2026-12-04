"""数据库初始化：创建表、设置 PRAGMA。"""

from __future__ import annotations

import aiosqlite

from core.config import get_settings
from core.logger import get_logger
from db.schema import PRAGMAS, SCHEMA

log = get_logger(__name__)


async def init_db() -> None:
    """创建所有表（幂等，可重复执行）。"""
    settings = get_settings()
    db_path = settings.db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(str(db_path)) as conn:
        await conn.executescript(PRAGMAS)
        await conn.executescript(SCHEMA)
        await conn.commit()

    log.info("db.init", path=str(db_path))


if __name__ == "__main__":
    import asyncio

    asyncio.run(init_db())
    print("数据库初始化完成")
