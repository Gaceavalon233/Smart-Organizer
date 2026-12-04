"""引擎层对外统一接口（成员 A 负责实现）。

设计原则：
    1. GUI 层只调用本文件的函数，不直接 import organize。
    2. 所有函数先定签名，函数体可以是 pass；B/C/D/E 照此并行开发。
    3. 文件操作一律「先模拟、后执行」，禁止静默改动磁盘。

作者：成员 A（引擎对接）
"""

from pathlib import Path

from core.models import ExecutionResult, FileInfo, PlannedAction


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
    """
    pass


def validate_rule(yaml_content: str) -> tuple[bool, str]:
    """校验 YAML 规则是否合法。

    供成员 C 的规则编辑器实时调用，底层对应 organize check 的逻辑。
    不写磁盘。

    Args:
        yaml_content: 规则 YAML 文本

    Returns:
        (是否合法, 错误信息)——合法时错误信息为空字符串
    """
    pass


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
    """
    pass


def execute_run(yaml_content: str) -> ExecutionResult:
    """正式执行整理（会改动磁盘，调用前必须先 simulate_run 并让用户确认）。

    供成员 E 的正式整理页调用。底层对应 organize 的 rule.execute(simulate=False)。

    Args:
        yaml_content: 规则 YAML 文本

    Returns:
        ExecutionResult，含成功/失败计数和完整日志，供成员 D 存历史
    """
    pass


def get_protected_dirs() -> list[str]:
    """自动检测需保护的目录（游戏库、已安装应用、系统目录）。

    供成员 D 的重复文件清理调用——清理不看规则，必须先拿这份名单排除。
    检测思路：注册表 Uninstall 键 + Steam libraryfolders.vdf + Epic manifests。

    Returns:
        目录路径字符串列表
    """
    pass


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
    pass
