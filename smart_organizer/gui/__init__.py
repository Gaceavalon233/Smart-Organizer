"""GUI 层：规则编辑器、规则列表与装配好的规则面板。

本层只负责收集用户输入、生成 rule_data、展示校验与预览结果。
不直接调用 organize 引擎，由成员 A 的 engine_adapter 负责执行。
"""

from .rule_editor import RuleEditor
from .rule_list import RuleList
from .rule_panel import RulePanel

__all__ = ["RuleEditor", "RuleList", "RulePanel"]
