"""Mock 数据（供成员 B/C/E 在引擎未就绪时开发界面）。

背景：
    引擎虽然已经实现，但界面开发时反复扫真实目录很慢，也不方便
    构造边界情况（冲突、失败、超大文件）。这里提供一批**纯内存**的
    假数据，接口返回值的类型和真实实现完全一致，直接把 mock 换成
    真实调用即可，界面代码一行都不用改。

用法：
    from examples.mock_data import mock_files, mock_actions, mock_result

作者：成员 A（引擎对接）
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from core.models import (
    ActionStatus,
    ActionType,
    ExecutionResult,
    FileInfo,
    PlannedAction,
)

_RAW_FILES: list[tuple[str, int, str]] = [
    ("物理实验报告.docx", 48_512, "文档"),
    ("化学实验数据.xlsx", 126_980, "文档"),
    ("大学物理实验指导.pdf", 3_482_112, "文档"),
    ("实验1-电路分析数据.xlsx", 88_120, "文档"),
    ("实验报告-最终版.docx", 51_200, "文档"),
    ("课程设计说明书.pdf", 2_104_320, "文档"),
    ("微信截图_20261120.png", 842_100, "图片"),
    ("照片.jpg", 4_218_000, "图片"),
    ("团队合影.jpeg", 6_912_400, "图片"),
    ("演示视频.mp4", 188_420_000, "音视频"),
    ("课堂录音.mp3", 24_680_000, "音视频"),
    ("源码备份.zip", 12_480_000, "压缩包"),
    ("SmartOrganizer.zip", 9_260_000, "压缩包"),
    ("main.py", 2_048, "代码"),
    ("engine_api.py", 4_096, "代码"),
    ("setup.exe", 68_400_000, "程序"),
    ("readme.md", 1_024, "文档"),
    ("临时笔记.txt", 512, "文档"),
    ("讲座海报.png", 1_248_000, "图片"),
    ("实验数据备份.zip", 5_120_000, "压缩包"),
]

_BASE_DIR = Path(r"D:\课程资料")


def mock_files(folder: Path | None = None) -> list[FileInfo]:
    """生成一批 FileInfo，字段与 scan_folder() 的返回值完全一致。"""
    root = folder or _BASE_DIR
    now = datetime.now()
    result: list[FileInfo] = []
    for index, (name, size, category) in enumerate(_RAW_FILES):
        result.append(
            FileInfo(
                path=root / name,
                size=size,
                modified=now - timedelta(days=index, hours=index * 2),
                extension=Path(name).suffix.lower(),
                category=category,
            )
        )
    return result


def mock_actions() -> list[PlannedAction]:
    """生成一批预览用的 PlannedAction，包含成功、冲突跳过两种状态。"""
    destination = Path(r"D:\课程资料\实验文件")
    actions: list[PlannedAction] = []

    for index, name in enumerate(
        ["物理实验报告.docx", "化学实验数据.xlsx", "大学物理实验指导.pdf"]
    ):
        actions.append(
            PlannedAction(
                action_type=ActionType.MOVE,
                source=_BASE_DIR / name,
                destination=destination / name,
                status=ActionStatus.PENDING,
                message="待执行" if index == 0 else "",
            )
        )

    actions.append(
        PlannedAction(
            action_type=ActionType.MOVE,
            source=_BASE_DIR / "实验报告-最终版.docx",
            destination=None,
            status=ActionStatus.SKIPPED,
            message='目标已存在同名文件，冲突策略为 skip，已跳过',
        )
    )

    actions.append(
        PlannedAction(
            action_type=ActionType.DELETE,
            source=_BASE_DIR / "临时笔记.txt",
            destination=None,
            status=ActionStatus.PENDING,
            message="删除到回收站",
        )
    )

    return actions


def mock_result() -> ExecutionResult:
    """生成一次「执行完成」的结果，供结果页和历史页开发使用。"""
    started = datetime.now() - timedelta(seconds=12)
    actions = mock_actions()
    for action in actions:
        if action.status is ActionStatus.PENDING:
            action.status = ActionStatus.SUCCESS

    return ExecutionResult(
        task_id="mock0001abcd",
        started_at=started,
        finished_at=datetime.now(),
        total=5,
        success_count=4,
        failed_count=1,
        actions=actions,
        log=(
            "[start] 执行模式\n"
            "[info] move D:\\课程资料\\物理实验报告.docx: Move to ...\n"
            "[info] move D:\\课程资料\\化学实验数据.xlsx: Move to ...\n"
            "[warn] conflict D:\\课程资料\\实验报告-最终版.docx: Skipped.\n"
            "[end] 成功 4 个，失败 1 个"
        ),
    )


def mock_suggestions() -> list[dict]:
    """生成推荐卡片数据，字段与 recommend_rules() 的返回值一致。"""
    return [
        {
            "name": "按「实验」归类",
            "filter_config": {"name": {"contains": ["实验"], "case_sensitive": False}},
            "matched_files": [
                _BASE_DIR / "物理实验报告.docx",
                _BASE_DIR / "化学实验数据.xlsx",
                _BASE_DIR / "大学物理实验指导.pdf",
                _BASE_DIR / "实验1-电路分析数据.xlsx",
            ],
            "matched_count": 4,
            "confidence": 0.85,
            "reason": "检测到 4 个文件名包含「实验」，占全部文件的 20%",
            "source": "name",
        },
        {
            "name": "按 .docx 类型归类",
            "filter_config": {"extension": ["docx"]},
            "matched_files": [
                _BASE_DIR / "物理实验报告.docx",
                _BASE_DIR / "实验报告-最终版.docx",
            ],
            "matched_count": 2,
            "confidence": 0.48,
            "reason": "检测到 2 个 .docx 文件，占全部文件的 10%",
            "source": "extension",
        },
    ]
