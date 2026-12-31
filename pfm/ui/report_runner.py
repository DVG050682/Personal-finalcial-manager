import logging

from PySide6.QtCore import QObject, Signal

from ..i18n import tr
from ..services.app import App
from .background import Background
from .common import error_text

log = logging.getLogger(__name__)


class ReportRunner(QObject):
    """Genera los Excel sin congelar la ventana."""

    changed = Signal()
    updated = Signal()  # hay archivos nuevos

    def __init__(self, app: App):
        super().__init__()
        self.app, self._work = app, Background()
        self.message = ""  # resultado de la última vez, para la página de informes
        self.failed = False

    @property
    def running(self) -> bool:
        return self._work.running

    def automatic(self) -> None:
        if self.app.settings.get("reports_auto"):
            self.start()

    def start(self) -> None:
        if self.running:
            return
        try:
            job = self.app.reports.job()
        except Exception as e:
            self._store(None, e)
            return
        self.message, self.failed = tr("reports.running"), False
        self._work.start(job, self._store)
        self.changed.emit()

    def _store(self, result, error) -> None:
        try:
            if error:
                raise error
            self.app.reports.store(result)
            self.failed = False
            self.message = tr("reports.done", folder=result.previous) if result.previous else tr("reports.done_first")
        except Exception as e:
            log.warning("Informes: %s", type(e).__name__, exc_info=e)
            self.failed, self.message = True, error_text(e)
        self.changed.emit()
        if not self.failed:
            self.updated.emit()
