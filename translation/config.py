"""Configuration loading for fyfile translation."""

import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Default config template auto-generated when ~/.fyfile/config.yaml is missing.
DEFAULT_CONFIG_TEMPLATE = """\
openai:
  glm:
    base_url: https://open.bigmodel.cn/api/paas/v4/
    model: glm-4-flash
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-chat
"""


def load_config() -> dict[str, Any]:
    """Load configuration from ~/.fyfile/config.yaml.

    If the config file does not exist, it is automatically created with a
    default template. Returns an empty dict if the file cannot be read.
    """
    try:
        config_path = Path.home() / ".fyfile" / "config.yaml"
    except RuntimeError:
        logger.warning("Could not determine home directory")
        return {}
    if not config_path.exists():
        tmp_path = config_path.with_suffix(".tmp")
        try:
            config_path.parent.mkdir(parents=True, exist_ok=True)
            # Write to a temp file first, then atomically rename
            tmp_path.write_text(DEFAULT_CONFIG_TEMPLATE, encoding="utf-8")
            tmp_path.replace(config_path)
            logger.info("Created default config at %s", config_path)
        except OSError as e:
            logger.warning("Failed to create config %s: %s", config_path, e)
            # Clean up temp file if it exists
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            return {}
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except (yaml.YAMLError, OSError) as e:
        logger.warning("Failed to load config %s: %s", config_path, e)
        return {}
