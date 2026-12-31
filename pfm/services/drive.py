"""Une Drive con los informes guardados. Lo único que sale del ordenador son los tres Excel."""
import hashlib
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import ReportFile
from ..db.types import utc_now
from ..drive import oauth
from ..drive.api import Drive
from ..drive.sync import Local, SyncResult, sync
from .reports import FILES, ReportService
from .secrets import get_secret, set_secret
from .settings import SettingsService

CLIENT, TOKEN = "google_client", "google_token"


class DriveState(StrEnum):
    MISSING = "missing"  # el Excel aún no existe
    NEVER = "never"
    PENDING = "pending"
    SYNCED = "synced"


@dataclass
class DriveFile:
    name: str
    state: DriveState
    synced_at: datetime | None
    error: str | None  # clave del último error


class DriveService:
    def __init__(self, db: Database, settings: SettingsService, reports: ReportService):
        self._db, self._settings, self._reports = db, settings, reports

    # --- cuenta --------------------------------------------------------------------------
    def has_client(self) -> bool:
        return bool(get_secret(CLIENT))

    def load_client(self, path: Path) -> None:
        if path.stat().st_size > 100_000:
            raise AppError("error.drive_client")
        client = oauth.Client.from_file(path.read_text("utf-8", errors="replace"))
        self.disconnect()  # el permiso anterior era de otras credenciales
        set_secret(CLIENT, client.to_secret())

    def account(self) -> str:
        """Vacío si no hay ninguna conectada."""
        return self._settings.get("drive_account") if get_secret(TOKEN) else ""

    def _drive(self) -> Drive:
        client, token = oauth.Client.from_secret(get_secret(CLIENT)), get_secret(TOKEN)
        if not client or not token:
            raise AppError("error.drive_expired")
        return Drive(client, token)

    def connect_job(self, pages: tuple[str, str], cancelled: threading.Event) -> Callable[[], tuple[str, str]]:
        client = oauth.Client.from_secret(get_secret(CLIENT))
        if client is None:
            raise AppError("error.drive_client")

        def job() -> tuple[str, str]:
            token, _ = oauth.authorize(client, pages, cancelled)
            return token, Drive(client, token).account()
        return job

    def store_account(self, answer: tuple[str, str]) -> None:
        set_secret(TOKEN, answer[0])
        self._settings.set("drive_account", answer[1] or "Google")

    def disconnect(self) -> None:
        """Lo que ya está en Drive no se toca. Sin conexión también se desconecta aquí."""
        if token := get_secret(TOKEN):
            try:
                oauth.revoke(token)
            except AppError:
                pass
        set_secret(TOKEN, "")
        self._settings.set("drive_account", "")
        self._settings.set("drive_auto", False)

    # --- informes ------------------------------------------------------------------------
    def files(self) -> list[DriveFile]:
        result = []
        for path, row in self._reports.files().values():
            if not row or not path.exists():
                state = DriveState.MISSING
            elif not row.synced_at:
                state = DriveState.NEVER
            else:
                state = DriveState.SYNCED if row.synced_at >= row.generated_at else DriveState.PENDING
            result.append(DriveFile(path.name, state, row and row.synced_at, row and row.last_error))
        return result

    def pending(self) -> bool:
        return any(f.state in (DriveState.NEVER, DriveState.PENDING) for f in self.files())

    def sync_job(self, force: bool = False) -> Callable[[], tuple[SyncResult, datetime]]:
        """Lee los archivos ahora; la parte de red puede ir en otro hilo."""
        drive, ready, when = self._drive(), [], utc_now()
        for language, (path, row) in self._reports.files().items():
            if row and path.exists():
                content = path.read_bytes()
                if hashlib.sha256(content).hexdigest() != row.sha256:
                    raise AppError("error.drive_local")
                ready.append(Local(language, path.name, content, row.drive_file_id, row.drive_revision))
        if not ready:
            raise AppError("error.drive_nothing")
        folder, name = self._settings.get("drive_folder_id"), self._settings.get("drive_folder_name")
        return lambda: (sync(drive, ready, folder, name, force), when)

    def store(self, answer: tuple[SyncResult, datetime]) -> None:
        result, when = answer
        self._settings.set("drive_folder_id", result.folder_id)
        with self._db.session() as s:
            for o in result.outcomes:
                row = s.get(ReportFile, o.language)
                row.last_error = o.error.key if o.error else None
                if not o.error:  # `when` es cuando se leyó: si después se regeneró, queda pendiente
                    row.drive_file_id, row.drive_revision, row.synced_at = o.file_id, o.revision, when

    # --- carpeta -------------------------------------------------------------------------
    def folder_url(self) -> str | None:
        folder = self._settings.get("drive_folder_id")
        return f"https://drive.google.com/drive/folders/{folder}" if folder else None

    def rename_job(self, name: str) -> Callable[[], None]:
        self._settings.set("drive_folder_name", name.strip())
        folder = self._settings.get("drive_folder_id")
        drive = self._drive() if folder else None
        return lambda: drive.rename(folder, name.strip()) if drive else None

    def share_job(self, email: str) -> Callable[[], None]:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise AppError("error.email_invalid")
        folder, drive = self._settings.get("drive_folder_id"), self._drive()
        if not folder:
            raise AppError("error.drive_folder_first")
        return lambda: drive.share(folder, email)

    @staticmethod
    def names(languages: list[str]) -> list[str]:
        return [FILES[x] for x in languages]
