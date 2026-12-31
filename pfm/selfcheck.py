"""Comprobación del programa ya empaquetado, con datos inventados y en una carpeta temporal.

La usa el creador del instalador. No toca los datos del usuario, no guarda claves y no se conecta a ningún sitio.
"""
import ssl
import tempfile
import traceback
from datetime import date
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from . import __version__
from .core.paths import DataPaths, manual_path
from .i18n import LANGUAGES, tr
from .services.app import App
from .services.reports import FILES
from .ui.icon import app_icon
from .ui.main_window import MainWindow, apply_language
from .ui.style import STYLE

STATEMENT = "Fecha;Concepto;Importe;Saldo\n02/01/2026;MERCADONA;-12,50;987,50\n03/01/2026;NOMINA;1.000,00;1.987,50\n05/01/2026;CAFÉ 咖啡;-2,00;1.985,50\n"


def _data(app: App, folder: Path) -> str:
    app.open()
    ana = app.people.save_user("Ana")
    account = app.people.save_account(name="Nómina", type="checking", currency="EUR", holder_ids=[ana], bank="Banco Uno")
    path = folder / "extracto ñ.csv"
    path.write_text(STATEMENT, "utf-8")
    drafts, errors = app.statements.prepare([path])
    assert not errors and len(drafts) == 1, errors
    drafts[0].account_id = account
    app.imports.confirm(app.imports.start(drafts))
    movements = app.movements.search()
    assert sorted(m.amount for m in movements) == [Decimal("-12.5"), Decimal(-2), Decimal(1000)], movements
    assert any(m.category_id for m in movements)
    return f"{len(movements)} movimientos importados"


def _reports(app: App) -> str:
    from openpyxl import load_workbook
    app.reports.update(date(2026, 1, 31))
    sheets = {len(load_workbook(app.reports.folder / name).sheetnames) for name in FILES.values()}
    assert len(sheets) == 1
    return f"3 Excel de {sheets.pop()} hojas"


def _backup(app: App) -> str:
    app.restore(app.backups.create())
    return f"{len(app.movements.search())} movimientos tras restaurar"


def _windows(app: App) -> str:
    qt = QApplication.instance()
    for language in LANGUAGES:
        apply_language(language)
        assert tr("common.save") != "common.save"
        window = MainWindow(app)
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.show()
        for index in range(len(window.PAGES)):
            window.nav.setCurrentRow(index)
            qt.processEvents()
            assert not window.grab().isNull()
        window.close()
    assert not app_icon().isNull()
    return f"{len(MainWindow.PAGES)} páginas en {len(LANGUAGES)} idiomas"


def _manual() -> str:
    for language in LANGUAGES:
        path = manual_path(language)
        assert path.exists() and len(list((path.parent / "img" / language).glob("*.png"))) > 20, path
    return "3 idiomas, con sus imágenes"


def _optional() -> str:
    """Piezas que solo se cargan al usar la IA o Drive."""
    import anthropic
    import keyring
    from .drive import api
    backend = type(keyring.get_keyring()).__module__
    assert backend == "keyring.backends.Windows", backend
    assert ssl.create_default_context().cert_store_stats()["x509_ca"] > 0
    anthropic.Anthropic(api_key="x").close()
    return f"anthropic {anthropic.__version__}, {backend}, {api.API}"


def run(report: Path) -> int:
    qt = QApplication.instance() or QApplication([])
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    lines, failed = [f"Personal Finance Manager {__version__}"], False
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app = App(DataPaths(Path(folder) / "datos ñ"))
        for name, check in (("Datos", lambda: _data(app, Path(folder))), ("Informes", lambda: _reports(app)), ("Copias", lambda: _backup(app)),
                            ("Ventanas", lambda: _windows(app)), ("Manual", _manual), ("Opcionales", _optional)):
            try:
                lines.append(f"[bien] {name}: {check()}")
            except Exception:
                failed = True
                lines.append(f"[MAL] {name}\n{traceback.format_exc()}")
        app.close()
    report.write_text("\n".join(lines) + "\n", "utf-8")
    return int(failed)
