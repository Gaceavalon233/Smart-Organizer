"""历史记录服务（成员 D）。

职责：
    1. 把 core.execute_run 返回的 ExecutionResult 拆成
       history（汇总）+ history_item（逐条明细）存进 SQLite；
    2. 提供历史页（成员 E）和首页仪表盘（成员 B）需要的查询接口；
    3. 只存正式执行结果——模拟预览请勿调用 save_execution。

接口（与团队方案文档的接口表完全一致，全部返回纯 dict）：
    save_execution(result, rule_id=None, rule_name="") -> int
    get_history(limit: int = 50, offset: int = 0, rule_id=None) -> list[dict]
    get_history_detail(history_id) -> dict | None
    get_operation_logs(history_id) -> list[dict]
    get_dashboard_stats() -> dict
    get_history_trend(days=7) -> list[dict]
    delete_history(history_id) -> bool

作者：成员 D（数据库 + 特色功能）
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime

from core.models import ExecutionResult
from database.db_manager import DbManager, get_db


def _iso(value: datetime | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    return str(value)


def _normalize(result: ExecutionResult | dict) -> dict:
    """把两种形式的执行结果统一成入库字段（与方案文档接口表完全一致）。

    收：
        1. 仓库的 ExecutionResult（core.execute_run 的返回值）；
        2. 方案文档约定的 dict：
           {
               "success": True,        # 可选
               "moved": 5,             # 成功移动数
               "copied": 0,            # 成功复制数
               "skipped": 1,           # 冲突跳过数
               "failed": 0,            # 失败数
               "actions": [            # 可选，操作明细（预览格式）
                   {"source": "...", "destination": "...",
                    "action": "move", "status": "success", "message": ""}
               ],
               "task_id": "...",       # 可选，缺省自动生成
               "started_at": ...,      # 可选，datetime 或 ISO 文本
               "finished_at": ...,     # 可选
               "log": "..."            # 可选
           }
    """
    if isinstance(result, ExecutionResult):
        return {
            "task_id": result.task_id,
            "started_at": result.started_at,
            "finished_at": result.finished_at,
            "total": result.total,
            "success_count": result.success_count,
            "failed_count": result.failed_count,
            "log": result.log or "",
            "items": [
                {
                    "source_path": str(action.source),
                    "destination_path": (
                        str(action.destination) if action.destination else None
                    ),
                    "action": action.action_type.value,
                    "status": action.status.value,
                    "message": action.message or "",
                }
                for action in result.actions
            ],
        }
    if not isinstance(result, dict):
        raise TypeError(
            f"result 必须是 ExecutionResult 或 dict，实际收到 {type(result).__name__}"
        )

    moved = int(result.get("moved", 0))
    copied = int(result.get("copied", 0))
    skipped = int(result.get("skipped", 0))
    failed = int(result.get("failed", 0))
    success_count = int(result.get("success_count", moved + copied))
    total = int(result.get("total", success_count + skipped + failed))

    items = []
    for item in result.get("actions") or []:
        items.append(
            {
                "source_path": str(item["source"]),
                "destination_path": (
                    str(item["destination"]) if item.get("destination") else None
                ),
                "action": str(item["action"]),
                "status": str(item["status"]),
                "message": str(item.get("message", "")),
            }
        )

    return {
        "task_id": str(result.get("task_id") or uuid.uuid4().hex[:12]),
        # 方案文档的 dict 格式没有时间字段：started_at 缺省取当前时间
        "started_at": result.get("started_at") or datetime.now(),
        "finished_at": result.get("finished_at"),
        "total": total,
        "success_count": success_count,
        "failed_count": failed,
        "log": str(result.get("log", "")),
        "items": items,
    }


def save_execution(
    result: ExecutionResult | dict,
    rule_id: int | None = None,
    rule_name: str = "",
    db: DbManager | None = None,
) -> int:
    """保存一次正式执行结果，返回 history 表主键 id。

    Args:
        result: 执行结果，两种形式都收（与方案文档接口表完全一致）：
            - 仓库的 ExecutionResult（core.execute_run 的返回值）；
            - 方案文档约定的 dict（moved / copied / skipped / failed /
              actions 等字段，见 _normalize 的说明）
        rule_id: 关联的规则 id——execute_run 不返回它，由调用方（E 的执行页）
            在执行时把当前规则 id 传进来；没有规则时传 None
        rule_name: 规则名快照。规则以后被删除时，历史页仍能显示当时用的
            是哪条规则
        db: 测试时可传入指向临时文件的 DbManager；正常调用不传

    注意：
        - 只保存正式执行结果，模拟预览不要调用本函数（对应团队约定
          「历史记录保存实际执行结果，模拟预览不要记成已经完成的操作」）；
        - actions 如实保存：status 为 PENDING 的条目也照存，正常执行
          结束的 actions 不应出现 PENDING；
        - 幂等：同一个 task_id 重复保存不会产生两条记录，直接返回
          已存在的 history_id（执行页重试时安全）。
    """
    data = _normalize(result)
    manager = db or get_db()
    try:
        history_id = manager.add_history(
            task_id=data["task_id"],
            rule_id=rule_id,
            rule_name=rule_name or None,
            started_at=_iso(data["started_at"]),
            finished_at=_iso(data["finished_at"]),
            total=data["total"],
            success_count=data["success_count"],
            failed_count=data["failed_count"],
            log=data["log"],
        )
    except sqlite3.IntegrityError:
        # task_id 撞 UNIQUE：说明这次执行已经存过了，返回已有记录
        existing = manager.find_history_by_task_id(data["task_id"])
        if existing is None:
            raise  # 其他约束错误，照常抛出
        return existing
    if data["items"]:
        manager.add_history_items(history_id, data["items"])
    return history_id


def get_history(
    limit: int = 50,
    offset: int = 0,
    rule_id: int | None = None,
    db: DbManager | None = None,
) -> list[dict]:
    """最近的执行历史，按时间倒序。

    每条含：id / task_id / rule_id / rule_name / started_at / finished_at
    / total / success_count / failed_count（不含 log 全文）。

    Args:
        limit: 最多返回条数
        offset: 分页偏移（历史页翻页用）
        rule_id: 只查某条规则的历史（历史页按规则筛选时用）
    """
    manager = db or get_db()
    return manager.get_history(limit=limit, offset=offset, rule_id=rule_id)


def get_history_detail(history_id: int, db: DbManager | None = None) -> dict | None:
    """单次执行的完整记录：汇总 + log 全文 + items 明细列表。"""
    manager = db or get_db()
    detail = manager.get_history_detail(history_id)
    if detail is None:
        return None
    detail["items"] = manager.get_history_items(history_id)
    return detail


def get_operation_logs(history_id: int, db: DbManager | None = None) -> list[dict]:
    """某次执行的文件操作明细（供历史详情页逐条展示）。"""
    manager = db or get_db()
    return manager.get_history_items(history_id)


def get_dashboard_stats(db: DbManager | None = None) -> dict:
    """首页统计数据：执行次数、累计成功/失败、最近执行时间、最近 5 条记录。"""
    manager = db or get_db()
    return manager.get_dashboard_stats()


def get_history_trend(days: int = 7, db: DbManager | None = None) -> list[dict]:
    """按天汇总执行情况，供首页统计图表（折线图）使用。

    Returns:
        [{"date": "2026-12-08", "executions": 3, "success": 12, "failed": 1}, ...]
        按日期升序，直接可画图。
    """
    manager = db or get_db()
    return manager.get_history_trend(days=days)


def delete_history(history_id: int, db: DbManager | None = None) -> bool:
    """删除一条执行历史（操作明细一并删除）。"""
    manager = db or get_db()
    return manager.delete_history(history_id)
