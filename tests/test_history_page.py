"""成员 D：历史记录页 GUI 冒烟测试。

使用 offscreen 平台，不弹真实窗口。未安装 PySide6 的环境自动跳过
（B 的界面开发环境有 PySide6，纯逻辑环境跑 pytest 也不会失败）。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from core.history_service import save_execution
from database.db_manager import DbManager
from examples.mock_data import mock_result
from gui.history import HistoryPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def page(qapp, tmp_path):
    db = DbManager(tmp_path / "test.db")
    db.init_db()
    save_execution(mock_result(), rule_id=None, rule_name="测试规则", db=db)
    return HistoryPage(tmp_path / "test.db")


def test_list_shows_history(page):
    """保存过的执行出现在列表里。"""
    assert page.table.rowCount() == 1
    assert page.table.item(0, 1).text() == "测试规则"
    assert page.table.item(0, 2).text() == "5"      # total
    assert page.table.item(0, 3).text() == "4"      # success
    assert page.table.item(0, 4).text() == "1"      # failed


def test_row_selection_loads_detail(page):
    """选中行后右侧加载日志和操作明细。"""
    page.table.selectRow(0)
    assert page._current_id is not None
    assert "[start]" in page.log_view.toPlainText()
    assert page.items_table.rowCount() == 5  # mock_result 有 5 条操作


def test_delete_selected_record(page):
    """删除后列表清空，空状态提示出现。"""
    page.table.selectRow(0)
    history_id = page._current_id
    assert page._delete_history_id(history_id) is True

    assert page.table.rowCount() == 0
    assert not page.empty_label.isHidden()


def test_filter_by_rule(qapp, tmp_path):
    """按规则筛选：只显示该规则的历史。"""
    db = DbManager(tmp_path / "t2.db")
    db.init_db()
    rule_a = db.create_rule("规则A", "rules: []")
    db.create_rule("规则B", "rules: []")
    save_execution(mock_result(), rule_id=rule_a, rule_name="规则A", db=db)

    page = HistoryPage(tmp_path / "t2.db")
    assert page.table.rowCount() == 1

    # 切到"规则B"（没有执行记录）→ 列表为空
    index_b = page.rule_filter.findText("规则B")
    assert index_b >= 0
    page.rule_filter.setCurrentIndex(index_b)
    assert page.table.rowCount() == 0
    assert not page.empty_label.isHidden()

    # 切回"全部规则"→ 恢复显示
    page.rule_filter.setCurrentIndex(0)
    assert page.table.rowCount() == 1


def test_empty_state(qapp, tmp_path):
    """空数据库：列表为空 + 空状态提示可见。"""
    db = DbManager(tmp_path / "t3.db")
    db.init_db()
    page = HistoryPage(tmp_path / "t3.db")
    assert page.table.rowCount() == 0
    assert not page.empty_label.isHidden()
