import logging
import threading

from PySide6.QtCore import QObject, Signal

from ..core.errors import AppError
from ..i18n import tr
from ..services.app import App
from .background import Background
from .common import error_text
from .report_runner import ReportRunner

log = logging.getLogger(__name__)


class DriveRunner(QObject):
    """Conecta y sube sin congelar la ventana. Una cosa cada vez."""

    changed = Signal()
    conflict = Signal(list)  # nombres de los archivos que alguien ha cambiado en Drive

    def __init__(self, app: App, reports: ReportRunner):
        super().__init__()
        self.app, self.reports, self._work = app, reports, Background()
        self.message, self.failed, self.connecting = "", False, False
        self._cancelled = threading.Event()
        reports.updated.connect(self.automatic)

    @property
    def running(self) -> bool:
        return self._work.running

    def _start(self, prepare, waiting: str, done) -> None:
        if self.running:
            return
        try:
            job = prepare()
        except Exception as e:
            self._fail(e)
            return
        self.message, self.failed = tr(waiting), False

        def finish(result, error) -> None:
            self.connecting = False
            try:
                if error:
                    raise error
                done(result)
            except Exception as e:
                self._fail(e)
                return
            self.changed.emit()
        self._work.start(job, finish)
        self.changed.emit()

    def _fail(self, error: Exception) -> None:
        log.warning("Drive: %s", error.key if isinstance(error, AppError) else type(error).__name__)
        self.message, self.failed = error_text(error), True
        self.changed.emit()

    def connect_account(self) -> None:
        self._cancelled.clear()
        self.connecting = not self.running

        def done(answer) -> None:
            self.app.drive.store_account(answer)
            self.message = ""
        self._start(lambda: self.app.drive.connect_job((tr("drive.browser_ok"), tr("drive.browser_no")), self._cancelled),
                    "drive.waiting", done)
        self.connecting = self.running and self.connecting

    def cancel(self) -> None:
        self._cancelled.set()

    def automatic(self) -> None:
        """Tras actualizar los informes o al arrancar, si quedó algo sin subir."""
        try:
            wanted = self.app.settings.get("drive_auto") and self.app.drive.account() and self.app.drive.pending()
        except AppError:  # el Administrador de credenciales no responde
            return
        if wanted:
            self.sync(asked=False)

    def sync(self, force: bool = False, asked: bool = True) -> None:
        if self.reports.running:  # al terminar se podrá subir la versión nueva
            return

        def done(answer) -> None:
            self.app.drive.store(answer)
            result = answer[0]
            errors = [o for o in result.outcomes if o.error]
            sent = sum(o.uploaded for o in result.outcomes)
            self.failed = bool(errors)
            self.message = tr("drive.failed") if errors else tr("drive.done", count=sent, same=len(result.outcomes) - sent)
            if result.conflicts and asked:
                self.conflict.emit(self.app.drive.names(result.conflicts))
        self._start(lambda: self.app.drive.sync_job(force), "drive.syncing", done)

    def rename(self, name: str) -> None:
        self._start(lambda: self.app.drive.rename_job(name), "drive.syncing", lambda _: setattr(self, "message", tr("settings.saved")))

    def share(self, email: str) -> None:
        self._start(lambda: self.app.drive.share_job(email), "drive.sharing",
                    lambda _: setattr(self, "message", tr("drive.share_done", email=email)))
