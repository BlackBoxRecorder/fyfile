"""Tests for translation.openai.OpenAIService."""

import os
from pathlib import Path

import pytest

from translation.openai import OpenAIService

# ── Pure unit tests (no network) ──────────────────────────────


class TestIsConfigured:
    """Tests for OpenAIService.is_configured property."""

    def test_glm_not_configured_without_api_key(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """is_configured returns False when GLM_API_KEY is not set."""
        monkeypatch.delenv("GLM_API_KEY", raising=False)
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        service = OpenAIService("glm")
        assert service.is_configured is False

    def test_deepseek_not_configured_without_api_key(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """is_configured returns False when DEEPSEEK_API_KEY is not set."""
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        monkeypatch.delenv("GLM_API_KEY", raising=False)
        service = OpenAIService("deepseek")
        assert service.is_configured is False

    def test_configured_when_all_requirements_met(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """is_configured returns True when env var and config are set."""
        monkeypatch.setenv("GLM_API_KEY", "test_key")
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        service = OpenAIService("glm")
        assert service.is_configured is True


class TestTranslateNotConfigured:
    """Tests for translate() when backend is not configured."""

    def test_translate_raises_when_not_configured(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """translate() raises ValueError without credentials."""
        monkeypatch.delenv("GLM_API_KEY", raising=False)
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        service = OpenAIService("glm")
        with pytest.raises(ValueError, match="not configured"):
            service.translate("Hello")


class TestModelManagement:
    """Tests for model name get/set."""

    def test_set_model_overrides_default(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """set_model() changes the model returned by model property."""
        monkeypatch.setenv("GLM_API_KEY", "test_key")
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        service = OpenAIService("glm")
        assert service.model == "glm-4.7-flash"
        service.set_model("custom-model")
        assert service.model == "custom-model"

    def test_model_from_config(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """model property returns the value from config.yaml."""
        monkeypatch.setenv("DEEPSEEK_API_KEY", "test_key")
        monkeypatch.delenv("GLM_API_KEY", raising=False)
        service = OpenAIService("deepseek")
        assert service.model == "deepseek-v4-flash"


class TestMissingProvider:
    """Tests for behavior when provider is not in config."""

    def test_missing_provider_not_configured(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Provider not in config → base_url empty, is_configured False."""
        monkeypatch.setenv("UNKNOWN_API_KEY", "test_key")
        service = OpenAIService("unknown")
        assert service.is_configured is False
        assert service._base_url == ""


# ── Integration tests (real API, marked) ──────────────────────


def _load_openai_config() -> dict:
    """Helper to load OpenAI config, avoiding import side-effects."""
    from translation.config import load_config

    return load_config()


@pytest.mark.integration
class TestGlmIntegration:
    """Integration tests using the real GLM API."""

    @pytest.fixture(autouse=True)
    def _require_glm(self) -> None:
        if not os.environ.get("GLM_API_KEY"):
            pytest.skip("GLM_API_KEY not set")
        config = _load_openai_config()
        glm_config = config.get("openai", {}).get("glm", {})
        if not glm_config.get("base_url") or not glm_config.get("model"):
            pytest.skip("GLM config not found in ~/.fyfile/config.yaml")

    def test_translate_markdown_preserves_syntax(self) -> None:
        """GLM translates Markdown, preserving syntax markers."""
        service = OpenAIService("glm")
        text = "# Hello\n\nThis is **bold** and [link](https://example.com)."
        result = service.translate(text, source_lang="en", target_lang="zh")
        translated = result["translated_text"]

        assert translated
        assert any("\u4e00" <= c <= "\u9fff" for c in translated)
        assert "#" in translated  # heading preserved
        assert "**" in translated  # bold preserved
        assert "[link]" in translated or "](https://example.com)" in translated

    def test_result_has_usage_stats(self) -> None:
        """Translate result includes token usage statistics."""
        service = OpenAIService("glm")
        result = service.translate("Hello world", source_lang="en", target_lang="zh")
        assert "usage" in result
        assert result["usage"]["total_tokens"] > 0
        assert result["usage"]["prompt_tokens"] > 0
        assert result["usage"]["completion_tokens"] > 0

    def test_result_dict_keys(self) -> None:
        """Translate returns dict with required keys."""
        service = OpenAIService("glm")
        result = service.translate("Test", source_lang="en", target_lang="zh")
        assert set(result.keys()) >= {
            "translated_text",
            "source_lang",
            "target_lang",
            "usage",
        }


@pytest.mark.integration
class TestDeepSeekIntegration:
    """Integration tests using the real DeepSeek API."""

    @pytest.fixture(autouse=True)
    def _require_deepseek(self) -> None:
        if not os.environ.get("DEEPSEEK_API_KEY"):
            pytest.skip("DEEPSEEK_API_KEY not set")
        config = _load_openai_config()
        deepseek_config = config.get("openai", {}).get("deepseek", {})
        if not deepseek_config.get("base_url") or not deepseek_config.get("model"):
            pytest.skip("DeepSeek config not found in ~/.fyfile/config.yaml")

    def test_translate_markdown_preserves_syntax(self) -> None:
        """DeepSeek translates Markdown, preserving syntax markers."""
        service = OpenAIService("deepseek")
        text = "# Hello\n\nThis is **bold** and [link](https://example.com)."
        result = service.translate(text, source_lang="en", target_lang="zh")
        translated = result["translated_text"]

        assert translated
        assert any("\u4e00" <= c <= "\u9fff" for c in translated)
        assert "#" in translated
        assert "**" in translated
