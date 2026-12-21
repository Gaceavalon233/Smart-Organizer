"""统一数据结构定义。

所有模块之间传递的数据都在这里定义，避免各成员各自定义 dict 字段导致对不上。
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path


class ActionType(str, Enum):
    """文件操作类型。"""
    MOVE = "move"        # 移动
    COPY = "copy"        # 复制
    DELETE = "delete"    # 删除（走回收站）
    ECHO = "echo"        # 仅记录（不改动文件，只为在预览里看到命中）


class ActionStatus(str, Enum):
    """单个操作的状态。"""
    PENDING = "pending"    # 预览阶段：待执行
    SUCCESS = "success"    # 执行成功
    FAILED = "failed"      # 执行失败
    SKIPPED = "skipped"    # 冲突跳过


@dataclass
class FileInfo:
    """文件扫描结果中的单个文件信息。

    由成员 B 的扫描模块产出，GUI 展示用。
    """
    path: Path                    # 文件完整路径
    size: int                     # 字节大小
    modified: datetime            # 最后修改时间
    extension: str                # 扩展名（含点，如 ".pdf"）
    category: str = "其他"        # 分类（图片/文档/视频/...）


@dataclass
class PlannedAction:
    """模拟预览中的一条操作计划。

    由 simulate_run 产出，成员 E 的预览页直接展示这个列表。
    """
    action_type: ActionType
    source: Path                  # 源路径
    destination: Path | None      # 目标路径（DELETE 时为 None）
    status: ActionStatus = ActionStatus.PENDING
    message: str = ""             # 冲突/失败原因说明


@dataclass
class ExecutionResult:
    """正式执行的结果汇总。

    由 execute_run 产出，成员 D 存历史、成员 E 展示结果页用。
    """
    task_id: str = ""                          # 任务唯一标识
    started_at: datetime = field(default_factory=datetime.now)
    finished_at: datetime | None = None
    total: int = 0                             # 总操作数
    success_count: int = 0                     # 成功数
    failed_count: int = 0                      # 失败数
    actions: list[PlannedAction] = field(default_factory=list)
    log: str = ""                              # 完整日志文本，存历史表
