"""
OpenAI-compatible translation service.
Supports GLM and DeepSeek models via OpenAI-compatible API.
"""

import logging
import os
from typing import Any

from openai import OpenAI

from translation.config import load_config

logger = logging.getLogger(__name__)

MARKDOWN_SYSTEM_PROMPT = """You are a professional translator. Translate the following text from {source} to {target}.

CRITICAL RULES:
1. Preserve ALL Markdown formatting exactly as-is (headings, bold, italic, links, code blocks, lists, tables, etc.)
2. Only translate natural language text, do NOT modify any Markdown syntax, URLs, or image paths
3. Keep the same structure: line breaks, blank lines, indentation must remain unchanged
4. Do NOT add, remove, or modify any characters that are part of Markdown syntax
5. Code blocks and inline code must NOT be translated
6. Output ONLY the translated text, no explanations or extra content"""


class OpenAIService:
    """Translation via OpenAI-compatible API (GLM, DeepSeek, etc.)."""

    def __init__(self, provider: str, config: dict[str, Any] | None = None) -> None:
        """Initialize the service for a specific provider.

        Args:
            provider: Provider key in config.yaml, e.g. "glm" or "deepseek".
            config: Optional pre-loaded config dict. If None, load_config() is called.
        """
        self._provider = provider
        if config is None:
            config = load_config()
        openai_config: dict[str, Any] = config.get("openai", {})
        provider_config: dict[str, Any] = openai_config.get(provider, {})

        self._base_url = provider_config.get("base_url", "")
        self._model = provider_config.get("model", "")

        api_key_env = f"{provider.upper()}_API_KEY"
        self._api_key = os.environ.get(api_key_env, "")

        if self._api_key and self._base_url:
            self._client: OpenAI = OpenAI(
                api_key=self._api_key,
                base_url=self._base_url,
            )
        else:
            self._client = None  # type: ignore[assignment]

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._base_url and self._model)

    @property
    def model(self) -> str:
        """Return the model name used by this provider."""
        return self._model

    def set_model(self, model: str) -> None:
        """Override the model name (e.g. from CLI --model flag)."""
        self._model = model

    def translate(
        self,
        text: str,
        source_lang: str = "auto",
        target_lang: str = "zh",
    ) -> dict[str, str]:
        """Translate text using OpenAI-compatible Chat Completions API.

        Args:
            text: Text to translate.
            source_lang: Source language code.
            target_lang: Target language code.

        Returns:
            Dict with translated_text, source_lang, target_lang.
        """
        if not self.is_configured:
            raise ValueError(
                f"OpenAI service ({self._provider}) is not configured. "
                f"Please check ~/.fyfile/config.yaml and "
                f"set {self._provider.upper()}_API_KEY environment variable."
            )

        source_label = "the original language" if source_lang == "auto" else source_lang
        system_prompt = MARKDOWN_SYSTEM_PROMPT.format(
            source=source_label, target=target_lang
        )

        if self._client is None:
            raise RuntimeError("OpenAIService client is not initialized")
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            temperature=0.3,
        )

        translated_text = response.choices[0].message.content or ""
        translated_text = translated_text.strip()

        result: dict[str, Any] = {
            "translated_text": translated_text,
            "source_lang": source_lang,
            "target_lang": target_lang,
        }

        if response.usage:
            result["usage"] = {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            }

        return result
