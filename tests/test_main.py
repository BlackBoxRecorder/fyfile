"""Tests for main.py CLI entry point and helper functions."""

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from main import (
    app,
    create_backend,
    config_init,
    resolve_openai_provider,
)
from translation.config import DEFAULT_CONFIG_TEMPLATE
from translation.openai import OpenAIService
from translation.tencent import TencentService

runner = CliRunner()

VALID_OPENAI_CONFIG = {
    "openai": {
        "glm": {
            "base_url": "https://open.bigmodel.cn/api/paas/v4/",
            "model": "glm-4.7-flash",
        },
        "deepseek": {
            "base_url": "https://api.deepseek.com/v1/",
            "model": "deepseek-v4-flash",
        },
    }
}


# ── Pure unit tests: resolve_openai_provider ──────────────────


class TestResolveOpenaiProvider:
    """Tests for provider resolution from config."""

    def test_resolve_glm(self) -> None:
        """Returns 'glm' when model matches glm provider."""
        result = resolve_openai_provider("glm-4.7-flash", VALID_OPENAI_CONFIG)
        assert result == "glm"

    def test_resolve_deepseek(self) -> None:
        """Returns 'deepseek' when model matches deepseek provider."""
        result = resolve_openai_provider("deepseek-v4-flash", VALID_OPENAI_CONFIG)
        assert result == "deepseek"

    def test_unknown_model_exits(self) -> None:
        """Unknown model name causes SystemExit with code 1."""
        with pytest.raises(SystemExit) as exc_info:
            resolve_openai_provider("unknown-model", VALID_OPENAI_CONFIG)
        assert exc_info.value.code == 1

    def test_openai_not_dict_exits(self) -> None:
        """config['openai'] not a dict causes SystemExit with code 1."""
        with pytest.raises(SystemExit) as exc_info:
            resolve_openai_provider("glm-4.7-flash", {"openai": "not_a_dict"})
        assert exc_info.value.code == 1


# ── Pure unit tests: create_backend ───────────────────────────


