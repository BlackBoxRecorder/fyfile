"""Tests for translation.config.load_config()."""

import logging
from pathlib import Path

import pytest
import yaml

from translation.config import load_config, init_config, DEFAULT_CONFIG_TEMPLATE


def test_load_valid_config(sample_config_yaml: Path) -> None:
    """Config file exists with valid YAML — returns parsed dict."""
    result = load_config()
    assert isinstance(result, dict)
    assert "openai" in result
    assert result["openai"]["glm"]["model"] == "glm-4.7-flash"
    assert result["openai"]["deepseek"]["model"] == "deepseek-v4-flash"


def test_load_missing_config_auto_creates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Config file does not exist — auto-creates with default template."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    config_path = tmp_path / ".fyfile" / "config.yaml"

    # File should not exist before calling load_config
    assert not config_path.exists()

    result = load_config()

    # File should be created with template content
    assert config_path.exists()
    assert config_path.read_text(encoding="utf-8") == DEFAULT_CONFIG_TEMPLATE
    # Parsed result should match the template
    expected = yaml.safe_load(DEFAULT_CONFIG_TEMPLATE)
    assert result == expected


def test_load_malformed_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Config file exists but has malformed YAML — returns empty dict with warning."""
    config_dir = tmp_path / ".fyfile"
    config_dir.mkdir()
    config_path = config_dir / "config.yaml"
    config_path.write_text("{invalid: [yaml: broken", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    with caplog.at_level(logging.WARNING):
        result = load_config()

    assert result == {}
    assert "Failed to load config" in caplog.text


def test_load_empty_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Config file exists but is empty/null — returns empty dict."""
    config_dir = tmp_path / ".fyfile"
    config_dir.mkdir()
    config_path = config_dir / "config.yaml"
    config_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    result = load_config()
    assert result == {}


# ── Tests for init_config() ───────────────────────────────────


class TestInitConfig:
    """Tests for init_config() function."""

    def test_creates_new_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """init_config() creates config file and returns 'created'."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_path = tmp_path / ".fyfile" / "config.yaml"
        assert not config_path.exists()

        status = init_config()

        assert status == "created"
        assert config_path.exists()
        assert config_path.read_text(encoding="utf-8") == DEFAULT_CONFIG_TEMPLATE

    def test_exists_returns_exists(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """init_config() returns 'exists' when file already present and force=False."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        config_path = config_dir / "config.yaml"
        original = "custom: config"
        config_path.write_text(original, encoding="utf-8")

        status = init_config(force=False)

        assert status == "exists"
        # Content unchanged
        assert config_path.read_text(encoding="utf-8") == original

    def test_force_overwrites(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """init_config(force=True) overwrites existing file and returns 'created'."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        config_path = config_dir / "config.yaml"
        config_path.write_text("custom: config", encoding="utf-8")

        status = init_config(force=True)

        assert status == "created"
        assert config_path.read_text(encoding="utf-8") == DEFAULT_CONFIG_TEMPLATE

    def test_write_failure_returns_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """init_config() returns 'error' when write fails."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        # Make .fyfile a regular file so mkdir fails
        (tmp_path / ".fyfile").write_text("")

        status = init_config()

        assert status == "error"
