"""成员 E：整理预览页测试。

## 覆盖的三件事

1. **预览不许动磁盘**：``load_yaml`` 之后文件还在原处
2. **执行前必须预览**：没预览按钮就是禁用的；执行完按钮再次禁用
   （引擎层的 token 校验在 ``tests/test_engine_api.py`` 里另有测试）
3. **执行结果要回流**：搬文件成功 + 结果写进历史 + 抛出 ``execute_finished``

用 ``offscreen`` 平台，不弹真实窗口；没装 PySide6 时整个文件跳过。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QMessageBox


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def sandbox(tmp_path: Path) -> tuple[Path, Path]:
    """源目录 3 个文件（2 个命中关键字），目标目录 1 个同名文件制造冲突。"""
    inbox = tmp_path / "inbox"
    out = tmp_path / "out"
    inbox.mkdir()
    out.mkdir()
    for name in ("实验报告1.docx", "实验数据.xlsx", "普通文档.pdf"):
        (inbox / name).write_text("x", encoding="utf-8")
    (out / "实验报告1.docx").write_text("旧文件", encoding="utf-8")
    return inbox, out


def _rule_yaml(src: Path, dst: Path, keyword: str = "实验") -> str:
    return (
        "rules:\n"
        '  - name: "预览测试"\n'
        "    locations:\n"
        f'      - path: "{src.as_posix()}"\n'
        "        max_depth: 5\n"
        "    filters:\n"
        "      - name:\n"
        f"          contains: [{keyword}]\n"
        "    actions:\n"
        f'      - move: "{dst.as_posix()}"\n'
    )


def _wait_idle(page, qapp, timeout: float = 15.0) -> None:
    """等后台线程跑完（引擎调用在 QThread 里）。"""
    deadline = time.time() + timeout
    while page._worker is not None and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()
    assert page._worker is None, "后台任务超时未结束"


@pytest.fixture()
def page(qapp):
    from gui.preview_page import PreviewPage

    widget = PreviewPage()
    yield widget
    widget.close()


def test_initial_state_has_no_plan(page):
    """刚打开时没有规则：表格空、执行按钮禁用。"""
    assert page.table.rowCount() == 0
    assert page._execute_button.isEnabled() is False
    assert "尚未" in page._status_label.text()


def test_preview_does_not_touch_disk(page, qapp, sandbox):
    """预览只列计划，源目录必须一个文件都不少。"""
    inbox, out = sandbox
    before = sorted(p.name for p in inbox.iterdir())

    page.load_yaml(_rule_yaml(inbox, out), source_label="测试")
    _wait_idle(page, qapp)

    assert page.table.rowCount() == 2, "命中 2 个文件，表格应该有 2 行"
    assert sorted(p.name for p in inbox.iterdir()) == before, "预览动了磁盘！"
    assert page._execute_button.isEnabled() is True

    counts = page._classify_counts()
    assert counts["新增"] + counts["覆盖"] == 2
    assert page._summary_values["计划操作"].text() == "2"


def test_conflict_is_described_not_hidden(page, qapp, sandbox):
    """目标已有同名文件时，说明列要写清"冲突，自动改名"。"""
    inbox, out = sandbox

    page.load_yaml(_rule_yaml(inbox, out), source_label="测试")
    _wait_idle(page, qapp)

    notes = [
        page.table.item(row, 4).text()
        for row in range(page.table.rowCount())
    ]
    assert any("冲突" in note or "改名" in note for note in notes), (
        f"没有提示冲突改名，实际说明列：{notes}"
    )


def test_execute_moves_files_and_reports_result(
    page, qapp, sandbox, monkeypatch
):
    """确认后真的搬文件，结果回流：历史保存 + execute_finished 信号。"""
    inbox, out = sandbox

    page.load_yaml(_rule_yaml(inbox, out), source_label="测试")
    _wait_idle(page, qapp)

    # 弹窗自动化：确认执行
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )

    saved: list = []
    monkeypatch.setattr(
        "core.history_service.save_execution",
        lambda result, **kwargs: saved.append(result) or 1,
    )

    received: list = []
    page.execute_finished.connect(received.append)

    page._on_execute()
    _wait_idle(page, qapp)

    assert received, "执行完没有发出 execute_finished，历史页不会刷新"
    result = received[0]
    assert result.success_count == 2, f"应成功 2 项，实际 {result.success_count}"
    assert result.failed_count == 0

    assert (out / "实验数据.xlsx").exists(), "文件没有被移动"
    assert not (inbox / "实验数据.xlsx").exists(), "源文件还在，说明没真执行"

    assert saved and saved[0] is result, "执行结果没有交给历史服务"
    assert page._execute_button.isEnabled() is False, (
        "执行后按钮应禁用，想再执行必须重新预览"
    )


def test_cancel_dialog_keeps_files(page, qapp, sandbox, monkeypatch):
    """点「否」时一个文件都不能动。"""
    inbox, out = sandbox

    page.load_yaml(_rule_yaml(inbox, out), source_label="测试")
    _wait_idle(page, qapp)

    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.No),
    )

    before = sorted(p.name for p in inbox.iterdir())
    page._on_execute()
    qapp.processEvents()

    assert sorted(p.name for p in inbox.iterdir()) == before
    assert page._execute_button.isEnabled() is True, "取消后还能继续操作"


def test_rule_provider_loads_latest_rules(page, qapp, sandbox):
    """接上规则页后，「从规则管理加载」应取最新规则并自动预览。"""
    inbox, out = sandbox
    page.set_rule_provider(lambda: _rule_yaml(inbox, out), "规则管理")

    page._on_load_from_rules()
    _wait_idle(page, qapp)

    assert page.table.rowCount() == 2
    assert "规则管理" in page._source_label_widget.text()
