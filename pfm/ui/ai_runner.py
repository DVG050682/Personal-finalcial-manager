import logging
import threading

from PySide6.QtCore import QObject, Signal

from ..core.errors import AppError
from ..i18n import language, tr
from ..services.app import App
from .common import error_text

log = logging.getLogger(__name__)


class AIRunner(QObject):
    """Consulta a la IA sin congelar la ventana. Solo la llamada de red va en otro hilo; la base, siempre en este."""

    finished = Signal(int, str)  # movimientos clasificados y, si lo hubo, el error
    _answered = Signal(object, object)

    def __init__(self, app: App):
        super().__init__()
        self.app, self.running = app, False
        self._answered.connect(self._store)

    def start(self) -> None:
        if self.running:
            return
        try:
            job = self.app.classification.ai_job(language()) if self.app.classification.ai_enabled() else None
        except AppError as e:
            self.finished.emit(0, error_text(e))
            return
        if job is None:
            self.finished.emit(0, "")
            return
        self.running = True
        # «daemon»: cerrar el programa no espera a la respuesta.
        threading.Thread(target=self._work, args=(job,), daemon=True).start()

    def _work(self, job) -> None:
        try:
            self._answered.emit(job(), None)
        except Exception as e:
            self._answered.emit([], e)

    def _store(self, answers, error) -> None:
        self.running = False
        count = 0
        try:
            if error:
                raise error
            count = self.app.classification.store_answers(answers)
            message = ""
        except Exception as e:
            log.warning("Consulta a la IA: %s", e.key if isinstance(e, AppError) else type(e).__name__)
            message = tr("classify.ai_failed", reason=error_text(e))
        self.finished.emit(count, message)
