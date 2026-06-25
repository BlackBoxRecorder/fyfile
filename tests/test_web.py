"""Tests for translation/web.py — Gradio web UI callbacks."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import gradio as gr
import pytest

from translation.web import (
    handle_file_upload,
    handle_translate,
    load_models_from_config,
    on_engine_change,
)


# ── load_models_from_config ──────────────────────────────


class TestLoadModelsFromConfig:
    """Tests for model list extraction from config."""

    def test_single_model(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns [model_name] for single provider config."""
        monkeypatch.setattr(Path, "home", lambda: sample_config_yaml.parent.parent)
        models = load_models_from_config()
        assert models == ["deepseek-v4-flash"]

    def test_multiple_models(self, tmp_path: Path) -> None:
        """Returns all model names for multi-provider config."""
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        config_path = config_dir / "config.yaml"
        config_path.write_text(
            """\
openai:
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-v4-flash
  other:
    base_url: https://api.other.com/v1/
    model: other-model
""",
            encoding="utf-8",
        )
        with patch.object(Path, "home", return_value=tmp_path):
            models = load_models_from_config()
        assert set(models) == {"deepseek-v4-flash", "other-model"}

    def test_no_openai_section(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns empty list when config has no openai key."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        # No config file → load_config auto-creates default (has openai)
        # So simulate a config with only other keys
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        (config_dir / "config.yaml").write_text("other: value\n", encoding="utf-8")
        models = load_models_from_config()
        assert models == []

    def test_openai_not_dict(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns empty list when openai config is not a dict."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        (config_dir / "config.yaml").write_text(
            "openai: not_a_dict\n", encoding="utf-8"
        )
        models = load_models_from_config()
        assert models == []


# ── handle_file_upload ───────────────────────────────────


class TestHandleFileUpload:
    """Tests for file upload handler."""

    def test_utf8_file(self, tmp_path: Path) -> None:
        """Reads UTF-8 text file and returns content."""
        f = tmp_path / "test.txt"
        f.write_text("Hello World", encoding="utf-8")
        result = handle_file_upload(str(f))
        assert result == "Hello World"

    def test_none_file(self) -> None:
        """Returns empty string when no file selected."""
        result = handle_file_upload(None)
        assert result == ""

    def test_non_utf8_file(self, tmp_path: Path) -> None:
        """Raises gr.Error for non-UTF-8 encoded file."""
        f = tmp_path / "bad.bin"
        f.write_bytes(b"\xff\xfe\x00\x00")
        with pytest.raises(gr.Error, match="文件编码不支持"):
            handle_file_upload(str(f))

    def test_file_not_found(self) -> None:
        """Raises gr.Error for missing file."""
        with pytest.raises(gr.Error, match="仅支持文本文件"):
            handle_file_upload("/nonexistent/path.txt")


# ── handle_translate ─────────────────────────────────────


class TestHandleTranslate:
    """Tests for the translate callback."""

    def test_empty_input(self) -> None:
        """Raises gr.Error when input text is empty."""
        with pytest.raises(gr.Error, match="请输入待翻译文本"):
            handle_translate("腾讯机器翻译", None, "英译中", "")

    def test_whitespace_only_input(self) -> None:
        """Raises gr.Error when input is only whitespace."""
        with pytest.raises(gr.Error, match="请输入待翻译文本"):
            handle_translate("腾讯机器翻译", None, "英译中", "   \n  ")

    def test_direction_en2zh(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """英译中 maps source=en, target=zh."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "test_id")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "test_key")

        with patch("translation.web.TencentService.translate") as mock_translate:
            mock_translate.return_value = {
                "translated_text": "你好世界",
                "source_lang": "en",
                "target_lang": "zh",
            }
            result = handle_translate("腾讯机器翻译", None, "英译中", "Hello World")

        assert result == "你好世界"
        mock_translate.assert_called_once_with(
            "Hello World", source_lang="en", target_lang="zh"
        )

    def test_direction_zh2en(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """中译英 maps source=zh, target=en."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "test_id")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "test_key")

        with patch("translation.web.TencentService.translate") as mock_translate:
            mock_translate.return_value = {
                "translated_text": "Hello World",
                "source_lang": "zh",
                "target_lang": "en",
            }
            result = handle_translate("腾讯机器翻译", None, "中译英", "你好世界")

        assert result == "Hello World"
        mock_translate.assert_called_once_with(
            "你好世界", source_lang="zh", target_lang="en"
        )

    def test_tencent_not_configured(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Raises gr.Error when Tencent credentials are missing."""
        monkeypatch.delenv("TENCENT_SECRET_ID", raising=False)
        monkeypatch.delenv("TENCENT_SECRET_KEY", raising=False)
        with pytest.raises(gr.Error, match="腾讯云凭证未配置"):
            handle_translate("腾讯机器翻译", None, "英译中", "Hello")

    def test_openai_success(
        self,
        sample_config_yaml: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """OpenAI backend translates and returns result."""
        monkeypatch.setattr(Path, "home", lambda: sample_config_yaml.parent.parent)
        monkeypatch.setenv("DEEPSEEK_API_KEY", "test_key")

        with patch("translation.web.OpenAIService.translate") as mock_translate:
            mock_translate.return_value = {
                "translated_text": "你好世界",
                "source_lang": "en",
                "target_lang": "zh",
            }
            result = handle_translate(
                "大模型翻译",
                "deepseek-v4-flash",
                "英译中",
                "Hello World",
            )

        assert result == "你好世界"
        mock_translate.assert_called_once_with(
            "Hello World", source_lang="en", target_lang="zh"
        )

    def test_openai_no_providers(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Raises gr.Error when no OpenAI providers in config."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        (config_dir / "config.yaml").write_text("openai: {}\n", encoding="utf-8")
        with pytest.raises(gr.Error, match="未配置大模型"):
            handle_translate("大模型翻译", None, "英译中", "Hello")

    def test_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Returns error message as string when API call raises."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "test_id")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "test_key")

        with patch(
            "translation.web.TencentService.translate",
            side_effect=RuntimeError("API quota exceeded"),
        ):
            result = handle_translate("腾讯机器翻译", None, "英译中", "Hello")

        assert result.startswith("❌ 翻译失败")
        assert "API quota exceeded" in result

    def test_openai_not_configured(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Raises gr.Error when OpenAI provider has no credentials."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        (config_dir / "config.yaml").write_text(
            """\
openai:
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-v4-flash
""",
            encoding="utf-8",
        )
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        with pytest.raises(gr.Error, match="大模型未配置"):
            handle_translate("大模型翻译", "deepseek-v4-flash", "英译中", "Hello")


# ── on_engine_change ─────────────────────────────────────


class TestOnEngineChange:
    """Tests for engine dropdown change handler."""

    def test_switch_to_tencent(self) -> None:
        """Switching to 腾讯机器翻译 hides model dropdown."""
        result = on_engine_change("腾讯机器翻译")
        assert isinstance(result, gr.Dropdown)
        assert result.visible is False

    def test_switch_to_openai_single_model(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Single model → dropdown hidden, value pre-set."""
        monkeypatch.setattr(Path, "home", lambda: sample_config_yaml.parent.parent)
        result = on_engine_change("大模型翻译")
        assert isinstance(result, gr.Dropdown)
        assert result.visible is False
        assert result.value == "deepseek-v4-flash"

    def test_switch_to_openai_multiple_models(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Multiple models → dropdown visible with choices."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        (config_dir / "config.yaml").write_text(
            """\
openai:
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-v4-flash
  other:
    base_url: https://api.other.com/v1/
    model: other-model
""",
            encoding="utf-8",
        )
        result = on_engine_change("大模型翻译")
        assert isinstance(result, gr.Dropdown)
        assert result.visible is True
        # Gradio normalizes choices to (value, label) tuples
        choice_values = {c if isinstance(c, str) else c[0] for c in result.choices}
        assert choice_values == {"deepseek-v4-flash", "other-model"}
        assert result.value == "deepseek-v4-flash"

    def test_switch_to_openai_no_models(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No models → dropdown hidden, empty value."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        (config_dir / "config.yaml").write_text("openai: {}\n", encoding="utf-8")
        result = on_engine_change("大模型翻译")
        assert isinstance(result, gr.Dropdown)
        assert result.visible is False
        assert result.value is None
