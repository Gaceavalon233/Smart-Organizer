"""Smart-Organizer 核心包。

对外统一出口：其他成员从这里 import，不要直接 import organize。
"""

from core.engine_api import (
    execute_run,
    get_protected_dirs,
    recommend_rules,
    scan_folder,
    simulate_run,
    validate_rule,
)
from core.models import (
    ActionStatus,
    ActionType,
    ExecutionResult,
    FileInfo,
    PlannedAction,
)
from core.protected_dirs import detect_details
from core.rule_recommender import suggestion_to_yaml
from core.scanner import categorize, summarize

__all__ = [
    # 六个核心接口
    "scan_folder",
    "validate_rule",
    "simulate_run",
    "execute_run",
    "get_protected_dirs",
    "recommend_rules",
    # 数据结构
    "FileInfo",
    "PlannedAction",
    "ExecutionResult",
    "ActionType",
    "ActionStatus",
    # 便利函数（界面用，非核心接口）
    "summarize",
    "categorize",
    "detect_details",
    "suggestion_to_yaml",
]
