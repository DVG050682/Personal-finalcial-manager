"""Ajustes generales, con valor por defecto y validación."""
from typing import Any

from ..classification.ai import MODELS
from ..core.currencies import CURRENCIES
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import Setting
from ..db.seed import LANGUAGES

DEFAULTS: dict[str, Any] = {"language": "es", "currency": "EUR", "backup_keep": 30, "ai_enabled": False,
                            "ai_model": MODELS[0], "ai_confidence": 80, "reports_folder": "",
                            "reports_auto": True, "drive_account": "", "drive_folder_id": "",
                            "drive_folder_name": "Finanzas", "drive_auto": False}
VALID = {
    "language": lambda v: v in LANGUAGES,
    "currency": lambda v: v in CURRENCIES,
    "backup_keep": lambda v: type(v) is int and 5 <= v <= 365,
    "ai_enabled": lambda v: type(v) is bool,
    "reports_folder": lambda v: isinstance(v, str) and len(v) < 1000,
    "reports_auto": lambda v: type(v) is bool,
    "drive_account": lambda v: isinstance(v, str) and len(v) < 320,
    "drive_folder_id": lambda v: isinstance(v, str) and len(v) < 200,
    "drive_folder_name": lambda v: isinstance(v, str) and 0 < len(v.strip()) <= 100,
    "drive_auto": lambda v: type(v) is bool,
    "ai_model": lambda v: v in MODELS,
    "ai_confidence": lambda v: type(v) is int and 50 <= v <= 100,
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
