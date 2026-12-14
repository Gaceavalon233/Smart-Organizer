"""Smart-Organizer 核心包。

对外统一出口：其他成员从这里 import，不要直接 import organize。
"""

from core.ai_advisor import (
    AIConfig,
    AIUnavailableError,
    BaseAdvisor,
    LocalAdvisor,
    MockAdvisor,
    OpenAIAdvisor,
    build_advisor,
    load_ai_config,
    suggest_rules,
)
from core.engine_api import (
    clear_preview_cache,
    execute_run,
    get_protected_dirs,
    preview_token,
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
    # 「先模拟后执行」的校验工具
    "preview_token",
    "clear_preview_cache",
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
    # AI 规则推荐（可插拔，预留大模型接入）
    "suggest_rules",
    "build_advisor",
    "load_ai_config",
    "AIConfig",
    "BaseAdvisor",
    "LocalAdvisor",
    "MockAdvisor",
    "OpenAIAdvisor",
    "AIUnavailableError",
]
