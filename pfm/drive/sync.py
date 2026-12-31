"""Cuándo se sube un informe y cuándo no."""
import hashlib
from dataclasses import dataclass, field

from ..core.errors import AppError
from .api import Drive


@dataclass(frozen=True)
class Local:
    language: str
    name: str
    content: bytes
    file_id: str | None  # el de la última vez
    revision: str | None  # la versión que dejó el programa


@dataclass
class Outcome:
    language: str
    uploaded: bool = False
    file_id: str | None = None
    revision: str | None = None
    error: AppError | None = None


@dataclass
class SyncResult:
    folder_id: str
    outcomes: list[Outcome] = field(default_factory=list)

    @property
    def conflicts(self) -> list[str]:
        return [o.language for o in self.outcomes if o.error and o.error.key == "error.drive_conflict"]


def find_folder(drive: Drive, folder_id: str, name: str) -> str:
    if folder_id and (found := drive.get(folder_id)):
        return found.id
    found = drive.find("folder")
    return found.id if found else drive.create_folder(name)


def sync(drive: Drive, files: list[Local], folder_id: str, folder_name: str, force: bool = False) -> SyncResult:
    """Un fallo en un archivo no impide subir los demás. `force`: el usuario ha aceptado sustituir lo cambiado en Drive."""
    result = SyncResult(find_folder(drive, folder_id, folder_name))
    for local in files:
        try:
            result.outcomes.append(_sync_one(drive, local, result.folder_id, force))
        except AppError as e:
            result.outcomes.append(Outcome(local.language, error=e))
    return result


def _sync_one(drive: Drive, local: Local, folder_id: str, force: bool) -> Outcome:
    digest = hashlib.sha256(local.content).hexdigest()
    remote = (drive.get(local.file_id) if local.file_id else None) or drive.find(local.language, folder_id)
    if remote and remote.sha256 == digest:
        return Outcome(local.language, False, remote.id, remote.revision)
    # Si la versión de Drive no es la que dejó el programa, la ha cambiado alguien u otro ordenador.
    if remote and not force and remote.revision != local.revision:
        return Outcome(local.language, error=AppError("error.drive_conflict"))
    sent = drive.upload(local.content, local.name, local.language, folder_id, remote.id if remote else None)
    if sent.sha256 and sent.sha256 != digest:
        raise AppError("error.drive_check")
    return Outcome(local.language, True, sent.id, sent.revision)
