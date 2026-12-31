"""Textos de la interfaz: tr("clave", dato=valor). Cada idioma es un archivo JSON en `locales`."""
import json
from collections.abc import Callable
from functools import cache
from pathlib import Path

LANGUAGES = {"es": "Español", "en": "English", "zh": "简体中文"}
_current = "es"


@cache
def texts(language: str) -> dict[str, str]:
    return json.loads((Path(__file__).parent / "locales" / f"{language}.json").read_text("utf-8"))


def set_language(code: str) -> None:
    """Un código desconocido deja el español."""
    global _current
    _current = code if code in LANGUAGES else "es"


def language() -> str:
    return _current


def tr(key: str, **params) -> str:
    return translator(_current)(key, **params)


def translator(code: str) -> Callable[..., str]:
    """`tr` en un idioma concreto, para los informes."""
    def translate(key: str, **params) -> str:
        text = texts(code).get(key) or texts("es").get(key, key)
        return text.format(**params) if params else text
    return translate