class TestCreateBackend:
    """Tests for backend factory function."""

    def test_tencent_without_model(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Tencent backend without --model returns TencentService."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "id")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "key")
        backend = create_backend("tencent")
        assert isinstance(backend, TencentService)

    def test_tencent_with_model_warns(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
    ) -> None:
        """Tencent backend with --model prints warning, still returns TencentService."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "id")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "key")
        backend = create_backend("tencent", model="some-model")
        captured = capsys.readouterr()
        assert isinstance(backend, TencentService)
        assert "ignored" in captured.out.lower() or "warning" in captured.out.lower()

    def test_openai_default_model(
        self, sample_config_yaml: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """OpenAI backend without --model uses default glm-4.7-flash."""
        monkeypatch.setenv("GLM_API_KEY", "test_key")
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        backend = create_backend("openai")
        assert isinstance(backend, OpenAIService)
        assert backend.model == "glm-4.7-flash"

    def test_openai_config_auto_created(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """OpenAI backend auto-creates config file and creates service."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        monkeypatch.setenv("GLM_API_KEY", "test_key")

        config_path = tmp_path / ".fyfile" / "config.yaml"
        assert not config_path.exists()

        backend = create_backend("openai")

        # Config file should be auto-created
        assert config_path.exists()
        # Backend should be created successfully
        assert isinstance(backend, OpenAIService)
        assert backend.model == "glm-4.7-flash"

    def test_openai_config_load_failed_exits(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """OpenAI backend exits when load_config() returns empty dict."""
        # Simulate failed auto-creation: .fyfile exists as a regular file
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        (tmp_path / ".fyfile").write_text("")
        with pytest.raises(SystemExit) as exc_info:
            create_backend("openai")
        assert exc_info.value.code == 1


# ── Tests for config_init() ────────────────────────────


class TestConfigInit:
    """Tests for the config init subcommand."""

    def test_creates_config(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """config_init() creates config file when none exists."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_path = tmp_path / ".fyfile" / "config.yaml"
        assert not config_path.exists()

        config_init()

        assert config_path.exists()

    def test_overwrite_existing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """config_init() overwrites when user confirms."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        config_path = config_dir / "config.yaml"
        config_path.write_text("custom: config", encoding="utf-8")

        # Simulate user answering 'y'
        monkeypatch.setattr("rich.prompt.Confirm.ask", lambda *a, **kw: True)

        config_init()

        assert config_path.read_text(encoding="utf-8") == DEFAULT_CONFIG_TEMPLATE

    def test_skip_existing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """config_init() skips when user declines overwrite."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_dir = tmp_path / ".fyfile"
        config_dir.mkdir()
        config_path = config_dir / "config.yaml"
        original = "custom: config"
        config_path.write_text(original, encoding="utf-8")

        # Simulate user answering 'n'
        monkeypatch.setattr("rich.prompt.Confirm.ask", lambda *a, **kw: False)

        config_init()

        # Content should be unchanged
        assert config_path.read_text(encoding="utf-8") == original

    def test_cli_routing_creates_config(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """CLI 'config init' argv creates config and does NOT translate."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_path = tmp_path / ".fyfile" / "config.yaml"
        assert not config_path.exists()

        result = runner.invoke(app, ["config", "init"])

        assert result.exit_code == 0
        assert config_path.exists()
        assert config_path.read_text(encoding="utf-8") == DEFAULT_CONFIG_TEMPLATE


# ── Integration tests: main() ─────────────────────────────────


@pytest.mark.integration
class TestMainIntegration:
    """Integration tests for the full main() flow with real APIs."""

    def test_main_tencent_flow(
        self, sample_en_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """main() with tencent backend translates and writes output file."""
        if not os.environ.get("TENCENT_SECRET_ID") or not os.environ.get(
            "TENCENT_SECRET_KEY"
        ):
            pytest.skip("TENCENT_SECRET_ID and TENCENT_SECRET_KEY not set")
        output = tmp_path / "out_tencent.txt"
        result = runner.invoke(
            app,
            ["translate", str(sample_en_file), "-o", str(output), "-b", "tencent"],
        )
        assert result.exit_code == 0
        assert output.exists()
        content = output.read_text(encoding="utf-8")
        assert content
        assert any("\u4e00" <= c <= "\u9fff" for c in content)

    def test_main_openai_flow(
        self,
        sample_md_file: Path,
        tmp_path: Path,
        sample_config_yaml: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """main() with openai backend translates Markdown and preserves syntax."""
        if not os.environ.get("GLM_API_KEY"):
            pytest.skip("GLM_API_KEY not set")
        from translation.config import load_config

        config = load_config()
        if not config.get("openai", {}).get("glm", {}).get("base_url"):
            pytest.skip("OpenAI GLM config not found in config")
        output = tmp_path / "out_openai.md"
        result = runner.invoke(
            app,
            ["translate", str(sample_md_file), "-o", str(output), "-b", "openai"],
        )
        assert result.exit_code == 0
        assert output.exists()
        content = output.read_text(encoding="utf-8")
        assert content
        assert "#" in content  # Markdown preserved
        assert "**" in content

    def test_main_input_not_found(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """main() exits with code 1 when input file does not exist."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "dummy")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "dummy")
        missing = tmp_path / "does_not_exist.txt"
        result = runner.invoke(
            app,
            [
                "translate",
                str(missing),
                "-o",
                str(tmp_path / "out.txt"),
                "-b",
                "tencent",
            ],
        )
        assert result.exit_code == 1
        assert "Input file not found" in result.stdout

    def test_main_empty_input(
        self, empty_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """main() with empty input writes empty output and exits 0."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "dummy")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "dummy")
        output = tmp_path / "out_empty.txt"
        result = runner.invoke(
            app,
            ["translate", str(empty_file), "-o", str(output), "-b", "tencent"],
        )
        assert result.exit_code == 0
        assert output.exists()
        assert output.read_text(encoding="utf-8") == ""

    def test_main_non_utf8_input(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """main() exits with code 1 for non-UTF-8 encoded file."""
        monkeypatch.setenv("TENCENT_SECRET_ID", "dummy")
        monkeypatch.setenv("TENCENT_SECRET_KEY", "dummy")
        # Create a file with invalid UTF-8 bytes
        bad_file = tmp_path / "bad_encoding.txt"
        bad_file.write_bytes(b"\xff\xfe\x00\x00")
        result = runner.invoke(
            app,
            [
                "translate",
                str(bad_file),
                "-o",
                str(tmp_path / "out.txt"),
                "-b",
                "tencent",
            ],
        )
        assert result.exit_code == 1
        assert "UTF-8" in result.stdout
