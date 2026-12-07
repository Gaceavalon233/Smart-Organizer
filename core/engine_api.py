"""引擎层对外统一接口（成员 A 负责实现）。

设计原则：
    1. GUI 层只调用本文件的函数，不直接 import organize。
    2. 接口签名已冻结，实现内部可改，签名不可改。
    3. 文件操作一律「先模拟、后执行」，禁止静默改动磁盘。

实现说明：
    organize 采用延迟导入（函数内部 import）。这样即使某个成员的环境
    还没装 organize-tool，纯界面开发和单元测试也不会因为导入 core 而崩掉。

作者：成员 A（引擎对接）
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path

from core.models import ActionStatus, ExecutionResult, FileInfo, PlannedAction
from core.output_recorder import EventRecorder
from core.protected_dirs import get_protected_dirs as _detect_protected_dirs
from core.rule_recommender import recommend_rules as _recommend_rules
from core.scanner import scan_folder as _scan_folder

_MISSING_DEPENDENCY_HINT = (
    "未安装 organize-tool。请执行：\n"
    "    pip install -r requirements.txt\n"
    "（若下载缓慢，追加：-i https://pypi.tuna.tsinghua.edu.cn/simple）"
)


def _load_config(yaml_content: str):
    """把 YAML 文本交给 organize 解析成 Config 对象。"""
    try:
        from organize import Config
    except ImportError as exc:  # pragma: no cover - 取决于环境
        raise RuntimeError(_MISSING_DEPENDENCY_HINT) from exc
    return Config.from_string(yaml_content)


def _run_engine(yaml_content: str, *, simulate: bool) -> EventRecorder:
    """执行一次引擎，返回收集到的事件。

    organize 的 Config.execute() 内部会 os.chdir 到工作目录，
    这里执行完必须还原，否则会把整个 GUI 进程的当前目录改掉，
    导致后续相对路径全部错位。
    """
    config = _load_config(yaml_content)
    recorder = EventRecorder()

    previous_cwd = Path.cwd()
    try:
        config.execute(simulate=simulate, output=recorder)
    finally:
        try:
            os.chdir(previous_cwd)
        except OSError:  # pragma: no cover - 原目录被删等极端情况
            pass

    return recorder


def scan_folder(
    folder: Path,
    recursive: bool = True,
    exclude_dirs: list[str] | None = None,
) -> list[FileInfo]:
    """扫描文件夹，返回文件信息列表（只读，不改动任何文件）。

    供成员 B 的文件浏览页调用。

    Args:
        folder: 要扫描的根目录
        recursive: 是否递归子文件夹
        exclude_dirs: 要排除的目录名列表（游戏/应用/系统目录保护名单）

    Returns:
        FileInfo 列表

    Raises:
        FileNotFoundError: 目录不存在
        NotADirectoryError: 传入的是文件
    """
    return _scan_folder(
        folder=folder,
        recursive=recursive,
        exclude_dirs=exclude_dirs,
    )


def validate_rule(yaml_content: str) -> tuple[bool, str]:
    """校验 YAML 规则是否合法。

    供成员 C 的规则编辑器实时调用，底层对应 organize check 的逻辑。
    不写磁盘。

    Args:
        yaml_content: 规则 YAML 文本

    Returns:
        (是否合法, 错误信息)——合法时错误信息为空字符串
    """
    if not yaml_content or not yaml_content.strip():
        return False, "规则内容为空"

    try:
        _load_config(yaml_content)
    except ImportError as exc:
        return False, str(exc)
    except Exception as exc:  # noqa: BLE001 - 校验函数必须吃掉所有异常
        return False, f"{type(exc).__name__}: {exc}"

    return True, ""


def simulate_run(
    yaml_content: str,
    simulate: bool = True,
) -> list[PlannedAction]:
    """模拟执行，返回操作计划清单（不改动磁盘）。

    供成员 E 的预览页调用。底层对应 organize 的 rule.execute(simulate=True)。

    Args:
        yaml_content: 规则 YAML 文本
        simulate: 保留参数，恒为 True（显式表达"这是模拟"）

    Returns:
        PlannedAction 列表，每条含源路径、目标路径、操作类型

    Raises:
        ValueError: 传入 simulate=False（模拟接口不允许真执行）
    """
    if simulate is not True:
        raise ValueError(
            "simulate_run 只做模拟；要真正执行请调用 execute_run()。"
        )

    recorder = _run_engine(yaml_content, simulate=True)
    return recorder.actions


def execute_run(yaml_content: str) -> ExecutionResult:
    """正式执行整理（会改动磁盘，调用前必须先 simulate_run 并让用户确认）。

    供成员 E 的正式整理页调用。底层对应 organize 的 rule.execute(simulate=False)。

    Args:
        yaml_content: 规则 YAML 文本

    Returns:
        ExecutionResult，含成功/失败计数和完整日志，供成员 D 存历史
    """
    started_at = datetime.now()
    recorder = _run_engine(yaml_content, simulate=False)
    finished_at = datetime.now()

    # 引擎按「文件」统计成败；这里把失败文件的动作标记出来，
    # 让结果页能直观看出哪几条没成功。
    error_paths = {str(p) for p in recorder.error_paths}
    actions: list[PlannedAction] = []
    for action in recorder.actions:
        if str(action.source) in error_paths:
            action.status = ActionStatus.FAILED
            action.message = action.message or "执行失败，详见日志"
        elif action.status is ActionStatus.PENDING:
            action.status = ActionStatus.SUCCESS
        actions.append(action)

    return ExecutionResult(
        task_id=uuid.uuid4().hex[:12],
        started_at=started_at,
        finished_at=finished_at,
        total=recorder.success_count + recorder.error_count,
        success_count=recorder.success_count,
        failed_count=recorder.error_count,
        actions=actions,
        log=recorder.log_text(),
    )


def get_protected_dirs() -> list[str]:
    """自动检测需保护的目录（游戏库、已安装应用、系统目录）。

    供成员 D 的重复文件清理调用——清理不看规则，必须先拿这份名单排除。
    检测思路：注册表 Uninstall 键 + Steam libraryfolders.vdf + Epic manifests。

    Returns:
        目录路径字符串列表
    """
    return _detect_protected_dirs()


def recommend_rules(
    files: list[Path],
    min_support: int = 3,
    max_rules: int = 5,
) -> list[dict]:
    """根据文件列表推荐候选规则（智能推荐功能）。

    供成员 C 的规则编辑器调用。返回 dict 而非自定义类型，是为了
    让 C 不必依赖 A 的新数据结构——dict 字段约定：
        name: str              规则名
        filter_config: dict    过滤器配置（organize 兼容）
        matched_files: list    命中的文件
        confidence: float      置信度 0~1
        reason: str            推荐理由文本

    Args:
        files: 扫描到的文件列表
        min_support: 至少几个文件命中才推荐
        max_rules: 最多返回几条规则

    Returns:
        候选规则 dict 列表
    """
    return _recommend_rules(
        files=files,
        min_support=min_support,
        max_rules=max_rules,
    )
