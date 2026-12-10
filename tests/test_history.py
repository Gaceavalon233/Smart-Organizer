"""成员 D：history_service + db_manager 测试。

覆盖团队验收清单里的「历史记录：保存执行情况」「删除规则不删历史」
以及首页统计数据接口。
"""

from datetime import datetime, timedelta

import pytest

from core.history_service import (
    delete_history,
    get_dashboard_stats,
    get_history,
    get_history_detail,
    get_history_trend,
    get_operation_logs,
    save_execution,
)
from core.models import ExecutionResult
from database.db_manager import DbManager
from examples.mock_data import mock_result


def make_result(task_id: str, started_at: datetime) -> ExecutionResult:
    """造一条简单的执行结果（actions 为空也合法）。"""
    return ExecutionResult(
        task_id=task_id,
        started_at=started_at,
        finished_at=started_at + timedelta(seconds=5),
        total=3,
        success_count=2,
        failed_count=1,
        actions=[],
        log="",
    )


@pytest.fixture()
def db(tmp_path):
    manager = DbManager(tmp_path / "test.db")
    manager.init_db()
    return manager


def test_save_and_query_history(db):
    """保存一次执行 → 汇总、明细、操作日志都能查回来。"""
    history_id = save_execution(mock_result(), db=db)
    assert history_id > 0

    rows = get_history(db=db)
    assert len(rows) == 1
    row = rows[0]
    assert row["task_id"] == "mock0001abcd"
    assert row["total"] == 5
    assert row["success_count"] == 4
    assert row["failed_count"] == 1

    detail = get_history_detail(history_id, db=db)
    assert detail is not None
    assert len(detail["items"]) == 5
    assert detail["log"].startswith("[start]")

    logs = get_operation_logs(history_id, db=db)
    assert len(logs) == 5
    actions = {item["action"] for item in logs}
    assert actions >= {"move", "delete"}
    statuses = {item["status"] for item in logs}
    assert statuses >= {"success", "skipped"}


def test_save_execution_accepts_plain_dict(db):
    """方案文档接口表里的 dict 格式（moved/copied/skipped/failed）也能直接入库。"""
    history_id = save_execution(
        {
            "success": True,
            "moved": 2,
            "copied": 0,
            "skipped": 1,
            "failed": 1,
            "actions": [
                {
                    "source": "D:/Downloads/a.pdf",
                    "destination": "D:/Documents/PDF/a.pdf",
                    "action": "move",
                    "status": "success",
                },
                {
                    "source": "D:/Downloads/b.pdf",
                    "destination": None,
                    "action": "delete",
                    "status": "failed",
                    "message": "文件被占用",
                },
            ],
        },
        rule_name="dict 格式测试",
        db=db,
    )

    detail = get_history_detail(history_id, db=db)
    assert detail is not None
    assert detail["task_id"]  # 缺省 task_id 自动生成
    assert detail["success_count"] == 2   # moved + copied
    assert detail["failed_count"] == 1
    assert detail["total"] == 4           # 成功 2 + 跳过 1 + 失败 1
    assert detail["rule_name"] == "dict 格式测试"

    items = detail["items"]
    assert len(items) == 2
    assert items[0]["action"] == "move"
    assert items[0]["destination_path"] == "D:/Documents/PDF/a.pdf"
    assert items[1]["destination_path"] is None  # 删除操作无目标路径
    assert items[1]["message"] == "文件被占用"


def test_save_execution_rejects_bad_type(db):
    with pytest.raises(TypeError, match="ExecutionResult 或 dict"):
        save_execution("不是结果", db=db)  # type: ignore[arg-type]


def test_rule_crud(db):
    """规则持久化：增查改删（供成员 C 的规则管理器使用）。"""
    rule_id = db.create_rule("整理 PDF", "rules:\n  - name: pdf")
    assert rule_id > 0

    rules = db.get_rules()
    assert len(rules) == 1
    assert rules[0]["name"] == "整理 PDF"
    assert rules[0]["enabled"] == 1

    assert db.update_rule(rule_id, enabled=False) is True
    assert db.get_rule(rule_id)["enabled"] == 0

    assert db.get_rules(enabled_only=True) == []
    assert db.delete_rule(rule_id) is True
    assert db.get_rule(rule_id) is None


def test_history_survives_rule_deletion(db):
    """删除规则不连带删除历史；规则名快照仍然可显示。"""
    rule_id = db.create_rule("整理 PDF", "rules: []")
    history_id = save_execution(
        mock_result(), rule_id=rule_id, rule_name="整理 PDF", db=db
    )

    db.delete_rule(rule_id)

    detail = get_history_detail(history_id, db=db)
    assert detail is not None
    assert detail["rule_id"] is None          # 外键已置 NULL
    assert detail["rule_name"] == "整理 PDF"  # 快照还在


def test_delete_history_cascades_items(db):
    """删除历史时操作明细一并删除。"""
    history_id = save_execution(mock_result(), db=db)
    assert delete_history(history_id, db=db) is True

    assert get_history(db=db) == []
    assert get_operation_logs(history_id, db=db) == []
    assert delete_history(history_id, db=db) is False  # 再删一次返回 False


def test_dashboard_stats(db):
    """首页统计：执行次数、累计成功/失败、最近记录。"""
    save_execution(mock_result(), db=db)

    stats = get_dashboard_stats(db=db)
    assert stats["execution_count"] == 1
    assert stats["total_success"] == 4
    assert stats["total_failed"] == 1
    assert stats["last_execution"] is not None
    assert len(stats["recent"]) == 1


def test_save_execution_is_idempotent(db):
    """同一个 task_id 重复保存不会产生两条记录（执行页重试安全）。"""
    first = save_execution(mock_result(), db=db)
    second = save_execution(mock_result(), db=db)

    assert first == second
    assert len(get_history(db=db)) == 1


def test_history_filter_by_rule(db):
    """历史页按规则筛选。"""
    rule_a = db.create_rule("规则A", "rules: []")
    rule_b = db.create_rule("规则B", "rules: []")

    save_execution(
        make_result("task-a", datetime(2026, 12, 8, 10, 0)), rule_id=rule_a, db=db
    )
    save_execution(
        make_result("task-b", datetime(2026, 12, 8, 11, 0)), rule_id=rule_b, db=db
    )

    only_a = get_history(rule_id=rule_a, db=db)
    assert len(only_a) == 1
    assert only_a[0]["rule_name"] == "规则A"
    assert only_a[0]["task_id"] == "task-a"

    assert len(get_history(db=db)) == 2


def test_history_trend(db):
    """统计图表数据：按天汇总、升序返回。"""
    save_execution(
        make_result("task-1", datetime(2026, 12, 1, 10, 0)), db=db
    )
    save_execution(
        make_result("task-2", datetime(2026, 12, 3, 10, 0)), db=db
    )
    save_execution(
        make_result("task-3", datetime(2026, 12, 3, 11, 0)), db=db
    )

    trend = get_history_trend(days=7, db=db)
    assert len(trend) == 2  # 两天有执行
    assert trend[0]["date"] == "2026-12-01"
    assert trend[0]["executions"] == 1
    assert trend[1]["date"] == "2026-12-03"
    assert trend[1]["executions"] == 2
    assert trend[1]["success"] == 4  # 2 次 × 每次成功 2
