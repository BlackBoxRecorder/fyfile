"""Translation backend protocol."""

from typing import Protocol


class TranslationBackend(Protocol):
    """Unified interface for all translation services."""

    @property
    def is_configured(self) -> bool:
        """Check whether required credentials are set."""
        ...

    def translate(
        self,
        text: str,
        source_lang: str = "auto",
        target_lang: str = "zh",
    ) -> dict[str, str]:
        """Translate text.

        Returns:
            dict with keys: translated_text, source_lang, target_lang
        """
        ...
