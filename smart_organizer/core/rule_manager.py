"""rule_data 与 organize YAML 之间的转换。

设计约定（需与成员 A / B 对齐后固化）：

    rule_data = {
        "name": "整理 PDF",
        "location": ["D:/Downloads"],        # str 或 list[str]
        "subfolders": False,
        "targets": "files",                  # "files" | "dirs"
        "filters": [
            {"type": "extension", "value": ["pdf", "docx"]},
            {"type": "name", "value": {"contains": "报告"}},
            {"type": "size", "value": [">500MB"]},
            {"type": "lastmodified", "value": {"days": 30, "mode": "newer"}},
            {"type": "empty", "value": None},
            {"type": "duplicate", "value": {"detect_original_by": "name"}},
        ],
        "filter_mode": "all",                # "all" | "any" | "none"
        "actions": [
            {"type": "move", "dest": "D:/Documents/PDF/", "on_conflict": "rename_new"},
        ],
        "tags": [],
        "simulate": True,                    # 执行参数，不写入 YAML
        "enabled": True,
    }

关键原则：
1. simulate / 执行按钮状态属于"执行参数"，绝不能写进 YAML 配置。
2. 每个 filter / action 在 YAML 中必须是"单键字典"，否则原项目
   rule.filter_from_dict() / action_from_dict() 会直接抛错。
3. 用 yaml.safe_dump 生成文本，不要手工拼字符串 —— 这样像 "7z"、
   "123" 这类扩展名会被自动加引号，避免 YAML 把 str 误解析成 int。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import yaml

# GUI 暴露的筛选项 -> 原项目 filter 名
FILTER_LABELS: dict[str, str] = {
    "extension": "文件类型",
    "name": "文件名关键词",
    "size": "文件大小",
    "lastmodified": "修改时间",
    "empty": "空文件 / 空文件夹",
    "duplicate": "重复文件",
}

# GUI 暴露的动作项 -> 原项目 action 名
ACTION_LABELS: dict[str, str] = {
    "move": "移动到文件夹",
    "copy": "复制到文件夹",
    "rename": "重命名",
    "trash": "移到回收站",
    "echo": "仅记录（不改动文件）",
}

#: 界面双语标签（中文 | English）；核心逻辑仍用上面的纯中文常量
FILTER_LABELS_BI: dict[str, str] = {
    "extension": "文件类型 | Type",
    "name": "文件名关键词 | Name",
    "size": "文件大小 | Size",
    "lastmodified": "修改时间 | Date",
    "empty": "空文件/空文件夹 | Empty",
    "duplicate": "重复文件 | Duplicate",
}

ACTION_LABELS_BI: dict[str, str] = {
    "move": "移动到文件夹 | Move",
    "copy": "复制到文件夹 | Copy",
    "rename": "重命名 | Rename",
    "trash": "移到回收站 | Trash",
    "echo": "仅记录 | Log only",
}

# 重名策略原项目支持的值
CONFLICT_MODES = ("rename_new", "skip", "overwrite", "trash", "rename_existing")

# filter_mode 合法值
FILTER_MODES = ("all", "any", "none")


def _as_list(value: Any) -> list[Any]:
    """把 str / None / list 统一成 list。"""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def _filter_entry(item: dict[str, Any]) -> dict[str, Any]:
    """把单个 rule_data filter 转成单键字典，例如 {"extension": ["pdf"]}。"""
    ftype = str(item.get("type", "")).strip()
    if not ftype:
        raise ValueError("筛选项缺少 type 字段")

    # 取反选项：GUI 勾上"排除"时在 type 前加 not 前缀
    if item.get("negate") and not ftype.startswith("not "):
        ftype = "not " + ftype

    value = item.get("value")

    # extension 强制字符串化并去掉前导点，避免 "7z" 被当成数字
    base = ftype[4:] if ftype.startswith("not ") else ftype
    if base == "extension":
        value = [str(v).lstrip(".").lower() for v in _as_list(value)]
    elif isinstance(value, str) and base in {"size", "name"}:
        # 允许 GUI 把单值直接塞进来
        value = [value] if base == "size" else value

    if value is None or value == "" or value == []:
        return {ftype: None}

    return {ftype: value}


def _action_entry(item: dict[str, Any]) -> dict[str, Any]:
    """把单个 rule_data action 转成单键字典，例如 {"move": {...}}。"""
    atype = str(item.get("type", "")).strip()
    if not atype:
        raise ValueError("动作项缺少 type 字段")

    params = {k: v for k, v in item.items() if k != "type" and v is not None}
    # 去掉空字符串，避免生成 dest: "" 这类无效参数
    params = {k: v for k, v in params.items() if not (isinstance(v, str) and v == "")}

    if not params:
        return {atype: None}

    return {atype: params}


def _build_rule(data: dict[str, Any]) -> dict[str, Any]:
    """构造一条符合原项目 Rule 模型的 dict。"""
    rule: dict[str, Any] = {}

    name = data.get("name")
    if name:
        rule["name"] = name

    rule["enabled"] = bool(data.get("enabled", True))

    targets = data.get("targets", "files")
    if targets not in ("files", "dirs"):
        raise ValueError(f"targets 只能是 files 或 dirs，收到：{targets!r}")
    rule["targets"] = targets

    rule["locations"] = _as_list(data.get("location"))
    rule["subfolders"] = bool(data.get("subfolders", False))

    filters = [_filter_entry(f) for f in data.get("filters", [])]
    rule["filters"] = filters

    filter_mode = data.get("filter_mode", "all")
    if filter_mode not in FILTER_MODES:
        raise ValueError(f"filter_mode 只能是 {FILTER_MODES}，收到：{filter_mode!r}")
    rule["filter_mode"] = filter_mode

    actions = [_action_entry(a) for a in data.get("actions", [])]
    if not actions:
        raise ValueError("规则必须至少有一个动作（actions）")
    rule["actions"] = actions

    tags = _as_list(data.get("tags"))
    if tags:
        rule["tags"] = tags

    return rule


def rule_to_dict(data: dict[str, Any]) -> dict[str, Any]:
    """rule_data -> 单条 Rule dict（不含外层 ``rules:``）。"""
    return _build_rule(data)


def rule_data_to_dict(data: dict[str, Any]) -> dict[str, Any]:
    """rule_data -> 可直接交给 Config.from_string 的完整配置 dict。"""
    return {"rules": [rule_to_dict(data)]}


def rule_data_to_yaml(data: dict[str, Any]) -> str:
    """rule_data -> YAML 文本。simulate 等执行参数不会被写入。"""
    return yaml.safe_dump(
        rule_data_to_dict(data),
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )


def split_execution_options(data: dict[str, Any]) -> tuple[bool, set[str], set[str]]:
    """从 rule_data 中取出执行参数：simulate / tags / skip_tags。

    保留这个旧签名，成员 A 已有的调用不用改。
    GUI 的"模拟运行"和"立即执行"按钮应当只改 simulate，不改 YAML。
    """
    opts = execution_options(data)
    return opts.simulate, set(opts.tags), set(opts.skip_tags)


@dataclass(frozen=True)
class ExecutionOptions:
    """交给执行端（成员 A）的运行参数，全部不属于 YAML 配置。"""

    simulate: bool = True
    confirm_before_run: bool = False
    tags: frozenset[str] = frozenset()
    skip_tags: frozenset[str] = frozenset()


def execution_options(data: dict[str, Any]) -> ExecutionOptions:
    """从 rule_data 提取完整的运行参数。

    ``simulate`` / ``confirm_before_run`` / ``run_tags`` / ``skip_tags``
    都是执行参数，不能写进 YAML；执行端调用 Config.execute() 时使用。
    """
    return ExecutionOptions(
        simulate=bool(data.get("simulate", True)),
        confirm_before_run=bool(data.get("confirm_before_run", False)),
        tags=frozenset(str(t) for t in _as_list(data.get("run_tags"))),
        skip_tags=frozenset(str(t) for t in _as_list(data.get("skip_tags"))),
    )


# ---------------------------------------------------------------------------
# 反向：YAML -> rule_data（用于"编辑已有规则"）
# ---------------------------------------------------------------------------

def _dataclass_to_dict(obj: Any) -> dict[str, Any]:
    """把 pydantic dataclass 实例转成纯 dict，忽略私有属性。"""
    result: dict[str, Any] = {}
    for key, value in vars(obj).items():
        if key.startswith("_"):
            continue
        if hasattr(value, "filter_config") or hasattr(value, "action_config"):
            value = _dataclass_to_dict(value)
        result[key] = value
    return result


def _filter_value_for_gui(name: str, payload: dict[str, Any]) -> Any:
    """把 organize 的 filter 参数还原成 GUI 认识的 value 形状。"""
    if name == "extension":
        return sorted(str(v) for v in _as_list(payload.get("extensions")))
    if name == "size":
        return _as_list(payload.get("conditions"))
    if name == "name":
        contains = payload.get("contains", "")
        if isinstance(contains, (list, tuple, set)):
            contains = next(iter(contains)) if contains else ""
        return {"contains": str(contains)}
    if name == "lastmodified":
        days = payload.get("days", 0)
        return {
            "days": int(days) if isinstance(days, (int, float, str)) else 0,
            "mode": payload.get("mode", "older"),
        }
    if name == "duplicate":
        return {"detect_original_by": payload.get("detect_original_by", "first_seen")}
    if name == "empty":
        return None
    # GUI 未暴露的 filter（regex/hash 等）：尽量原样保留，避免直接丢失。
    return payload or None


def yaml_to_rule_data(yaml_text: str) -> list[dict[str, Any]]:
    """把已有 YAML 配置读回 rule_data，供 GUI 编辑。

    依赖 import organize；若解析失败则原样抛出，由调用方捕获。
    注意：``simulate`` / ``confirm_before_run`` 属于执行参数，YAML 里没有，
    这里一律给安全默认值，调用方可自行覆盖。
    """
    from organize import Config
    from organize.filter import Not

    config = Config.from_string(yaml_text)
    result: list[dict[str, Any]] = []

    for rule in config.rules:
        filters = []
        for f in rule.filters:
            negate = isinstance(f, Not)
            inner = getattr(f, "filter", f)
            name = inner.filter_config.name
            payload = _dataclass_to_dict(inner)
            payload.pop("filter_config", None)
            filters.append(
                {
                    "type": name,
                    "value": _filter_value_for_gui(name, payload),
                    "negate": negate,
                }
            )

        actions = []
        for a in rule.actions:
            name = a.action_config.name
            payload = _dataclass_to_dict(a)
            payload.pop("action_config", None)
            actions.append({"type": name, **payload})

        locations = []
        for loc in rule.locations:
            for path in _as_list(loc.path):
                locations.append(str(path))

        result.append(
            {
                "name": rule.name or "",
                "enabled": rule.enabled,
                "targets": rule.targets,
                "location": locations,
                "subfolders": rule.subfolders,
                "filters": filters,
                "filter_mode": rule.filter_mode,
                "actions": actions,
                "tags": sorted(rule.tags),
                "simulate": True,
                "confirm_before_run": False,
            }
        )

    return result
