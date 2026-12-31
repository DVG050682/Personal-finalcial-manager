"""Consulta de los movimientos guardados."""
from sqlalchemy import extract, select

from ..db.engine import Database
from ..db.models import ImportFile, Transaction, TransactionSource
from ..importing.values import normalize


class MovementService:
    def __init__(self, db: Database):
        self._db = db

    def years(self) -> list[int]:
        year = extract("year", Transaction.operation_date)
        with self._db.session() as s:
            return list(s.scalars(select(year).distinct().order_by(year.desc())))

    def search(self, year: int | None = None, account_id: int | None = None, text: str = "") -> list[Transaction]:
        query = select(Transaction).where(Transaction.voided_at.is_(None))
        if year:
            query = query.where(extract("year", Transaction.operation_date) == year)
        if account_id:
            query = query.where(Transaction.account_id == account_id)
        if text.strip():
            query = query.where(Transaction.normalized_concept.contains(normalize(text), autoescape=True))
        with self._db.session() as s:
            return list(s.scalars(query.order_by(Transaction.operation_date.desc(), Transaction.id.desc())))

    def sources(self, transaction_id: int) -> list[tuple[str, str]]:
        """Documentos donde aparece: (nombre, hoja y fila)."""
        with self._db.session() as s:
            return [tuple(r) for r in s.execute(
                select(ImportFile.original_name, TransactionSource.source_locator)
                .join(ImportFile, TransactionSource.import_file_id == ImportFile.id)
                .where(TransactionSource.transaction_id == transaction_id).order_by(TransactionSource.id))]
