"""规则智能推荐（供成员 C 的规则编辑器调用）。

为什么不用大模型：
    课程项目调外部 API 需要密钥、要联网、响应慢、结果不可复现，
    答辩被追问「模型为什么推荐这条」时说不清楚。
    本模块用可解释的统计方法：统计文件名的公共片段和扩展名分布，
    支持度越高越可能是用户真正想按它归类的维度。

算法流程：
    1. 清洗文件名 —— 去掉副本标记、序号、括号内容
    2. 切分特征 —— 按分隔符切词，中文再生成 2~4 字滑窗片段
    3. 统计支持度 —— 统计每个特征出现在多少个文件里
    4. 去冗余 —— 长片段已覆盖的短片段直接丢掉（有「实验报告」就不再推「实验」）
    5. 打分排序 —— 置信度 = 命中比例 × 片段长度权重

扩展方式：
    若将来要接大模型，新增一个 LLMRecommender 实现同样的函数签名，
    在调用处换一行即可，GUI 层无需改动。

作者：成员 A（引擎对接）
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.models import FileInfo

#: 无意义的通用词，出现频率高但没有归类价值
_STOPWORDS: frozenset[str] = frozenset(
    {
        "copy", "new", "final", "temp", "tmp", "test", "untitled",
        "document", "file", "image", "img", "screenshot", "download",
        "新建", "副本", "未命名", "无标题", "文档", "文件", "图片",
        "截图", "下载", "备份", "临时", "测试", "最终", "修改", "版本",
    }
)

#: 分隔符：空格 下划线 连字符 点 括号 顿号 等
_SEP_RE = re.compile(r"[\s_\-\.·,，、()（）\[\]【】{}《》〈〉+&~#@!！?？]+")

#: 结尾的序号，「实验报告1」「实验报告 2」→「实验报告」
_TRAILING_INDEX_RE = re.compile(r"[\s_\-]*[0-9]+$")

#: Windows 复制文件时自动加的标记
_COPY_MARK_RE = re.compile(r"[\s_\-]*[-—]?\s*(副本|copy|拷贝)(\s*\(\d+\))?$", re.IGNORECASE)

_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

#: 中文片段的长度。只取 2 字和 4 字：
#: 中文词以二字词为主，四字多为固定搭配；三字片段绝大多数是
#: 「物理实验报告」切成「物理实」这类无意义截断，直接不生成。
_NGRAM_SIZES = (2, 4)


def _strip_noise(stem: str) -> str:
    """去掉文件名里与内容无关的部分。"""
    text = stem
    text = _COPY_MARK_RE.sub("", text)
    text = _TRAILING_INDEX_RE.sub("", text)
    return text.strip()


def _ngrams(run: str) -> set[str]:
    """对一段连续中文生成 2 字与 4 字滑窗片段。"""
    grams: set[str] = set()
    length = len(run)
    for size in _NGRAM_SIZES:
        if size > length:
            continue
        for start in range(length - size + 1):
            grams.add(run[start : start + size])
    return grams


def _tokens_for(stem: str) -> set[str]:
    """把一个文件名拆成候选特征集合。"""
    tokens: set[str] = set()
    cleaned = _strip_noise(stem)

    for part in _SEP_RE.split(cleaned):
        part = part.strip()
        if not part:
            continue
        part = _TRAILING_INDEX_RE.sub("", part).strip()
        if not part:
            continue

        if _CJK_RE.search(part):
            for run in _CJK_RUN_RE.findall(part):
                tokens.update(_ngrams(run))
            continue

        lowered = part.lower()
        if len(lowered) >= 3 and lowered.isdigit() is False and lowered not in _STOPWORDS:
            tokens.add(lowered)

    return tokens


def _length_weight(token: str) -> float:
    """片段越长越具体，权重越高（2 字 0.85，4 字及以上 1.0）。"""
    return min(1.0, 0.70 + 0.075 * len(token))


def _drop_covered_fragments(
    candidates: list[tuple[str, set[Path]]],
) -> list[tuple[str, set[Path]]]:
    """剔除「命中文件完全相同」的短碎片。

    如果「物理」和「物理实验」命中的是同一批文件，说明「物理」没有
    提供额外信息，只是长片段的一部分，直接丢掉。
    命中范围不同的（比如「实验」命中 4 个、「物理实验」只命中 2 个）
    则保留——它代表不同粒度的归类方式。
    """
    kept: list[tuple[str, set[Path]]] = []
    for token, matched in candidates:
        covered = any(
            token != other and token in other and other_matched == matched
            for other, other_matched in candidates
        )
        if not covered:
            kept.append((token, matched))
    return kept


def _select_distinct(candidates: list[tuple[str, set[Path]]]) -> list[tuple[str, set[Path]]]:
    """贪心去冗余：被已选片段包含的、或包含已选片段的，都跳过。

    例如已选「实验报告」后，不再推荐「实验」「报告」「实验报」，
    避免界面上出现一堆高度重叠的选项。
    """
    ordered = sorted(
        candidates,
        key=lambda item: (len(item[1]), len(item[0])),
        reverse=True,
    )
    selected: list[tuple[str, set[Path]]] = []
    for token, matched in ordered:
        if any(token in existing or existing in token for existing, _ in selected):
            continue
        selected.append((token, matched))
    return selected


def _as_path(item: object) -> Path:
    """把 Path / str / FileInfo 统一转成 Path。

    扫描页产出的是 ``list[FileInfo]``，而本函数历史上只吃路径。
    成员 C 直接把扫描结果丢进来会踩
    ``TypeError: argument should be a str or os.PathLike object``，
    所以这里做一层兼容：``FileInfo`` 有 ``.path`` 属性，Path 本身没有。

    Args:
        item: Path、字符串路径，或任何带 ``.path`` 属性的对象（FileInfo）

    Returns:
        归一化后的 Path
    """
    candidate = getattr(item, "path", item)
    return candidate if isinstance(candidate, Path) else Path(candidate)


def recommend_rules(
    files: Iterable["Path | str | FileInfo"],
    min_support: int = 3,
    max_rules: int = 5,
) -> list[dict]:
    """根据文件列表推荐候选整理规则。

    Args:
        files: 文件列表。可以直接传扫描接口拿到的 ``list[FileInfo]``，
            也可以传 ``list[Path]`` / 路径字符串
        min_support: 至少命中多少个文件才推荐
        max_rules: 最多返回几条

    Returns:
        dict 列表，每项字段：
            name: str            规则名，如「按「实验」归类」
            filter_config: dict  可直接并入 organize YAML 的过滤器配置
            matched_files: list  命中的文件（Path 列表）
            matched_count: int   命中数量
            confidence: float    置信度 0~1
            reason: str            推荐理由（中文，直接展示给用户）
            source: str          "name" 或 "extension"
    """
    paths = [_as_path(item) for item in files]
    total = len(paths)
    if total == 0:
        return []

    # 小样本时放宽门槛，否则两三个文件永远推不出来
    effective_min = max(2, min(min_support, total))

    name_hits: dict[str, set[Path]] = {}
    ext_hits: dict[str, set[Path]] = {}

    for path in paths:
        for token in _tokens_for(path.stem):
            name_hits.setdefault(token, set()).add(path)
        suffix = path.suffix.lower()
        if suffix:
            ext_hits.setdefault(suffix, set()).add(path)

    suggestions: list[dict] = []

    # ---- 名称关键字候选 ----
    name_candidates = [
        (token, matched)
        for token, matched in name_hits.items()
        if len(matched) >= effective_min
    ]
    name_candidates = _drop_covered_fragments(name_candidates)
    for token, matched in _select_distinct(name_candidates):
        ratio = len(matched) / total
        confidence = round(ratio * _length_weight(token), 3)
        suggestions.append(
            {
                "name": f"按「{token}」归类 | Group by \"{token}\"",
                "filter_config": {
                    "name": {"contains": [token], "case_sensitive": False}
                },
                "matched_files": sorted(matched),
                "matched_count": len(matched),
                "confidence": confidence,
                "reason": (
                    f"检测到 {len(matched)} 个文件名包含「{token}」，"
                    f"占全部文件的 {ratio:.0%} | "
                    f"{len(matched)} files contain \"{token}\" "
                    f"({ratio:.0%} of all files)"
                ),
                "source": "name",
            }
        )

    # ---- 扩展名候选 ----
    ext_candidates = [
        (ext, matched)
        for ext, matched in ext_hits.items()
        if len(matched) >= effective_min
    ]
    ext_candidates.sort(key=lambda item: len(item[1]), reverse=True)
    for ext, matched in ext_candidates:
        ratio = len(matched) / total
        if ratio >= 0.999:
            continue  # 全是同一种扩展名，按类型分没有意义
        suggestions.append(
            {
                "name": f"按 {ext} 类型归类 | Group {ext} files",
                "filter_config": {"extension": [ext.lstrip(".")]},
                "matched_files": sorted(matched),
                "matched_count": len(matched),
                "confidence": round(ratio * 0.95, 3),
                "reason": (
                    f"检测到 {len(matched)} 个 {ext} 文件，"
                    f"占全部文件的 {ratio:.0%} | "
                    f"{len(matched)} {ext} files ({ratio:.0%} of all files)"
                ),
                "source": "extension",
            }
        )

    # 置信度优先，其次命中数量
    suggestions.sort(
        key=lambda item: (item["confidence"], item["matched_count"]),
        reverse=True,
    )
    return suggestions[:max_rules]


#: 生成规则时默认排除的目录名。
#:
#: 只写「名称」不写绝对路径——organize 的 ``exclude_dirs`` 是按目录名匹配的，
#: 扫描 ``C:\`` 时 "Windows"、"Program Files" 这些子目录靠名字就能挡掉。
#:
#: 有意不排除 Steam 等游戏库：产品目标包含"整理下载的游戏文件"，
#: 一上来就排除会挡掉正常需求。需要时由调用方通过 ``exclude_dirs`` 追加。
DEFAULT_EXCLUDE_DIRS: tuple[str, ...] = (
    # Windows 系统目录
    "Windows",
    "Program Files",
    "Program Files (x86)",
    "ProgramData",
    "Recovery",
    "$Recycle.Bin",
    "System Volume Information",
    # 版本库 / 依赖 / 缓存：整目录移走会毁掉项目
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    "__pycache__",
    "venv",
    ".venv",
)


def resolve_exclude_dirs(
    extra: Iterable[str] | None = None,
    include_protected: bool = False,
) -> list[str]:
    """汇总要写进规则的排除目录名。

    默认只注入 :data:`DEFAULT_EXCLUDE_DIRS`（13 个精准的系统 / 开发目录名）。
    ``include_protected`` 默认 **关闭**，原因是 ``get_protected_dirs()`` 返回的是
    安装目录的绝对路径，取 basename 会得到 ``Roaming``、``Local`` 这类通用名——
    它们会误伤用户自己的同名目录，还会让生成的 YAML 膨胀到三十多行。

    真要整理系统盘时，由调用方显式传 ``include_protected=True``，
    或直接用 ``exclude_dirs`` 传入具体要挡的目录名。

    Args:
        extra: 调用方额外指定的目录名（例如某个具体游戏的安装目录）
        include_protected: 是否并入 ``get_protected_dirs()`` 检测到的目录名

    Returns:
        去重后的目录名列表，保持顺序
    """
    names: list[str] = list(DEFAULT_EXCLUDE_DIRS)

    if extra:
        names.extend(str(item) for item in extra)

    if include_protected:
        try:
            # 延迟导入：检测要读注册表和 VDF，没必要在模块导入期跑
            from core.protected_dirs import get_protected_dirs

            for path in get_protected_dirs():
                name = Path(path).name.strip()
                if name:
                    names.append(name)
        except Exception:  # noqa: BLE001 - 检测失败不能挡住规则生成
            pass

    seen: set[str] = set()
    result: list[str] = []
    for name in names:
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    return result


def _yaml_exclude_block(names: list[str]) -> str:
    """把目录名列表渲染成 location 下的 ``exclude_dirs`` 片段。"""
    if not names:
        return ""
    lines = ["        exclude_dirs:"]
    lines.extend(f'          - "{_escape(name)}"' for name in names)
    return "\n".join(lines) + "\n"


def suggestion_to_yaml(
    suggestion: dict,
    location: str,
    destination: str,
    action: str = "move",
    exclude_dirs: Iterable[str] | None = None,
    include_protected: bool = False,
) -> str:
    """把推荐结果拼成可直接执行 / 保存的 YAML 规则。

    成员 C 的「采用并编辑」按钮可以先用它生成初始文本，
    再让用户改目标目录和动作。

    生成的规则**默认带 exclude_dirs**：organize 自身只排除
    ``.git`` / ``.svn``，不排除系统目录和已安装程序，不注入的话
    一条"整理 C 盘"的规则可能扫进 ``Windows``、``Program Files``。

    Args:
        suggestion: recommend_rules 返回的单项
        location: 源目录（绝对路径）
        destination: 目标目录（绝对路径）
        action: move / copy
        exclude_dirs: 额外要排除的目录名
        include_protected: 是否并入自动检测出的受保护目录名

    Returns:
        规则 YAML 文本
    """
    import json as _json  # 避免顶层多导入

    filter_name, filter_value = next(iter(suggestion["filter_config"].items()))
    filter_body = _json.dumps(filter_value, ensure_ascii=False)
    rule_name = suggestion["name"].replace('"', "'")
    excludes = resolve_exclude_dirs(exclude_dirs, include_protected)

    return (
        "rules:\n"
        f'  - name: "{rule_name}"\n'
        "    locations:\n"
        f'      - path: "{_escape(location)}"\n'
        "        max_depth: 20\n"
        f"{_yaml_exclude_block(excludes)}"
        "    filters:\n"
        f"      - {filter_name}: {filter_body}\n"
        "    actions:\n"
        f'      - {action}: "{_escape(destination)}"\n'
    )


def _escape(text: str) -> str:
    """YAML 双引号字符串的转义：反斜杠和双引号都要处理。

    只转义反斜杠时，路径里带 ``"``（少见但合法，如某些用户自建目录名）
    会生成非法 YAML，organize 解析直接报错。
    """
    return str(text).replace("\\", "\\\\").replace('"', '\\"')
