"""AI 推荐结果弹窗：列出候选规则，点「采用并编辑」把结果带回规则编辑器。

数据源是 ``core.ai_advisor.suggest_rules()`` 返回的 dict 列表，字段约定见
该模块 docstring。弹窗只负责展示和选择，不碰推荐算法本身。
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from gui.page_style import button, label

_PROVIDER_TAGS = {
    "local": "本地推荐 | Local",
    "openai": "大模型 | LLM",
    "mock": "示例 | Mock",
}


class SuggestDialog(QDialog):
    """展示候选规则的弹窗。

    用户点某条的「采用并编辑」时，``suggestionAccepted`` 带着该条 dict 发出，
    然后弹窗自动关闭。
    """

    suggestionAccepted = Signal(dict)

    def __init__(
        self,
        suggestions: list[dict[str, Any]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("AI 推荐 | AI Suggestions")
        self.setMinimumWidth(560)
        self.setMinimumHeight(360)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        title = label("推荐规则 | Suggested Rules", "title")
        layout.addWidget(title)

        fallback = next(
            (str(r.get("fallback_reason", "")) for r in suggestions if r.get("fallback_reason")),
            "",
        )
        if fallback:
            note = QLabel(
                "大模型不可用，已自动降级为本地推荐 | LLM unavailable, "
                f"using local suggestions: {fallback}"
            )
            note.setStyleSheet("color: #b45309; font-size: 12px; background: #fef6e4;"
                               " border: 1px solid #f3d9a4; border-radius: 6px; padding: 6px 10px;")
            note.setWordWrap(True)
            layout.addWidget(note)

        hint = label(
            "点「采用并编辑 | Use」后，筛选条件会自动填进编辑器，只需补一个执行动作。\n"
            "Click \"Use\" to fill the filters into the editor — you only add an action.",
            "subtitle",
        )
        layout.addWidget(hint)

        if not suggestions:
            empty = QLabel("没有可用的推荐。文件太少时先扫描更多文件试试。\n"
                           "No suggestions yet — scan more files first.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color: #8a93a5; padding: 30px 0;")
            layout.addWidget(empty)
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            container = QWidget()
            col = QVBoxLayout(container)
            col.setContentsMargins(0, 0, 6, 0)
            col.setSpacing(10)
            for item in suggestions:
                col.addWidget(self._make_row(item))
            col.addStretch()
            scroll.setWidget(container)
            layout.addWidget(scroll, 1)

        close_btn = button("关闭 | Close")
        close_btn.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(close_btn)
        layout.addLayout(row)

    # ---------------- 内部 ----------------
    def _make_row(self, item: dict[str, Any]) -> QWidget:
        card = QWidget()
        card.setObjectName("card")
        card.setStyleSheet(
            "#card { background: #ffffff; border: 1px solid #e5e9f2; border-radius: 8px; }"
        )
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)

        head = QHBoxLayout()
        name = QLabel(str(item.get("name", "")))
        name.setStyleSheet("font-size: 14px; font-weight: 600; color: #1f2733;")
        head.addWidget(name, 1)

        provider = str(item.get("provider", "local"))
        tag = QLabel(_PROVIDER_TAGS.get(provider, provider))
        tag.setStyleSheet(
            "color: #1d4ed8; background: #e8f1fd; border: 1px solid #bfdbfe;"
            " border-radius: 9px; padding: 1px 8px; font-size: 11px;"
        )
        head.addWidget(tag)
        lay.addLayout(head)

        count = int(item.get("matched_count", 0) or 0)
        confidence = float(item.get("confidence", 0) or 0)
        meta = QLabel(
            f"命中 {count} 个文件 · 置信度 {confidence:.0%}"
            f" | Hits {count} file(s) · Confidence {confidence:.0%}"
        )
        meta.setStyleSheet("color: #6b7280; font-size: 12px;")
        lay.addWidget(meta)

        reason = QLabel(str(item.get("reason", "")))
        reason.setWordWrap(True)
        reason.setStyleSheet("color: #4b5563; font-size: 12px;")
        lay.addWidget(reason)

        bottom = QHBoxLayout()
        bottom.addStretch()
        use_btn = button("采用并编辑 | Use", "primary")
        use_btn.clicked.connect(lambda _c=False, it=item: self._accept(it))
        bottom.addWidget(use_btn)
        lay.addLayout(bottom)

        return card

    def _accept(self, item: dict[str, Any]) -> None:
        self.suggestionAccepted.emit(item)
        self.accept()
