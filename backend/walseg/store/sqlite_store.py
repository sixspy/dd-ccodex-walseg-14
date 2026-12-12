"""连接管理与迁移。"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from walseg.store.schema import SCHEMA_SQL, VOLUME_MIGRATION_COLUMNS


class SqliteStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=False, timeout=10.0)
        conn.row_factory = sqlite3.Row
        # 并发投喂时让写锁等待而不是立刻 database is locked
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        # WAL 下 NORMAL 仍保证事务原子与库完整性，仅放宽掉每次提交的额外 fsync，
        # 让超限暴雨中的拒纳快路径尾延迟稳定在值班预算内。
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            self._migrate_volumes(conn)
            conn.commit()

    def _migrate_volumes(self, conn: sqlite3.Connection) -> None:
        """为 walseg-14 之前创建的 segment_volumes 补齐预算熔断列。"""
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(segment_volumes)")}
        for column, declaration in VOLUME_MIGRATION_COLUMNS:
            if column not in existing:
                conn.execute(f"ALTER TABLE segment_volumes ADD COLUMN {column} {declaration}")
        # 旧库正式页权威计数回填：以正式段文件页数之和为准。
        conn.execute(
            """
            UPDATE segment_volumes
               SET formal_pages = COALESCE(
                       (SELECT SUM(page_count)
                          FROM segment_files sf
                         WHERE sf.volume_id = segment_volumes.id
                           AND sf.formal_status = 'formal'),
                       0)
             WHERE formal_pages = 0
            """
        )

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @contextmanager
    def immediate(self) -> Iterator[sqlite3.Connection]:
        """获取立即写锁的事务（BEGIN IMMEDIATE）。

        预算闸门的“读-判-占”必须在同一个立即写事务内完成，
        否则两路并发洪峰都会读到旧配额并各自超发。
        """
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self.connection() as conn:
            conn.execute(sql, params)

    def fetchone(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return cur.fetchone()

    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return list(cur.fetchall())
