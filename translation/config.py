"""Configuration loading for fyfile translation."""

import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)


def load_config() -> dict[str, Any]:
    """Load configuration from ~/.fyfile/config.yaml.

    Returns an empty dict if the config file does not exist or is malformed.
    """
    config_path = Path.home() / ".fyfile" / "config.yaml"
    if not config_path.exists():
        return {}
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except (yaml.YAMLError, OSError) as e:
        logger.warning("Failed to load config %s: %s", config_path, e)
        return {}
