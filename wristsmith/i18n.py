"""Translations. English is the source text and doubles as the key.

Each file in locales/ maps English to one language. To add a language, copy one
of them, translate the right-hand side and add it to LANGUAGES.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

LOCALES = Path(__file__).parent / "locales"
LANGUAGES = {"en": "English", "pt-BR": "Português (Brasil)", "es": "Español", "ru": "Русский"}


@functools.lru_cache
def catalog(language: str) -> dict[str, str]:
    if language == "en" or language not in LANGUAGES:
        return {}
    return json.loads((LOCALES / f"{language}.json").read_text("utf-8"))


def translate(message: str, language: str = "en", **values) -> str:
    text = catalog(language).get(message, message)
    values = {k: v.translated(language) if isinstance(v, UserError) else v for k, v in values.items()}
    return text.format(**values) if values else text


class UserError(Exception):
    """A problem the person can fix. The message is shown as is, in their language."""

    def __init__(self, message: str, hint: UserError | None = None, **values):
        super().__init__(message)
        self.message, self.hint, self.values = message, hint, values

    def translated(self, language: str) -> str:
        text = translate(self.message, language, **self.values)
        return f"{text} {self.hint.translated(language)}" if self.hint else text

    def __str__(self) -> str:
        return self.translated("en")
