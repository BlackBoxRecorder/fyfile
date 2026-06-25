"""Shared fixtures for fyfile tests."""

from pathlib import Path

import pytest

SAMPLE_EN_TEXT = "Hello world. This is a test file for translation.\nThe quick brown fox jumps over the lazy dog.\n"

SAMPLE_MD_TEXT = """\
# Getting Started

This guide will help you **set up** the project.

## Prerequisites

- Node.js >= 18
- Python >= 3.11

## Installation

Run the following command:

```bash
npm install
```

For more details, see the [documentation](https://example.com/docs).
"""


@pytest.fixture
def sample_en_file(tmp_path: Path) -> Path:
    """Create a temporary plain English text file."""
    f = tmp_path / "sample_en.txt"
    f.write_text(SAMPLE_EN_TEXT, encoding="utf-8")
    return f


@pytest.fixture
def sample_md_file(tmp_path: Path) -> Path:
    """Create a temporary Markdown text file with English content."""
    f = tmp_path / "sample_md.md"
    f.write_text(SAMPLE_MD_TEXT, encoding="utf-8")
    return f


@pytest.fixture
def empty_file(tmp_path: Path) -> Path:
    """Create an empty file."""
    f = tmp_path / "empty.txt"
    f.write_text("", encoding="utf-8")
    return f


@pytest.fixture
def sample_config_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a mock ~/.fyfile/config.yaml in tmp_path.

    Also monkeypatches Path.home() to return tmp_path so that
    translation.config.load_config() picks up the test config.
    """
    config_dir = tmp_path / ".fyfile"
    config_dir.mkdir()
    config_path = config_dir / "config.yaml"
    config_path.write_text(
        """\
openai:
  glm:
    base_url: https://open.bigmodel.cn/api/paas/v4/
    model: glm-4.7-flash
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-v4-flash
""",
        encoding="utf-8",
    )

    # Monkey-patch Path.home() so load_config() reads from tmp_path
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    return config_path
