"""Dónde se guardan los datos: fuera de la carpeta del programa."""
import os
from dataclasses import dataclass
from pathlib import Path

ENV_VAR = "PFM_DATA_DIR"
PROGRAM = Path(__file__).resolve().parents[2]  # el proyecto o, ya instalado, la carpeta «_internal»


def manual_path(language: str) -> Path:
    return PROGRAM / "docs" / "manual" / f"{language}.html"


def default_data_dir() -> Path:
    if custom := os.environ.get(ENV_VAR):
        return Path(custom)
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "PersonalFinanceManager"


@dataclass(frozen=True)
class DataPaths:
    root: Path

    @property
    def database(self) -> Path:
        return self.root / "finance.sqlite"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def lock(self) -> Path:
        return self.root / "app.lock"

    def create(self) -> None:
        for folder in (self.root, self.backups, self.logs):
            folder.mkdir(parents=True, exist_ok=True)
