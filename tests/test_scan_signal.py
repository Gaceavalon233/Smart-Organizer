"""界面集成回归测试。

## 锁住的 bug

``gui/scan_page.py`` 里 ``scan_finished = Signal(list, str, str)`` 声明了三个参数，
但实现只写了 ``emit(files)``。PySide6 会抛::

    TypeError: scan_finished(QVariantList,QString,QString) needs 3 argument(s), 1 given!

后果：扫描完成后首页统计完全不刷新，扫描路径和扫描时间永远停在"尚未扫描"。

这个测试连接真实的槽（``Dashboard.update_stats``），验证三个参数都能送达、
并且界面上真的显示出了路径与时间——不是只看信号有没有发出。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from core.models import FileInfo


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _fake_files() -> list[FileInfo]:
    now = datetime(2026, 12, 14, 10, 0, 0)
    return [
        FileInfo(
            path=Path(r"D:\test\报告.pdf"),
            size=2048,
            extension=".pdf",
            modified=now,
            category="文档",
        ),
        FileInfo(
            path=Path(r"D:\test\照片.jpg"),
            size=4096,
            extension=".jpg",
            modified=now,
            category="图片",
        ),
    ]


def test_scan_finished_carries_three_arguments(qapp):
    """扫描完成必须一次发出 files / folder / scan_time 三个参数。"""
    from gui.scan_page import ScanPage

    page = ScanPage()
    page._scanning_folder = r"D:\test"

    received: list[tuple[int, str, str]] = []
    page.scan_finished.connect(
        lambda files, folder, scan_time: received.append(
            (len(files), folder, scan_time)
        )
    )

    # 修复前：这一行会抛 TypeError
    page._on_result(_fake_files())

    assert len(received) == 1, "扫描完成信号没有触发"
    count, folder, scan_time = received[0]
    assert count == 2
    assert folder == r"D:\test", "扫描路径没有随信号传出"
    assert scan_time, "扫描时间没有随信号传出"


def test_dashboard_shows_folder_and_time(qapp):
    """整条链路：扫描页 → Dashboard.update_stats → 界面文字。"""
    from gui.dashboard import Dashboard
    from gui.scan_page import ScanPage

    dashboard = Dashboard()
    page = ScanPage()
    page.scan_finished.connect(dashboard.update_stats)

    page._scanning_folder = r"D:\test"
    page._on_result(_fake_files())

    assert r"D:\test" in dashboard._scan_folder_label.text(), (
        "首页没有显示扫描路径"
    )
    assert "尚未扫描" not in dashboard._scan_time_label.text(), (
        "首页扫描时间仍是占位文字"
    )
    # 统计数字也要跟着更新
    assert dashboard._card_values["文件总数"].text() == "2"
