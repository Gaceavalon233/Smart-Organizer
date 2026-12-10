"""规则校验：复用 organize 自身的解析做"试解析"，不重写校验逻辑。

Config.from_string() 内部用 pydantic 校验整份配置，包括：
- YAML 语法错误（yaml.scanner.ScannerError）
- 字段类型错误（pydantic.ValidationError -> ConfigError）
- filter/action 是否支持 files/dirs（Rule.validate_target_support）
- standalone 模式限制

本模块只负责把这些错误翻译成 GUI 能直接展示的中文提示。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError
from yaml.scanner import ScannerError

from .rule_manager import rule_data_to_yaml

if TYPE_CHECKING:
    from organize import Config


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    config: Any = None
    yaml_text: str = ""


def _format_validation_error(exc: Any) -> list[str]:
    """把 ConfigError 转成逐条的中文提示。"""
    messages: list[str] = []
    validation_error: ValidationError = exc.e
    for err in validation_error.errors(include_url=False):
        loc = ".".join(str(part) for part in err["loc"])
        msg = err.get("msg", "校验失败")
        value = err.get("input")
        messages.append(f"{loc}: {msg}（当前值：{value!r}）")
    return messages or [str(exc)]


def validate_yaml(yaml_text: str) -> ValidationResult:
    """试解析一段 YAML，返回校验结果。"""
    # 延迟导入，确保包级路径自举先执行
    from organize import Config
    from organize.errors import ConfigError

    if not yaml_text or not yaml_text.strip():
        return ValidationResult(ok=False, errors=["配置内容为空"], yaml_text=yaml_text)

    try:
        config = Config.from_string(yaml_text)
        return ValidationResult(ok=True, config=config, yaml_text=yaml_text)
    except ScannerError as exc:
        problem = getattr(exc, "problem", "语法错误")
        mark = getattr(exc, "problem_mark", None)
        where = f"（第 {mark.line + 1} 行第 {mark.column + 1} 列）" if mark else ""
        return ValidationResult(
            ok=False, errors=[f"YAML 语法错误{where}：{problem}"], yaml_text=yaml_text
        )
    except ConfigError as exc:
        return ValidationResult(
            ok=False, errors=_format_validation_error(exc), yaml_text=yaml_text
        )
    except ValidationError as exc:
        return ValidationResult(ok=False, errors=[str(exc)], yaml_text=yaml_text)
    except (ValueError, TypeError) as exc:
        # rule_data_to_yaml 的字段约束错误也会落到这里
        return ValidationResult(ok=False, errors=[str(exc)], yaml_text=yaml_text)


def validate_rule_data(data: dict) -> ValidationResult:
    """先转换再试解析，一步完成 rule_data 校验。"""
    try:
        yaml_text = rule_data_to_yaml(data)
    except (ValueError, TypeError, KeyError) as exc:
        return ValidationResult(ok=False, errors=[f"规则数据转换失败：{exc}"])

    result = validate_yaml(yaml_text)
    result.yaml_text = yaml_text
    return result
