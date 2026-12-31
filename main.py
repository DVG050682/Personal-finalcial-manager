"""Arranque de la aplicación."""
import ctypes
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QLocale, QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from pfm.core.errors import AppError
from pfm.core.paths import DataPaths, default_data_dir
from pfm.i18n import language, tr
from pfm.services.app import App
from pfm.ui import common
from pfm.ui.icon import app_icon
from pfm.ui.main_window import MainWindow, apply_language
from pfm.ui.style import STYLE

MUTEX = "PersonalFinanceManagerDVG"
SELF_CHECK = "--self-check"


def start_logging(paths: DataPaths) -> None:
    handler = RotatingFileHandler(paths.logs / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("alembic").setLevel(logging.WARNING)
    common.log_folder = str(paths.logs)


def open_or_restore(app: App) -> bool:
    """Abre los datos. Si están dañados, ofrece la copia más reciente."""
    try:
        app.open()
        return True
    except Exception as e:
        backups = app.backups.list()
        if not (isinstance(e, AppError) and e.key == "error.db_damaged" and backups):
            common.show_error(None, e)
            return False
        question = f"{common.error_text(e)}\n\n{tr('start.offer_restore', when=common.format_datetime(backups[0].created_at))}"
        if QMessageBox.question(None, tr("app.title"), question) != QMessageBox.StandardButton.Yes:
            return False
    try:
        app.restore(backups[0].path)
        return True
    except Exception as e:
        common.show_error(None, e)
        return False


def claim_mutex() -> object:
    """Marca con la que el instalador sabe que el programa está abierto."""
    return ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX) if sys.platform == "win32" else None


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == SELF_CHECK:
        from pfm.selfcheck import run
        return run(Path(sys.argv[2]))
    _mutex = claim_mutex()
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    qt.setWindowIcon(app_icon())
    apply_language(QLocale.system().name()[:2])  # el de Windows, hasta que se elija otro
    paths = DataPaths(default_data_dir())
    try:
        paths.create()
        start_logging(paths)
    except OSError as e:
        common.show_error(None, e)
        return 1
    lock = QLockFile(str(paths.lock))
    lock.setStaleLockTime(0)  # solo caduca si el proceso que lo creó ya no existe
    if not lock.tryLock(100):
        QMessageBox.information(None, tr("app.title"), tr("start.already_open"))
        return 1
    sys.excepthook = lambda _type, error, _trace: common.show_error(QApplication.activeWindow(), error)

    app = App(paths)
    try:
        if not open_or_restore(app):
            return 1
        if app.settings.is_set("language"):
            apply_language(app.settings.get("language"))
        else:
            app.settings.set("language", language())
        window = MainWindow(app)
        window.show()
        window.drive.automatic()  # lo que quedara sin subir la última vez
        return qt.exec()
    finally:
        app.close()
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
