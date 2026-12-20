"""顶部流程步骤条：扫描 → 建规则 → 预览 → 历史。

页面是五个独立 tab，用户容易不知道下一步该干什么。步骤条固定显示在
内容区最上方：当前所在步骤高亮、已经完成的步骤打勾，点任意一步可以直接
跳到对应页面（主窗口连 ``stepClicked`` 切页）。

约定：``set_current_page`` 接收的是主窗口的页面索引（0..4），
首页（0）不属于流程步骤，不点亮任何一步。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class StepBar(QWidget):
    """四步流程条：1 扫描 → 2 建规则 → 3 预览 → 4 历史。"""

    #: 点击某一步时发出，参数是对应的页面索引
    stepClicked = Signal(int)

    #: (中文名, 英文名, 对应页面索引)
    STEPS: tuple[tuple[str, str, int], ...] = (
        ("扫描", "Scan", 1),
        ("建规则", "Rules", 2),
        ("预览", "Preview", 3),
        ("历史", "History", 4),
    )

    _STYLES = {
        "todo": (
            "QPushButton { background: transparent; color: #6b7280;"
            " border: 1px solid #e5e9f2; border-radius: 14px;"
            " padding: 4px 14px; font-size: 13px; }"
            " QPushButton:hover { background: #eef2f8; }"
        ),
        "current": (
            "QPushButton { background: #e8f1fd; color: #1d4ed8;"
            " border: 1px solid #bfdbfe; border-radius: 14px;"
            " padding: 4px 14px; font-size: 13px; font-weight: bold; }"
        ),
        "done": (
            "QPushButton { background: #ecfdf5; color: #13785e;"
            " border: 1px solid #bbf7d0; border-radius: 14px;"
            " padding: 4px 14px; font-size: 13px; }"
            " QPushButton:hover { background: #d9f7ea; }"
        ),
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("step_bar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#step_bar { background: #ffffff; border-bottom: 1px solid #e5e9f2; }")

        self._buttons: list[QPushButton] = []
        self._done: list[bool] = [False] * len(self.STEPS)
        self._current_page: int = -1

        row = QHBoxLayout(self)
        row.setContentsMargins(26, 9, 26, 9)
        row.setSpacing(6)

        caption = QLabel("流程 | Flow")
        caption.setStyleSheet("color: #9aa3b2; font-size: 12px; background: transparent;")
        row.addWidget(caption)
        row.addSpacing(8)

        for index, (_cn, _en, page) in enumerate(self.STEPS):
            btn = QPushButton()
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFlat(True)
            btn.clicked.connect(lambda checked=False, p=page: self.stepClicked.emit(p))
            row.addWidget(btn)
            self._buttons.append(btn)
            if index < len(self.STEPS) - 1:
                arrow = QLabel("›")
                arrow.setStyleSheet("color: #c0c7d3; font-size: 15px; background: transparent;")
                row.addWidget(arrow)

        row.addStretch()
        self._refresh()

    # ---------------- 对外 ----------------
    def set_current_page(self, page_index: int) -> None:
        """告诉步骤条当前停留在哪一页（传主窗口的页面索引）。"""
        self._current_page = page_index
        self._refresh()

    def set_done(self, step_index: int, done: bool = True) -> None:
        """标记第 step_index 步（0..3）是否已完成。"""
        if 0 <= step_index < len(self._done) and self._done[step_index] != done:
            self._done[step_index] = done
            self._refresh()

    def is_done(self, step_index: int) -> bool:
        return bool(0 <= step_index < len(self._done) and self._done[step_index])

    def step_pages(self) -> list[int]:
        return [page for _cn, _en, page in self.STEPS]

    # ---------------- 内部 ----------------
    def _refresh(self) -> None:
        for index, btn in enumerate(self._buttons):
            cn, en, page = self.STEPS[index]
            mark = "✓" if self._done[index] else str(index + 1)
            btn.setText(f"{mark}  {cn} | {en}")
            if page == self._current_page:
                state = "current"
            elif self._done[index]:
                state = "done"
            else:
                state = "todo"
            btn.setStyleSheet(self._STYLES[state])
