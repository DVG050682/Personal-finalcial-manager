"""Ajustes generales, con valor por defecto y validación."""
from typing import Any

from ..core.currencies import CURRENCIES
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import Setting
from ..db.seed import LANGUAGES

DEFAULTS: dict[str, Any] = {"language": "es", "currency": "EUR", "backup_keep": 30}
VALID = {
    "language": lambda v: v in LANGUAGES,
    "currency": lambda v: v in CURRENCIES,
    "backup_keep": lambda v: type(v) is int and 5 <= v <= 365,
}


class SettingsService:
    def __init__(self, db: Database):
        self._db = db

    def get(self, key: str) -> Any:
        with self._db.session() as s:
            row = s.get(Setting, key)
            return DEFAULTS[key] if row is None else row.value

    def is_set(self, key: str) -> bool:
        with self._db.session() as s:
            return s.get(Setting, key) is not None

    def set(self, key: str, value: Any) -> None:
        if not VALID[key](value):
            raise AppError("error.setting_invalid")
        with self._db.session() as s:
            if row := s.get(Setting, key):
                row.value = value
            else:
                s.add(Setting(key=key, value=value))
