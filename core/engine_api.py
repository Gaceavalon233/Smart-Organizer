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

import hashlib
import os
import threading
import time
import uuid
from collections.abc import Iterable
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

# ---------------------------------------------------------------------------
# 「先模拟后执行」的强制约束
# ---------------------------------------------------------------------------
# simulate_run() 结束时把 YAML 指纹记进 _PREVIEWED，execute_run() 只放行
# 记录过的指纹。要绕过必须显式写 force=True，代码里看得见，评审也说得清。
# ---------------------------------------------------------------------------

#: 预览有效期（秒）。超时要求重新预览——规则文件可能已被改过。
PREVIEW_TTL_SECONDS = 30 * 60

#: YAML 指纹 -> 登记时间
_PREVIEWED: dict[str, float] = {}
_PREVIEW_LOCK = threading.Lock()


def preview_token(yaml_content: str) -> str:
    """返回 YAML 内容的预览指纹（sha256 前 16 位）。

    成员 E 的预览页可以把它一路带到执行页；:func:`execute_run` 会校验指纹
    与当前 YAML 是否一致——不一致说明用户在预览之后改过规则。
    """
    normalized = yaml_content.strip().encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()[:16]


def _remember_preview(yaml_content: str) -> None:
    with _PREVIEW_LOCK:
        _PREVIEWED[preview_token(yaml_content)] = time.time()


def _consume_preview(yaml_content: str) -> None:
    """执行后作废这条预览记录：同一份规则要再执行，必须重新预览。"""
    with _PREVIEW_LOCK:
        _PREVIEWED.pop(preview_token(yaml_content), None)


def _is_previewed(yaml_content: str) -> bool:
    token = preview_token(yaml_content)
    with _PREVIEW_LOCK:
        stamp = _PREVIEWED.get(token)
        if stamp is None:
            return False
        if time.time() - stamp > PREVIEW_TTL_SECONDS:
            # 过期就清掉，避免内存里攒一堆失效指纹
            _PREVIEWED.pop(token, None)
            return False
        return True


def clear_preview_cache() -> None:
    """清空所有预览记录（测试用）。"""
    with _PREVIEW_LOCK:
        _PREVIEWED.clear()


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
    # 登记这次预览：execute_run 只放行登记过的 YAML（见 preview_token 一节）
    _remember_preview(yaml_content)
    return recorder.actions


def execute_run(
    yaml_content: str,
    *,
    token: str | None = None,
    force: bool = False,
) -> ExecutionResult:
    """正式执行整理（会改动磁盘）。

    受「先模拟后执行」约束：**必须先调用过 simulate_run() 预览同一份 YAML**，
    否则抛 :class:`PermissionError`。执行结束后预览记录立即作废，
    想再执行一次需要重新预览。

    供成员 E 的正式整理页调用。底层对应 organize 的 rule.execute(simulate=False)。

    Args:
        yaml_content: 规则 YAML 文本
        token: 可选。预览页拿到的 :func:`preview_token` 值；传了就额外校验
            一致性，防止界面把预览过的 A 规则换成 B 规则执行
        force: 显式跳过预览校验。仅供脚本 / 测试使用，GUI 不要传

    Returns:
        ExecutionResult，含成功/失败计数和完整日志，供成员 D 存历史

    Raises:
        PermissionError: 没有预览过，或 token 与 YAML 不匹配
    """
    if not force:
        expected = preview_token(yaml_content)
        if token is not None and token != expected:
            raise PermissionError(
                "token 与当前规则不一致：预览之后 YAML 被改过，请重新预览。"
            )
        if not _is_previewed(yaml_content):
            raise PermissionError(
                "拒绝执行：这份规则没有先调用 simulate_run() 预览。"
                "「先模拟后执行」是安全约束；确需跳过请显式传 force=True。"
            )

    started_at = datetime.now()
    try:
        recorder = _run_engine(yaml_content, simulate=False)
    finally:
        # 无论成败都作废预览：磁盘状态可能已变，再执行必须重新预览
        _consume_preview(yaml_content)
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
    files: Iterable[Path | str | FileInfo],
    min_support: int = 3,
    max_rules: int = 5,
) -> list[dict]:
    """根据文件列表推荐候选规则（智能推荐功能）。

    供成员 C 的规则编辑器调用。返回 dict 而非自定义类型，是为了
    让 C 不必依赖 A 的新数据结构——dict 字段约定：
        name: str              规则名
        filter_config: dict    过滤器配置（organize 兼容）
        matched_files: list    命中的文件
        matched_count: int     命中数量
        confidence: float      置信度 0~1
        reason: str            推荐理由文本
        source: str            name / extension

    ``files`` 可以直接传扫描接口返回的 ``list[FileInfo]``，也可以传
    ``list[Path]`` 或路径字符串——内部会统一归一化，不用手动转换。

    Args:
        files: 扫描到的文件列表（FileInfo / Path / str 均可）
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
