"""Genera y sustituye los tres Excel. Primero se escriben aparte; solo si los tres están bien se cambian."""
import hashlib
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import __version__
from ..core.enums import LinkStatus
from ..core.errors import AppError
from ..core.paths import DataPaths
from ..db.engine import Database
from ..db.models import (Account, Card, Category, ExchangeRate, RecurringExpense, ReportFile, ScheduledPayment, Transaction, Transfer,
                         User)
from ..db.types import utc_now
from ..i18n import translator
from ..reports.content import Builder
from ..reports.data import ReportData
from ..reports.workbook import write
from .budgets import BudgetService
from .categories import category_name
from .finance import FinanceService
from .settings import SettingsService

FILES = {"es": "Finanzas_ES.xlsx", "en": "Finances_EN.xlsx", "zh": "Finances_ZH.xlsx"}
OLD = "Anteriores"
KEEP = 10  # versiones anteriores que se conservan


@dataclass
class ReportResult:
    folder: Path
    hashes: dict[str, str]
    previous: Path | None  # dónde se han guardado los anteriores


class ReportService:
    def __init__(self, db: Database, paths: DataPaths, settings: SettingsService, finance: FinanceService, budgets: BudgetService):
        self._db, self._paths, self._settings = db, paths, settings
        self._finance, self._budgets = finance, budgets

    @property
    def folder(self) -> Path:
        chosen = self._settings.get("reports_folder")
        return Path(chosen) if chosen else self._paths.root / "reports"

    def set_folder(self, folder: Path) -> None:
        probe = folder / f".pfm-{os.getpid()}"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe.write_bytes(b"")
            probe.unlink()
        except OSError as e:
            raise AppError("error.report_folder") from e
        self._settings.set("reports_folder", str(folder))

    def files(self) -> dict[str, tuple[Path, ReportFile | None]]:
        with self._db.session() as s:
            rows = {r.language: r for r in s.scalars(select(ReportFile))}
        return {language: (self.folder / name, rows.get(language)) for language, name in FILES.items()}

    # --- datos ---------------------------------------------------------------------------
    def data(self, today: date | None = None) -> ReportData:
        """Todo lo que hace falta, leído de una vez."""
        today, snapshot = today or date.today(), self._finance.snapshot("es")
        months = {(y, m) for y, m in snapshot.active} | {(today.year, today.month)}
        with self._db.session() as s:
            categories = s.scalars(select(Category).options(selectinload(Category.translations))).all()
            links = s.scalars(select(Transfer)).all()
            return ReportData(
                when=datetime.now(), today=today, version=__version__, snapshot=snapshot,
                names={language: {c.id: category_name(c, language) for c in categories} for language in FILES},
                transactions=list(s.scalars(select(Transaction).where(Transaction.voided_at.is_(None)).options(
                    selectinload(Transaction.shares)).order_by(Transaction.operation_date.desc(), Transaction.id.desc()))),
                links=[x for x in links if x.status == LinkStatus.CONFIRMED],
                proposed=sum(x.status == LinkStatus.PROPOSED for x in links),
                recurring=list(s.scalars(select(RecurringExpense).order_by(RecurringExpense.concept, RecurringExpense.id))),
                payments=list(s.scalars(select(ScheduledPayment).order_by(ScheduledPayment.due_date, ScheduledPayment.id))),
                budgets=self._budgets.history(snapshot.ledger, months, snapshot.parents),
                accounts=list(s.scalars(select(Account).options(selectinload(Account.holders)).order_by(Account.id))),
                cards={c.id: c for c in s.scalars(select(Card))}, users=list(s.scalars(select(User).order_by(User.id))),
                rates=list(s.scalars(select(ExchangeRate).order_by(ExchangeRate.day.desc()))))

    # --- generación ----------------------------------------------------------------------
    def job(self, today: date | None = None) -> Callable[[], ReportResult]:
        """Lee los datos ahora y devuelve la parte lenta, que no toca la base y puede ir en otro hilo."""
        data, folder = self.data(today), self.folder
        return lambda: _replace(data, folder)

    def store(self, result: ReportResult) -> None:
        with self._db.session() as s:
            for language, digest in result.hashes.items():
                row = s.get(ReportFile, language) or ReportFile(language=language)
                row.path, row.sha256, row.generated_at = str(result.folder / FILES[language]), digest, utc_now()
                s.add(row)

    def update(self, today: date | None = None) -> ReportResult:
        result = self.job(today)()
        self.store(result)
        return result


def _replace(data: ReportData, folder: Path) -> ReportResult:
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise AppError("error.report_folder") from e
    _check_free(folder)
    fresh = {language: folder / f"~{name}.tmp" for language, name in FILES.items()}
    try:
        for language, path in fresh.items():
            write(Builder(data, language, translator(language)).build(), path)
        previous = _keep_previous(folder, data.when)
        _check_free(folder)
        for language, path in fresh.items():
            os.replace(path, folder / FILES[language])
    except PermissionError as e:
        raise AppError("error.report_folder") from e
    finally:
        for path in fresh.values():
            path.unlink(missing_ok=True)
    return ReportResult(folder, {x: hashlib.sha256((folder / n).read_bytes()).hexdigest() for x, n in FILES.items()}, previous)


def _check_free(folder: Path) -> None:
    """Excel bloquea el archivo que tiene abierto. Mejor saberlo antes de cambiar solo alguno."""
    for name in FILES.values():
        if (folder / name).exists():
            try:
                (folder / name).open("r+b").close()
            except PermissionError as e:
                raise AppError("error.report_open", name=name) from e


def _keep_previous(folder: Path, when: datetime) -> Path | None:
    existing = [folder / n for n in FILES.values() if (folder / n).exists()]
    if not existing:
        return None
    target = folder / OLD / f"{when:%Y%m%d-%H%M%S}"
    target.mkdir(parents=True, exist_ok=True)
    for path in existing:
        shutil.copy2(path, target)
    # Solo se retiran carpetas creadas aquí: con ese nombre y nada más que informes dentro.
    ours = sorted(d for d in (folder / OLD).iterdir() if d.is_dir() and len(d.name) == 15 and d.name.replace("-", "").isdigit()
                  and {f.name for f in d.iterdir()} <= set(FILES.values()))
    for old in ours[:-KEEP]:
        shutil.rmtree(old, ignore_errors=True)
    return target
