"""AI 规则推荐接口的测试。

全部离线：不发起任何网络请求。降级路径用「配置了 openai 但没填 key」来触发，
走的也是真实代码路径，不需要 mock 网络。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.ai_advisor import (
    AIConfig,
    AIUnavailableError,
    LocalAdvisor,
    MockAdvisor,
    OpenAIAdvisor,
    build_advisor,
    default_config_path,
    load_config,
    save_config,
    suggest_rules,
)

#: 界面依赖的字段，任何后端都必须给全
REQUIRED_KEYS = {
    "name",
    "filter_config",
    "matched_files",
    "matched_count",
    "confidence",
    "reason",
    "source",
}


def _touch(folder: Path, *names: str) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for name in names:
        path = folder / name
        path.write_text("x", encoding="utf-8")
        files.append(path)
    return files


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------


def test_missing_config_defaults_to_local(tmp_path):
    cfg = load_config(tmp_path / "not-exists.json")
    assert cfg.provider == "local"
    assert cfg.api_key == ""


def test_broken_config_does_not_raise(tmp_path):
    bad = tmp_path / "ai.json"
    bad.write_text("{ 这不是合法 JSON", encoding="utf-8")
    cfg = load_config(bad)
    assert cfg.provider == "local"


def test_env_var_overrides_file(tmp_path, monkeypatch):
    cfg_file = tmp_path / "ai.json"
    cfg_file.write_text('{"provider": "local", "model": "x"}', encoding="utf-8")
    monkeypatch.setenv("SMART_ORGANIZER_AI_PROVIDER", "mock")
    assert load_config(cfg_file).provider == "mock"


def test_save_config_roundtrip(tmp_path):
    cfg = AIConfig(
        provider="openai",
        base_url="https://api.deepseek.com/v1",
        api_key="sk-test",
        model="deepseek-chat",
        timeout=15,
    )
    path = save_config(cfg, tmp_path / "sub" / "ai_config.json")
    assert path.exists()
    loaded = load_config(path)
    assert loaded.provider == "openai"
    assert loaded.api_key == "sk-test"
    assert loaded.model == "deepseek-chat"
    assert loaded.timeout == 15


def test_default_config_path_prefers_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppDataRoaming"))
    path = default_config_path()
    assert path.parent.name == "SmartOrganizer"
    assert path.name == "ai_config.json"


# ---------------------------------------------------------------------------
# 三种后端
# ---------------------------------------------------------------------------


def test_local_advisor_returns_full_contract(tmp_path):
    files = _touch(tmp_path / "d", "物理实验报告.docx", "化学实验数据.xlsx", "生物实验笔记.md")
    rules = LocalAdvisor().suggest(files)
    assert rules, "三个同关键词文件应至少推荐一条"
    for rule in rules:
        assert REQUIRED_KEYS <= set(rule)


def test_mock_advisor_returns_sample(tmp_path):
    files = _touch(tmp_path / "d", "a.txt")
    rules = MockAdvisor().suggest(files)
    assert len(rules) == 1
    assert REQUIRED_KEYS <= set(rules[0])
    assert "Mock" in rules[0]["reason"]


def test_openai_without_key_is_unavailable():
    advisor = OpenAIAdvisor(AIConfig(provider="openai"))
    assert advisor.available() is False
    with pytest.raises(AIUnavailableError):
        advisor.suggest([])


def test_openai_with_full_config_is_available():
    cfg = AIConfig(
        provider="openai",
        base_url="https://example.com/v1",
        api_key="sk-test",
        model="test-model",
    )
    assert OpenAIAdvisor(cfg).available() is True


# ---------------------------------------------------------------------------
# 门面与降级
# ---------------------------------------------------------------------------


def test_suggest_rules_falls_back_to_local(tmp_path):
    """配了 openai 但没 key，应自动降级到本地而不是抛错。"""
    files = _touch(tmp_path / "d", "物理实验报告.docx", "化学实验数据.xlsx", "生物实验笔记.md")
    rules = suggest_rules(files, config=AIConfig(provider="openai"))
    assert rules
    assert all(r["provider"] == "local" for r in rules)
    assert all("fallback_reason" in r for r in rules)


def test_suggest_rules_uses_local_by_default(tmp_path):
    files = _touch(tmp_path / "d", "a.pdf", "b.pdf", "c.pdf")
    rules = suggest_rules(files, config=AIConfig(provider="local"))
    assert all(r["provider"] == "local" for r in rules)
    assert all("fallback_reason" not in r for r in rules)


def test_suggest_rules_mock_provider(tmp_path):
    files = _touch(tmp_path / "d", "a.txt")
    rules = suggest_rules(files, config=AIConfig(provider="mock"))
    assert len(rules) == 1
    assert rules[0]["provider"] == "mock"


def test_build_advisor_unknown_provider_falls_back():
    assert isinstance(build_advisor(AIConfig(provider="不存在的后端")), LocalAdvisor)
