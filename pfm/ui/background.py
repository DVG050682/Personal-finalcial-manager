"""Trabajo lento en otro hilo, para no congelar la ventana. La base de datos se usa siempre en el de la interfaz."""
import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal


class Background(QObject):
    _ended = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.running = False
        self._done: Callable | None = None
        self._ended.connect(self._finish)

    def start(self, job: Callable[[], object], done: Callable[[object, Exception | None], object]) -> None:
        """Al acabar llama a `done(resultado, error)` en el hilo de la interfaz."""
        self.running, self._done = True, done
        # «daemon»: cerrar el programa no espera.
        threading.Thread(target=self._work, args=(job,), daemon=True).start()

    def _work(self, job: Callable[[], object]) -> None:
        result = error = None
        try:
            result = job()
        except Exception as e:
            error = e
        try:
            self._ended.emit(result, error)
        except RuntimeError:  # la ventana ya no existe
            pass

    def _finish(self, result, error) -> None:
        self.running = False
        self._done(result, error)
