"""把 organize 引擎的事件流转换成结构化数据。

organize 在执行时通过一个 Output 协议对象广播四类事件：
    start(simulate, config_path, working_dir)  开始
    msg(res, msg, sender, level)               单条消息（动作都在这里报告）
    confirm(res, msg, default, sender)         需要用户确认
    end(success_count, error_count)            结束汇总

其中「移动/复制/删除」这些动作不返回结构化结果，只发一条人看的文本，
例如 move 动作发 `Move to D:\\out\\a.txt`。

本模块实现一个 Output 协议对象，把这些文本解析回
`PlannedAction`，这样预览页才能表格化展示，而不是塞给用户一堆日志。

作者：成员 A（引擎对接）
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.models import ActionStatus, ActionType, PlannedAction

_MOVE_PREFIX = "Move to "
_COPY_PREFIX = "Copy to "
_RENAME_PREFIX = "Renaming to "

#: organize 动作名 → 我们自己的操作类型
_ACTION_TYPE_MAP: dict[str, ActionType] = {
    "move": ActionType.MOVE,
    "copy": ActionType.COPY,
    "delete": ActionType.DELETE,
    "trash": ActionType.DELETE,   # 删除走回收站，对外统一表现为「删除」
    "rename": ActionType.MOVE,    # 改名视为同目录内的移动
}


def sender_label(sender: Any) -> str:
    """取出事件发送者的动作名，如 "move" / "copy" / "conflict"。

    organize 的 sender 可能是动作实例、过滤器实例或普通字符串，
    这里用鸭子类型判断，避免依赖它内部的私有模块。
    """
    if isinstance(sender, str):
        return sender
    for attr in ("action_config", "filter_config"):
        config = getattr(sender, attr, None)
        name = getattr(config, "name", None)
        if name:
            return str(name)
    return type(sender).__name__.lower()


class EventRecorder:
    """收集 organize 事件的 Output 实现（符合 organize 的 Output 协议）。

    Attributes:
        actions: 解析出的操作计划列表（预览页直接用）
        messages: 人可读的日志行（写入历史记录用）
        success_count / error_count: 引擎给出的汇总计数
    """

    def __init__(self) -> None:
        self.actions: list[PlannedAction] = []
        self.messages: list[str] = []
        self.error_paths: set[Path] = set()
        self.success_count: int = 0
        self.error_count: int = 0
        self.simulate: bool = True

    # ---- Output 协议要求的四个方法 -------------------------------------

    def start(
        self,
        simulate: bool,
        config_path: Path | None,
        working_dir: Path,
    ) -> None:
        self.simulate = simulate
        mode = "模拟" if simulate else "执行"
        self.messages.append(f"[start] {mode}模式，工作目录 {working_dir}")

    def msg(
        self,
        res: Any,
        msg: str,
        sender: Any,
        level: str = "info",
    ) -> None:
        label = sender_label(sender)
        path = getattr(res, "path", None)
        self._append_log(level, label, path, msg)

        if level == "error":
            if path is not None:
                # 记下出错的文件，execute_run 据此把对应动作标为失败
                self.error_paths.add(Path(path))
            return

        if label == "conflict":
            # 冲突事件只有文本，命中 "Skipped" 才算这条被跳过
            if "skipped" in msg.lower():
                self.actions.append(
                    PlannedAction(
                        action_type=ActionType.MOVE,
                        source=Path(path) if path else Path(),
                        destination=None,
                        status=ActionStatus.SKIPPED,
                        message=msg,
                    )
                )
            return

        if label == "echo" and path is not None:
            # 仅记录动作：不碰文件，但每命中一个文件会发一条消息，
            # 记成计划行让预览页能展示「哪些文件被命中」。
            self.actions.append(
                PlannedAction(
                    action_type=ActionType.ECHO,
                    source=Path(path),
                    destination=None,
                    status=ActionStatus.PENDING,
                    message=msg,
                )
            )
            return

        action_type = _ACTION_TYPE_MAP.get(label)
        if action_type is None or path is None:
            return  # shell / python 等动作不影响文件，忽略

        self.actions.append(
            PlannedAction(
                action_type=action_type,
                source=Path(path),
                destination=self._parse_destination(label, msg, Path(path)),
                status=ActionStatus.PENDING,
            )
        )

    def confirm(
        self,
        res: Any,
        msg: str,
        default: bool,
        sender: Any,
    ) -> bool:
        """GUI 已在预览页让用户确认过，这里一律放行。

        若将来要做「逐条确认」交互，把这里改成回调即可。
        """
        self.messages.append(f"[confirm] {msg}")
        return True

    def end(self, success_count: int, error_count: int) -> None:
        self.success_count = success_count
        self.error_count = error_count
        self.messages.append(
            f"[end] 成功 {success_count} 个，失败 {error_count} 个"
        )

    # ---- 内部工具 -------------------------------------------------------

    @staticmethod
    def _parse_destination(label: str, msg: str, source: Path) -> Path | None:
        """从消息文本里取出目标路径。"""
        if label == "move" and msg.startswith(_MOVE_PREFIX):
            return Path(msg[len(_MOVE_PREFIX):])
        if label == "copy" and msg.startswith(_COPY_PREFIX):
            return Path(msg[len(_COPY_PREFIX):])
        if label == "rename" and msg.startswith(_RENAME_PREFIX):
            # rename 只报新文件名，需要拼回原目录
            return source.parent / msg[len(_RENAME_PREFIX):]
        return None  # delete / trash 没有目标

    def _append_log(
        self,
        level: str,
        label: str,
        path: Path | None,
        msg: str,
    ) -> None:
        where = f" {path}" if path else ""
        self.messages.append(f"[{level}] {label}{where}: {msg}")

    # ---- 对外便捷方法 ---------------------------------------------------

    def log_text(self) -> str:
        """拼成一份纯文本日志，供成员 D 写入历史表。"""
        return "\n".join(self.messages)

    def errors(self) -> list[str]:
        return [m for m in self.messages if m.startswith("[error]")]
