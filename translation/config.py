"""Configuration loading for fyfile translation."""

import logging
import os
import tempfile
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Default config template auto-generated when ~/.fyfile/config.yaml is missing.
DEFAULT_MODEL_NAME = "deepseek-v4-flash"
DEFAULT_CONFIG_TEMPLATE = """\
openai:
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-v4-flash
"""


def _resolve_config_path() -> Path | None:
    """Return the config file path, or None if home directory is unavailable."""
    try:
        return Path.home() / ".fyfile" / "config.yaml"
    except RuntimeError:
        logger.warning("Could not determine home directory")
        return None


def _write_config(config_path: Path, content: str) -> bool:
    """Atomically write content to config_path via unique temp file + rename.

    Uses a unique temporary filename per invocation to avoid TOCTOU races
    between concurrent writers. Returns True on success, False on failure.
    """
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=config_path.parent, prefix=".config", suffix=".tmp"
        )
        try:
            os.write(fd, content.encode("utf-8"))
        finally:
            os.close(fd)
        os.replace(tmp_name, config_path)
        return True
    except OSError as e:
        logger.warning("Failed to create config %s: %s", config_path, e)
        try:
            os.unlink(tmp_name)
        except (OSError, NameError):
            pass
        return False


def get_config_path() -> Path | None:
    """Return the config file path, or None if home directory is unavailable."""
    return _resolve_config_path()


def init_config(force: bool = False) -> str:
    """Create ~/.fyfile/config.yaml with the default template.

    Args:
        force: If True, overwrite an existing file.

    Returns:
        Status string: "created", "exists", or "error".
    """
    config_path = _resolve_config_path()
    if config_path is None:
        return "error"
    if config_path.exists() and not force:
        return "exists"
    if _write_config(config_path, DEFAULT_CONFIG_TEMPLATE):
        return "created"
    return "error"


def load_config(auto_create: bool = True) -> dict[str, Any]:
    """Load configuration from ~/.fyfile/config.yaml.

    Args:
        auto_create: If True (default) and the config file does not exist,
            it is automatically created with a default template. Set to
            False when calling from read-only contexts (e.g. web UI
            dropdown handlers) to avoid unintended filesystem side effects.

    Returns an empty dict if the file cannot be read.
    """
    config_path = _resolve_config_path()
    if config_path is None:
        return {}
    if not config_path.exists():
        if not auto_create:
            return {}
        if not _write_config(config_path, DEFAULT_CONFIG_TEMPLATE):
            return {}
        logger.info("Created default config at %s", config_path)
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except (yaml.YAMLError, OSError) as e:
        logger.warning("Failed to load config %s: %s", config_path, e)
        return {}
