"""AI 规则推荐接口（预留大模型接入点）。

把「推荐规则」抽象成可替换的 Advisor，界面只调用 :func:`suggest_rules`，
换模型时只改 `config/ai_config.json`，不动任何界面代码。

三种实现：

=============  ==========================================================
LocalAdvisor   本地分词统计（默认）。零依赖、零网络，离线也能演示。
MockAdvisor    返回固定示例，用于界面联调（没有真实文件也能看效果）。
OpenAIAdvisor  预留的大模型接入，兼容 OpenAI 的 /chat/completions 协议，
               因此 DeepSeek / 通义 / Kimi 等兼容端点改 base_url + model 即可。
=============  ==========================================================

安全约定（答辩可以照着讲）：

1. 默认 ``provider = local``，不联网；配置文件不存在也走本地。
2. 大模型不可用（没填 key、网络不通、返回格式非法）时**自动降级**到本地，
   并在结果里标注 ``provider = "local"`` 与 ``fallback_reason``，界面不会崩。
3. api_key 只从配置文件或环境变量读，不写进代码、不提交仓库。

返回的每条规则字段与 :func:`core.engine_api.recommend_rules` 完全一致，
另外多一个 ``provider`` 字段说明这条是哪个后端给的::

    {
        "name": str,             # 规则名
        "filter_config": dict,   # organize 兼容的过滤器配置
        "matched_files": list,   # 命中的文件（大模型只能给文件名，这里是空列表）
        "matched_count": int,    # 命中数量
        "confidence": float,     # 0~1
        "reason": str,           # 推荐理由
        "source": str,           # name / extension / ai
        "provider": str,         # local / mock / openai
    }
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from core.rule_recommender import recommend_rules as _local_recommend

logger = logging.getLogger(__name__)

#: 项目根目录（core/ 的上一级）
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def default_config_path() -> Path:
    """用户配置默认放应用数据目录，不写在程序目录里。

    Windows 下是 ``%APPDATA%\\SmartOrganizer\\ai_config.json``——安装到
    Program Files 或交给别人用时，程序目录可能没有写权限，放 APPDATA 更稳。
    环境变量缺失（Mac/Linux 跑源码）时退回仓库的 ``config/`` 目录。
    """
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "SmartOrganizer" / "ai_config.json"
    return PROJECT_ROOT / "config" / "ai_config.json"


#: 默认配置文件位置；不存在时等同于 provider = "local"
DEFAULT_CONFIG_PATH = default_config_path()

#: 环境变量前缀，优先级高于配置文件，便于临时切模型
ENV_PREFIX = "SMART_ORGANIZER_AI_"

#: 送给大模型的文件名数量上限，避免 prompt 过长把 token 打爆
_MAX_FILES_IN_PROMPT = 200


class AIUnavailableError(RuntimeError):
    """AI 后端不可用：未配置、网络失败、返回格式非法。"""


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------


@dataclass
class AIConfig:
    """AI 后端配置。

    Attributes:
        provider: ``local`` / ``mock`` / ``openai``（``openai`` 也适用于任何
            兼容 OpenAI 协议的服务）
        base_url: 接口根地址，例如 ``https://api.deepseek.com/v1``
        api_key: 访问密钥，只从配置文件或环境变量读
        model: 模型名，例如 ``deepseek-chat``
        timeout: 请求超时秒数
    """

    provider: str = "local"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = 20


def load_config(path: str | Path | None = None) -> AIConfig:
    """读取配置：文件打底，环境变量覆盖，读不到就返回默认的本地配置。

    环境变量：``SMART_ORGANIZER_AI_PROVIDER`` / ``_BASE_URL`` / ``_API_KEY`` / ``_MODEL``
    """
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    data: dict[str, Any] = {}
    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            # 配置坏了不应该让程序起不来，退回本地推荐
            logger.warning("AI 配置读取失败，改用本地推荐：%s", exc)
            data = {}

    cfg = AIConfig(
        provider=str(data.get("provider", "local")),
        base_url=str(data.get("base_url", "")),
        api_key=str(data.get("api_key", "")),
        model=str(data.get("model", "")),
        timeout=int(data.get("timeout", 20)),
    )

    cfg.provider = os.getenv(ENV_PREFIX + "PROVIDER", cfg.provider)
    cfg.base_url = os.getenv(ENV_PREFIX + "BASE_URL", cfg.base_url)
    cfg.api_key = os.getenv(ENV_PREFIX + "API_KEY", cfg.api_key)
    cfg.model = os.getenv(ENV_PREFIX + "MODEL", cfg.model)
    return cfg


def save_config(cfg: AIConfig, path: str | Path | None = None) -> Path:
    """把配置写进 JSON 文件（目录不存在时自动创建）。

    界面「AI 设置」调用它保存用户填写的 provider / base_url / api_key / model；
    ``api_key`` 只落盘到本机，不进仓库、不打包。
    """
    target = Path(path) if path else DEFAULT_CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "provider": str(cfg.provider or "local"),
        "base_url": str(cfg.base_url or ""),
        "api_key": str(cfg.api_key or ""),
        "model": str(cfg.model or ""),
        "timeout": int(cfg.timeout or 20),
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


# ---------------------------------------------------------------------------
# 三种实现
# ---------------------------------------------------------------------------


class BaseAdvisor(ABC):
    """规则推荐后端的统一接口。

    想接第四种模型（本地 Ollama、公司内网服务……）时继承本类，
    实现 :meth:`available` 和 :meth:`suggest`，再到 :func:`build_advisor`
    里加一个分支即可，界面代码不用动。
    """

    #: 写进结果 ``provider`` 字段的标识
    name = "base"

    @abstractmethod
    def available(self) -> bool:
        """当前是否可工作（配置齐全、依赖就绪）。"""

    @abstractmethod
    def suggest(
        self,
        files: Iterable[Path],
        *,
        min_support: int = 3,
        max_rules: int = 5,
    ) -> list[dict[str, Any]]:
        """根据文件列表给出候选规则。"""


class LocalAdvisor(BaseAdvisor):
    """本地分词统计推荐：默认实现，不联网，任何机器都能跑。"""

    name = "local"

    def available(self) -> bool:
        return True

    def suggest(
        self,
        files: Iterable[Path],
        *,
        min_support: int = 3,
        max_rules: int = 5,
    ) -> list[dict[str, Any]]:
        return _local_recommend(
            files=list(files),
            min_support=min_support,
            max_rules=max_rules,
        )


class MockAdvisor(BaseAdvisor):
    """固定示例，用于界面联调：没有真实文件也能看到「推荐」长什么样。"""

    name = "mock"

    def available(self) -> bool:
        return True

    def suggest(
        self,
        files: Iterable[Path],
        *,
        min_support: int = 3,
        max_rules: int = 5,
    ) -> list[dict[str, Any]]:
        sample = [str(p) for p in list(files)[:3]]
        return [
            {
                "name": "示例：整理报告类文件 | Sample: Reports",
                "filter_config": {"name": {"contains": ["报告"], "case_sensitive": False}},
                "matched_files": sample,
                "matched_count": len(sample),
                "confidence": 0.5,
                "reason": (
                    "MockAdvisor 固定示例，仅用于界面联调，不代表真实推荐结果 | "
                    "Fixed mock sample for UI testing only"
                ),
                "source": "mock",
            }
        ]


class OpenAIAdvisor(BaseAdvisor):
    """预留的大模型接入（兼容 OpenAI /chat/completions 协议）。

    典型配置（``config/ai_config.json``）::

        {
          "provider": "openai",
          "base_url": "https://api.deepseek.com/v1",
          "api_key": "sk-...",
          "model": "deepseek-chat",
          "timeout": 20
        }

    没填全 base_url / api_key / model 时 :meth:`available` 返回 False，
    :func:`suggest_rules` 会自动降级到本地，不会抛给界面。
    """

    name = "openai"

    def __init__(self, cfg: AIConfig) -> None:
        self.cfg = cfg

    def available(self) -> bool:
        return bool(self.cfg.base_url and self.cfg.api_key and self.cfg.model)

    def suggest(
        self,
        files: Iterable[Path],
        *,
        min_support: int = 3,
        max_rules: int = 5,
    ) -> list[dict[str, Any]]:
        if not self.available():
            raise AIUnavailableError(
                "ai_config.json 未填全 base_url / api_key / model"
            )

        payload = {
            "model": self.cfg.model,
            "messages": self._build_messages(files, min_support, max_rules),
            "temperature": 0.2,
        }
        request = urllib.request.Request(
            url=self.cfg.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.cfg.api_key}",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.cfg.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AIUnavailableError(f"调用大模型失败：{exc}") from exc
        except json.JSONDecodeError as exc:
            raise AIUnavailableError("大模型返回的不是合法 JSON") from exc

        return self._parse_response(body, max_rules)

    # -- 内部 ---------------------------------------------------------------

    def _build_messages(
        self,
        files: Iterable[Path],
        min_support: int,
        max_rules: int,
    ) -> list[dict[str, str]]:
        """拼 prompt：只发文件名，不发文件内容，避免隐私与 token 问题。"""
        names = [Path(p).name for p in list(files)[:_MAX_FILES_IN_PROMPT]]
        system = (
            "你是文件整理助手。根据文件名，归纳出最多 "
            f"{max_rules} 条整理规则，每条规则至少要命中 {min_support} 个文件。"
            "只输出 JSON 数组，不要解释，不要 Markdown 代码块。"
            "每个元素的字段："
            '{"name": 规则名（中英双语，格式固定为 "中文 | English"，'
            '例如 "照片文件 | Photos"）, '
            '"filter_config": {"name": {"contains": 关键字}} 或 '
            '{"extension": [扩展名]} , '
            '"confidence": 0~1 的小数, '
            '"reason": 一句推荐理由（同样中英双语，格式 "中文 | English"）}'
        )
        user = "文件名列表：\n" + "\n".join(names)
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    def _parse_response(
        self,
        body: dict[str, Any],
        max_rules: int,
    ) -> list[dict[str, Any]]:
        """把模型返回的 JSON 数组解析成项目统一的规则 dict。"""
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIUnavailableError("大模型响应缺少 choices[0].message.content") from exc

        text = str(content).strip()
        # 容忍模型加了 ```json ``` 包裹的情况
        if text.startswith("```"):
            text = text.split("```")[1] if "```" in text[3:] else text[3:]
            text = text.removeprefix("json").strip()

        try:
            items = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AIUnavailableError("大模型返回的内容无法解析为 JSON") from exc
        if not isinstance(items, list):
            raise AIUnavailableError("大模型返回的不是 JSON 数组")

        rules: list[dict[str, Any]] = []
        for item in items[:max_rules]:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            rules.append(
                {
                    "name": str(item.get("name", "")),
                    "filter_config": item.get("filter_config") or {},
                    # 大模型只看到文件名，没有真实扫描结果，命中列表留空
                    "matched_files": [],
                    "matched_count": int(item.get("matched_count", 0) or 0),
                    "confidence": float(item.get("confidence", 0.5) or 0.5),
                    "reason": str(item.get("reason", "由大模型推荐 | Suggested by LLM")),
                    "source": "ai",
                }
            )
        return rules


# ---------------------------------------------------------------------------
# 对外门面
# ---------------------------------------------------------------------------


def build_advisor(cfg: AIConfig | None = None) -> BaseAdvisor:
    """按配置挑选后端。未知的 provider 一律退回本地。"""
    cfg = cfg or load_config()
    provider = (cfg.provider or "local").strip().lower()

    if provider in {"openai", "llm", "deepseek", "qwen", "kimi", "chat"}:
        return OpenAIAdvisor(cfg)
    if provider == "mock":
        return MockAdvisor()
    return LocalAdvisor()


def suggest_rules(
    files: Iterable[Path],
    *,
    min_support: int = 3,
    max_rules: int = 5,
    config: AIConfig | None = None,
) -> list[dict[str, Any]]:
    """推荐规则（界面调这个就够）。

    优先用配置的后端；不可用或调用失败时自动降级到本地算法，
    并在每条结果里写 ``provider`` 与 ``fallback_reason``，界面不会崩。
    """
    files = list(files)
    advisor = build_advisor(config)

    if not advisor.available():
        reason = f"{advisor.name} 后端未配置齐全"
        return _fallback(files, min_support, max_rules, reason)

    try:
        rules = advisor.suggest(files, min_support=min_support, max_rules=max_rules)
    except AIUnavailableError as exc:
        logger.warning("规则推荐降级到本地：%s", exc)
        return _fallback(files, min_support, max_rules, str(exc))

    for rule in rules:
        rule.setdefault("provider", advisor.name)
    return rules


def _fallback(
    files: list[Path],
    min_support: int,
    max_rules: int,
    reason: str,
) -> list[dict[str, Any]]:
    """降级到本地推荐，并把原因写进结果，方便排查。"""
    rules = LocalAdvisor().suggest(files, min_support=min_support, max_rules=max_rules)
    for rule in rules:
        rule["provider"] = "local"
        rule["fallback_reason"] = reason
    return rules


#: ``load_config`` / ``save_config`` 的别名：从 core 包外部导入时语义更清楚
load_ai_config = load_config
save_ai_config = save_config
