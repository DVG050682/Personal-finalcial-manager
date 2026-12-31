"""Arranque: abre la base de datos, la actualiza y reúne los servicios."""
import logging
from pathlib import Path

from ..core.paths import DataPaths
from ..db import migrate
from ..db.engine import Database
from ..db.seed import seed_categories
from ..db.seed_rules import seed_rules
from .backups import MIGRATION, BackupService, check_database
from .budgets import BudgetService
from .calendar import CalendarService
from .categories import CategoryService
from .classification import ClassificationService
from .drive import DriveService
from .finance import FinanceService
from .imports import ImportService
from .links import LinkService
from .movements import MovementService
from .people import PeopleService
from .rates import RateService
from .recurring import RecurringService
from .reports import ReportService
from .settings import SettingsService
from .statements import StatementService

log = logging.getLogger(__name__)


class App:
    def __init__(self, paths: DataPaths):
        self.paths = paths
        self.backups = BackupService(paths)
        self.db: Database | None = None
        self.backup_failed = False  # la interfaz lo avisa

    def open(self) -> None:
        """Error si la base está dañada o es de una versión más nueva; en ese caso no se modifica."""
        self.paths.create()
        revision = check_database(self.paths.database) if self.paths.database.exists() else None
        if revision is not None and revision != migrate.head_revision():
            self.backups.create(MIGRATION)
        db = Database(self.paths.database)
        try:
            migrate.upgrade(db.engine)
            with db.session() as s:
                seed_categories(s)
                seed_rules(s)
        except BaseException:
            db.close()
            raise
        self.db = db
        self.settings = SettingsService(db)
        self.people = PeopleService(db)
        self.categories = CategoryService(db)
        self.classification = ClassificationService(db, self.settings)
        self.links = LinkService(db)
        self.movements = MovementService(db, self.links)
        self.recurring = RecurringService(db)
        self.rates = RateService(db, self.settings)
        self.budgets = BudgetService(db, self.settings)
        self.calendar = CalendarService(db, self.recurring, self.movements)
        self.finance = FinanceService(db, self.settings)
        self.reports = ReportService(db, self.paths, self.settings, self.finance, self.budgets)
        self.drive = DriveService(db, self.settings, self.reports)
        self.statements = StatementService(db)
        self.imports = ImportService(db, self.backups, self.statements, self.classification, self.connect)
        self.recurring.sync()
        if revision is not None:
            try:
                self.backups.daily(self.settings.get("backup_keep"))
            except Exception:  # sin espacio, por ejemplo: no debe impedir usar el programa
                self.backup_failed = True
                log.exception("No se pudo hacer la copia automática")

    def connect(self) -> None:
        """Relaciona los movimientos nuevos entre sí y con los pagos previstos."""
        self.links.detect()
        self.recurring.sync()

    def restore(self, backup: Path) -> Path | None:
        """Restaura y vuelve a abrir. Si la copia no sirve, sigue abierta la base actual."""
        self.close()
        try:
            return self.backups.restore(backup)
        finally:
            self.open()

    def close(self) -> None:
        if self.db:
            self.db.close()
            self.db = None
