"""SQLite 数据库管理（成员 D）。

设计要点：
    1. 数据库文件放用户数据目录 %APPDATA%\\SmartOrganizer\\smartorganizer.db，
       不放 exe 旁边——打包后的 exe 目录可能没有写权限。
    2. 每次操作独立连接、用完即关：GUI 可能在后台线程里调用，不共享
       长连接就省掉了线程安全问题；启用 WAL 减少读写互锁。
    3. 本模块只负责「存取」；业务规则（预览不入库、删除规则不删历史等）
       由 core/history_service 等上层服务保证。

作者：成员 D（数据库 + 特色功能）
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def default_db_path() -> Path:
    """默认数据库位置：%APPDATA%\\SmartOrganizer\\smartorganizer.db。"""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "SmartOrganizer" / "smartorganizer.db"


def _iso(value: datetime | str | None) -> str | None:
    """datetime → ISO 文本；文本原样返回（表里统一存文本）。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    return str(value)


class DbManager:
    """SQLite 存取层。测试时可传 db_path 指向临时文件。"""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else default_db_path()

    # ---- 连接与初始化 --------------------------------------------------

    def _conn(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # timeout：另一个线程还在写时等待 5 秒，而不是立刻报 database is locked
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_db(self) -> None:
        """建库建表。重复调用安全（IF NOT EXISTS）。"""
        schema = _SCHEMA_PATH.read_text(encoding="utf-8")
        conn = self._conn()
        try:
            with conn:
                conn.execute("PRAGMA journal_mode = WAL")
                conn.executescript(schema)
        finally:
            conn.close()

    # ---- 规则（供成员 C 的规则管理器调用） ------------------------------

    def create_rule(
        self,
        name: str,
        config_yaml: str,
        enabled: bool = True,
    ) -> int:
        """新建规则，返回规则 id。"""
        now = datetime.now().isoformat(timespec="seconds")
        conn = self._conn()
        try:
            with conn:
                cur = conn.execute(
                    "INSERT INTO rules (name, config_yaml, enabled, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (name, config_yaml, int(bool(enabled)), now, now),
                )
                return int(cur.lastrowid)
        finally:
            conn.close()

    def get_rules(self, enabled_only: bool = False) -> list[dict]:
        """返回全部规则（按 id 升序），供规则列表页渲染。"""
        sql = (
            "SELECT id, name, config_yaml, enabled, created_at, updated_at"
            " FROM rules"
        )
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY id"
        conn = self._conn()
        try:
            rows = conn.execute(sql).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def get_rule(self, rule_id: int) -> dict | None:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT id, name, config_yaml, enabled, created_at, updated_at"
                " FROM rules WHERE id = ?",
                (rule_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def update_rule(
        self,
        rule_id: int,
        name: str | None = None,
        config_yaml: str | None = None,
        enabled: bool | None = None,
    ) -> bool:
        """按需更新字段，未传的字段不动。"""
        fields: list[str] = []
        values: list[object] = []
        if name is not None:
            fields.append("name = ?")
            values.append(name)
        if config_yaml is not None:
            fields.append("config_yaml = ?")
            values.append(config_yaml)
        if enabled is not None:
            fields.append("enabled = ?")
            values.append(int(bool(enabled)))
        if not fields:
            return False
        fields.append("updated_at = ?")
        values.append(datetime.now().isoformat(timespec="seconds"))
        values.append(rule_id)

        conn = self._conn()
        try:
            with conn:
                cur = conn.execute(
                    f"UPDATE rules SET {', '.join(fields)} WHERE id = ?",
                    values,
                )
                return cur.rowcount > 0
        finally:
            conn.close()

    def delete_rule(self, rule_id: int) -> bool:
        """删除规则。历史记录不受影响（外键 ON DELETE SET NULL）。"""
        conn = self._conn()
        try:
            with conn:
                cur = conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
                return cur.rowcount > 0
        finally:
            conn.close()

    # ---- 执行历史（供 core/history_service 调用） -----------------------

    def add_history(
        self,
        task_id: str,
        rule_id: int | None,
        rule_name: str | None,
        started_at: datetime | str | None,
        finished_at: datetime | str | None,
        total: int,
        success_count: int,
        failed_count: int,
        log: str,
    ) -> int:
        """写入一条执行历史，返回 history 表主键 id。"""
        conn = self._conn()
        try:
            with conn:
                cur = conn.execute(
                    "INSERT INTO history"
                    " (task_id, rule_id, rule_name, started_at, finished_at,"
                    "  total, success_count, failed_count, log)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        task_id,
                        rule_id,
                        rule_name,
                        _iso(started_at),
                        _iso(finished_at),
                        total,
                        success_count,
                        failed_count,
                        log,
                    ),
                )
                return int(cur.lastrowid)
        finally:
            conn.close()

    def add_history_items(self, history_id: int, items: list[dict]) -> None:
        """批量写入操作明细。每条 item 的键：
        source_path / destination_path / action / status / message
        """
        conn = self._conn()
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO history_item"
                    " (history_id, source_path, destination_path, action, status, message)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (
                            history_id,
                            item["source_path"],
                            item.get("destination_path"),
                            item["action"],
                            item["status"],
                            item.get("message", ""),
                        )
                        for item in items
                    ],
                )
        finally:
            conn.close()

    def get_history(
        self,
        limit: int = 50,
        offset: int = 0,
        rule_id: int | None = None,
    ) -> list[dict]:
        """最近的执行历史（不含 log 全文，明细看 get_history_detail）。

        Args:
            rule_id: 只查某条规则的历史（历史页按规则筛选时用）；None 查全部
        """
        sql = (
            "SELECT h.id, h.task_id, h.rule_id,"
            " COALESCE(h.rule_name, r.name) AS rule_name,"
            " h.started_at, h.finished_at, h.total,"
            " h.success_count, h.failed_count"
            " FROM history h LEFT JOIN rules r ON r.id = h.rule_id"
        )
        params: list[object] = []
        if rule_id is not None:
            sql += " WHERE h.rule_id = ?"
            params.append(rule_id)
        sql += " ORDER BY h.id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        conn = self._conn()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def find_history_by_task_id(self, task_id: str) -> int | None:
        """按执行任务的唯一标识查历史 id（幂等保存用）。"""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT id FROM history WHERE task_id = ?", (task_id,)
            ).fetchone()
            return int(row["id"]) if row else None
        finally:
            conn.close()

    def get_history_trend(self, days: int = 7) -> list[dict]:
        """按天汇总执行情况，供首页统计图表用。

        Returns:
            [{"date": "2026-12-08", "executions": 3,
              "success": 12, "failed": 1}, ...]
            按日期升序（画折线图直接可用），最多最近 days 天。
        """
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT strftime('%Y-%m-%d', started_at) AS date,"
                " COUNT(*) AS executions,"
                " COALESCE(SUM(success_count), 0) AS success,"
                " COALESCE(SUM(failed_count), 0) AS failed"
                " FROM history"
                " GROUP BY date ORDER BY date DESC LIMIT ?",
                (days,),
            ).fetchall()
        finally:
            conn.close()
        return [dict(row) for row in reversed(rows)]

    def get_history_detail(self, history_id: int) -> dict | None:
        """单条执行历史，含 log 全文。"""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT h.*, COALESCE(h.rule_name, r.name) AS rule_name"
                " FROM history h LEFT JOIN rules r ON r.id = h.rule_id"
                " WHERE h.id = ?",
                (history_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_history_items(self, history_id: int) -> list[dict]:
        """某次执行的全部操作明细，按写入顺序返回。"""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT id, source_path, destination_path, action, status, message"
                " FROM history_item WHERE history_id = ? ORDER BY id",
                (history_id,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def delete_history(self, history_id: int) -> bool:
        """删除一条执行历史，其操作明细一并删除（ON DELETE CASCADE）。"""
        conn = self._conn()
        try:
            with conn:
                cur = conn.execute("DELETE FROM history WHERE id = ?", (history_id,))
                return cur.rowcount > 0
        finally:
            conn.close()

    # ---- 重复文件扫描结果 ------------------------------------------------

    def replace_duplicates(
        self,
        groups: list[dict],
        detected_at: datetime | None = None,
    ) -> int:
        """整批替换上次扫描结果（重复扫描只保留最新一次）。

        groups 结构见 core/duplicate_detector.find_duplicates 的返回值。
        """
        when = _iso(detected_at) or datetime.now().isoformat(timespec="seconds")
        rows: list[tuple] = []
        for group in groups:
            sha256 = group["sha256"]
            size = group.get("size", 0)
            for file_info in group["files"]:
                rows.append(
                    (sha256, file_info["path"], file_info.get("size", size), when)
                )
        conn = self._conn()
        try:
            with conn:
                conn.execute("DELETE FROM duplicate")
                if rows:
                    conn.executemany(
                        "INSERT INTO duplicate (sha256, file_path, file_size, detected_at)"
                        " VALUES (?, ?, ?, ?)",
                        rows,
                    )
                return len(rows)
        finally:
            conn.close()

    def get_duplicates(self, min_files: int = 2) -> list[dict]:
        """读取最近一次扫描的重复组（组内文件数 >= min_files 才返回）。"""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT sha256, file_path, file_size FROM duplicate ORDER BY sha256"
            ).fetchall()
        finally:
            conn.close()

        grouped: dict[str, list[dict]] = {}
        for row in rows:
            grouped.setdefault(row["sha256"], []).append(
                {"path": row["file_path"], "size": row["file_size"]}
            )

        result: list[dict] = []
        for sha256, files in grouped.items():
            if len(files) < min_files:
                continue
            result.append({"sha256": sha256, "size": files[0]["size"], "files": files})
        return result

    # ---- 首页统计 -------------------------------------------------------

    def get_dashboard_stats(self) -> dict:
        """首页仪表盘数据：执行次数、累计成功/失败、最近执行时间、最近 5 条记录。"""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS execution_count,"
                " COALESCE(SUM(success_count), 0) AS total_success,"
                " COALESCE(SUM(failed_count), 0) AS total_failed,"
                " MAX(finished_at) AS last_execution"
                " FROM history"
            ).fetchone()
        finally:
            conn.close()
        return {
            "execution_count": row["execution_count"],
            "total_success": row["total_success"],
            "total_failed": row["total_failed"],
            "last_execution": row["last_execution"],
            "recent": self.get_history(limit=5),
        }


#: 全局共享实例：GUI 里直接 get_db() 拿到的就是它
_db: DbManager | None = None


def get_db() -> DbManager:
    """获取全局数据库实例（首次调用时自动建库建表）。"""
    global _db
    if _db is None:
        _db = DbManager()
        _db.init_db()
    return _db
