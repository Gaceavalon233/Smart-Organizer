"""Smart Organizer 规则模块（成员 C 交付）。

职责边界：
- 本包只负责"规则编辑 / 规则列表 / rule_data ↔ YAML 转换 / YAML 校验"；
- 文件整理的执行由成员 A 的 engine_adapter 调用 organize.Config.execute() 完成；
- 成员 B 只需把 :class:`RulePanel` 放进主窗口。

engine 的定位顺序：已安装的 organize 包 -> 环境变量 ``ORGANIZE_REPO`` 指向的
仓库根目录 -> 本包各级父目录下的 ``organize/`` 仓库根目录。换机器时不需要改代码。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any


def _ensure_engine_importable() -> None:
    """让 organize 引擎在任何工作目录下都能导入。"""
    try:
        from organize import Config  # noqa: F401

        return
    except (ImportError, AttributeError):
        pass

    # 工作区根目录里的 `organize/` 仓库会被 Python 当成 namespace package，
    # 一旦缓存就没有 Config；必须先清掉，否则改 sys.path 也不生效。
    cached = sys.modules.get("organize")
    if cached is not None and not hasattr(cached, "Config"):
        del sys.modules["organize"]

    candidates: list[Path] = []
    env_repo = os.environ.get("ORGANIZE_REPO")
    if env_repo:
        candidates.append(Path(env_repo))
    candidates.append(Path.cwd() / "organize")
    here = Path(__file__).resolve()
    candidates.extend(parent / "organize" for parent in here.parents[:5])

    for candidate in candidates:
        if (candidate / "organize" / "__init__.py").is_file():
            sys.path.insert(0, str(candidate))
            return


_ensure_engine_importable()

from .core.rule_manager import (  # noqa: E402
    ACTION_LABELS,
    CONFLICT_MODES,
    FILTER_LABELS,
    FILTER_MODES,
    ExecutionOptions,
    execution_options,
    rule_data_to_dict,
    rule_data_to_yaml,
    rule_to_dict,
    split_execution_options,
    yaml_to_rule_data,
)
from .core.rule_validator import (  # noqa: E402
    ValidationResult,
    validate_rule_data,
    validate_yaml,
)

__all__ = [
    "RuleEditor",
    "RuleList",
    "RulePanel",
    "ExecutionOptions",
    "ValidationResult",
    "ACTION_LABELS",
    "CONFLICT_MODES",
    "FILTER_LABELS",
    "FILTER_MODES",
    "execution_options",
    "rule_data_to_dict",
    "rule_data_to_yaml",
    "rule_to_dict",
    "split_execution_options",
    "validate_rule_data",
    "validate_yaml",
    "yaml_to_rule_data",
]


def __getattr__(name: str) -> Any:
    """GUI 依赖 PySide6，按需导入，core 使用者无需安装 GUI 依赖。"""
    if name in {"RuleEditor", "RuleList", "RulePanel"}:
        from .gui.rule_editor import RuleEditor
        from .gui.rule_list import RuleList
        from .gui.rule_panel import RulePanel

        return {
            "RuleEditor": RuleEditor,
            "RuleList": RuleList,
            "RulePanel": RulePanel,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
