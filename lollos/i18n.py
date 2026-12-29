"""Lingua dell'app: italiano o inglese.

Nel codice i testi sono in italiano; quando la lingua è l'inglese, t() li cerca nel dizionario di en.py (lato server) e
web/js/en.js (interfaccia). Se manca una traduzione resta l'italiano, e tests/test_lingue.py lo segnala.

Di serie vale la prima lingua, tra quelle preferite del Mac, che l'app conosce; per tutte le altre l'inglese.
Si può scegliere a mano in Impostazioni ("language" in config.json: auto, it, en).
"""
from __future__ import annotations

import os

from . import config
from .en import EN

LANGS = ("it", "en")
_current: str | None = None


def _mac(name: str, fallback: str) -> list[str]:
    try:
        from Foundation import NSLocale
        return [str(x) for x in (NSLocale.preferredLanguages() if name == "languages" else [NSLocale.currentLocale().localeIdentifier()])]
    except Exception:  # noqa: BLE001  (fuori da macOS)
        return [os.environ.get("LANG") or fallback]


def lang() -> str:
    global _current
    if _current is None:
        chosen = config.load().get("language")
        prefs = [p[:2].lower() for p in _mac("languages", "en")]
        _current = chosen if chosen in LANGS else next((p for p in prefs if p in LANGS), "en")
    return _current


def reset() -> None:
    """La lingua è stata cambiata in Impostazioni: alla prossima richiesta si rilegge."""
    global _current
    _current = None


def month_first() -> bool:
    """3/8 è l'8 marzo: solo in inglese e con il Mac impostato sugli Stati Uniti."""
    return lang() == "en" and _mac("locale", "en_GB")[0].split("@")[0].endswith("US")


def t(text: str, **values) -> str:
    """Testo nella lingua dell'app; {nome} viene sostituito con il valore dato."""
    out = EN.get(text, text) if lang() == "en" else text
    return out.format(**values) if values else out
