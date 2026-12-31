from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QTimer, QTranslator, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QHBoxLayout, QListWidget, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from ..core.errors import AppError
from ..core.paths import manual_path
from ..i18n import language, set_language, tr
from ..services.app import App
from .accounts_page import AccountsPage
from .ai_runner import AIRunner
from .backups_page import BackupsPage
from .budgets_page import BudgetsPage
from .common import attempt, button
from .categories_page import CategoriesPage
from .classify_page import ClassifyPage
from .analysis_page import AnalysisPage
from .dashboard.page import DashboardPage
from .drive_page import DrivePage
from .drive_runner import DriveRunner
from .home_page import HomePage
from .import_page import ImportPage
from .links_page import LinksPage
from .movements_page import MovementsPage
from .payments_page import PaymentsPage
from .report_runner import ReportRunner
from .reports_page import ReportsPage
from .settings_page import SettingsPage

_QT = {"es": (QLocale.Language.Spanish, "qtbase_es"), "en": (QLocale.Language.English, "qtbase_en"),
       "zh": (QLocale.Language.Chinese, "qtbase_zh_CN")}
_translator: QTranslator | None = None


def apply_language(code: str) -> None:
    """Textos propios, los de Qt («Sí», «No») y el formato de fechas y números."""
    global _translator
    set_language(code)
    lang, file = _QT[language()]
    QLocale.setDefault(QLocale(lang))
    if _translator:
        QApplication.removeTranslator(_translator)
    _translator = QTranslator()
    if _translator.load(file, QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        QApplication.installTranslator(_translator)


class MainWindow(QMainWindow):
    PAGES = (("home", HomePage), ("dashboard", DashboardPage), ("import", ImportPage), ("classify", ClassifyPage), ("movements", MovementsPage),
             ("links", LinksPage), ("payments", PaymentsPage), ("budgets", BudgetsPage), ("analysis", AnalysisPage),
             ("reports", ReportsPage), ("drive", DrivePage), ("accounts", AccountsPage), ("categories", CategoriesPage),
             ("backups", BackupsPage), ("settings", SettingsPage))

    def __init__(self, app: App):
        super().__init__()
        self.app = app
        self.ai = AIRunner(app)
        self.ai.finished.connect(self.on_ai)
        self.reports = ReportRunner(app)
        self.drive = DriveRunner(app, self.reports)
        self.resize(1240, 760)
        self.setMinimumSize(860, 540)
        self.build("dashboard" if app.people.transaction_count() else "home")

    def build(self, page: str) -> None:
        """Crea la ventana en el idioma actual. Se repite al cambiar de idioma o restaurar una copia."""
        self.setWindowTitle(tr("app.title"))
        self.nav, self.stack = QListWidget(), QStackedWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(210)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.pages, extra = {}, {"reports": (self.reports,), "drive": (self.drive,)}
        for name, factory in self.PAGES:
            self.pages[name] = factory(self.app, *extra.get(name, ()))
            self.nav.addItem(tr(f"nav.{name}"))
            self.stack.addWidget(self.pages[name])
        # Con un temporizador: la página que avisa no puede destruirse mientras atiende su propio botón.
        self.pages["settings"].language_changed.connect(lambda: QTimer.singleShot(0, lambda: self.reload("settings")))
        self.pages["backups"].restored.connect(lambda: QTimer.singleShot(0, lambda: self.reload("backups")))
        self.pages["import"].started.connect(self.ai.start)
        self.pages["import"].review.confirmed.connect(self.reports.automatic)
        self.pages["classify"].ask_ai.connect(self.ai.start)
        self.nav.currentRowChanged.connect(self.show_page)
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        side = QVBoxLayout()
        side.setSpacing(0)
        side.addWidget(self.nav, 1)
        self.manual = button(tr("nav.manual"), lambda: attempt(self, self.open_manual))
        self.manual.setObjectName("manual")
        side.addWidget(self.manual)
        layout.addLayout(side)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.nav.setCurrentRow([n for n, _ in self.PAGES].index(page))

    @staticmethod
    def open_manual() -> None:
        path = manual_path(language())
        if not path.exists():
            raise AppError("error.manual_missing")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.stack.currentWidget().refresh()

    def on_ai(self, count: int, error: str) -> None:
        """La consulta termina cuando termina: se refresca la página en la que esté el usuario."""
        self.pages["classify"].show_result(count, error)
        page = self.stack.currentWidget()
        if page is self.pages["classify"] or (page is self.pages["import"] and count):
            page.refresh()

    def reload(self, page: str) -> None:
        apply_language(self.app.settings.get("language"))
        self.build(page)
