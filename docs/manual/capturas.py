"""Capturas del manual, de la aplicación real con datos inventados: python docs/manual/capturas.py [es en zh]

Cada idioma se guarda en img/<idioma>. La imagen del Excel la hace excel.py. No usa los datos del usuario ni sus claves, ni se conecta a ningún sitio.
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
os.environ["QT_QPA_PLATFORM"] = "windows"  # el modo sin pantalla no tiene letras

import keyring  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QTabWidget, QWidget  # noqa: E402

_vault: dict[str, str] = {}
keyring.get_password = lambda service, name: _vault.get(name)
keyring.set_password = lambda service, name, value: _vault.update({name: value})

import ejemplo  # noqa: E402

from pfm.core.paths import DataPaths  # noqa: E402
from pfm.services.app import App  # noqa: E402
from pfm.services.classification import AI_KEY  # noqa: E402
from pfm.services.drive import CLIENT, TOKEN  # noqa: E402
from pfm.ui.budgets_page import BudgetDialog  # noqa: E402
from pfm.ui.main_window import MainWindow, apply_language  # noqa: E402
from pfm.ui.movement_dialogs import MovementDialog  # noqa: E402
from pfm.ui.payments_page import RecurringDialog  # noqa: E402
from pfm.ui.rates_dialog import RatesDialog  # noqa: E402
from pfm.ui.statement_dialog import StatementDialog  # noqa: E402
from pfm.ui.style import STYLE  # noqa: E402

SHOWN_FOLDER = r"C:\Users\Ana\AppData\Local\PersonalFinanceManager"


class Camera:
    def __init__(self, qt: QApplication, language: str, root: Path):
        self.qt, self.root, self.folder = qt, root, HERE / "img" / language
        self.folder.mkdir(parents=True, exist_ok=True)

    def shot(self, widget: QWidget, name: str, height: int | None = None) -> None:
        for field in widget.findChildren(QLineEdit):  # la carpeta temporal no le dice nada a nadie
            if str(self.root) in field.text():
                field.setText(field.text().replace(str(self.root), SHOWN_FOLDER))
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        widget.show()
        self.qt.processEvents()
        image = widget.grab()
        if height:
            image = image.copy(0, 0, image.width(), min(height, image.height()))
        image.save(str(self.folder / f"{name}.png"))


def capture(qt: QApplication, language: str, folder: Path) -> None:
    apply_language(language)
    _vault.clear()
    empty = App(DataPaths(folder / "vacia"))
    empty.open()
    cam = Camera(qt, language, folder / "datos")
    window = MainWindow(empty)
    window.resize(1180, 760)
    cam.shot(window, "inicio", 480)
    window.close()
    empty.close()

    app, account = ejemplo.build(folder / "datos", language)
    _vault.update({CLIENT: '{"client_id": "x", "client_secret": "y"}', TOKEN: "x", AI_KEY: "x"})
    app.settings.set("drive_account", "ana@example.com")
    window = MainWindow(app)
    window.resize(1180, 760)

    def go(name: str):
        window.nav.setCurrentRow([n for n, _ in window.PAGES].index(name))
        return window.pages[name]

    cam.shot(window, "panel")
    board = go("dashboard")
    board.scroll.verticalScrollBar().setValue(620)
    cam.shot(window, "panel-detalle")
    board.pick_category(board.categories.chart.bars[1].key)
    board.scroll.verticalScrollBar().setValue(330)
    cam.shot(window, "panel-categoria")

    people = go("accounts")
    people.findChild(QTabWidget).setCurrentIndex(1)
    cam.shot(window, "cuentas", 460)
    classify = go("classify")
    classify.table.selectRow(0)
    cam.shot(window, "clasificar", 460)
    movements = go("movements")
    cam.shot(window, "movimientos", 640)
    annual = next(m for m in app.movements.search(text="SEGURO HOGAR"))
    cam.shot(MovementDialog(movements, app, annual), "movimiento")
    go("links")
    cam.shot(window, "vinculos", 460)
    payments = go("payments")
    cam.shot(window, "calendario", 520)
    payments.findChild(QTabWidget).setCurrentIndex(1)
    cam.shot(window, "recurrentes", 420)
    cam.shot(RecurringDialog(payments, app, None), "recurrente")
    budgets = go("budgets")
    last = max(app.finance.snapshot(language).active)
    budgets.year.setCurrentIndex(budgets.year.findData(last[0]))
    budgets.month.setCurrentIndex(last[1] - 1)
    budgets.show_data()
    cam.shot(window, "presupuestos", 480)
    cam.shot(BudgetDialog(budgets, app), "presupuesto")
    analysis = go("analysis")
    cam.shot(window, "analisis")
    analysis.tabs.setCurrentIndex(1)
    cam.shot(window, "comparar")
    app.reports.update()
    go("reports")
    cam.shot(window, "informes", 520)
    go("drive")
    cam.shot(window, "drive", 540)
    go("categories")
    cam.shot(window, "categorias", 560)
    app.backups.create()
    go("backups")
    cam.shot(window, "copias", 400)
    settings = go("settings")
    cam.shot(window, "configuracion")
    cam.shot(RatesDialog(settings, app), "cambios")

    drafts, _ = app.statements.prepare([ejemplo.statement(folder, app)])
    cam.shot(StatementDialog(settings, app, drafts[0]), "formato")
    app.imports.start(drafts)
    go("import")
    cam.shot(window, "revision")
    window.close()
    app.close()


def main() -> None:
    qt = QApplication([])
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    for language in sys.argv[1:] or ("es", "en", "zh"):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            capture(qt, language, Path(folder))
        print(language, len(list((HERE / "img" / language).glob("*.png"))))


if __name__ == "__main__":
    main()
