"""Todos los modelos, para que `Base.metadata` esté completo al importar este paquete."""
from .accounts import Account, Bank, Card, User, account_holders
from .base import Base
from .classification import (AIClassificationCache, Category, CategoryTranslation, ClassificationRule, Merchant,
                             MerchantAlias)
from .imports import BankProfile, ImportBatch, ImportFile, StagedTransaction
from .ledger import Transaction, TransactionShare, TransactionSource, Transfer
from .planning import Budget, BudgetAlert, RecurringExpense, ScheduledPayment
from .system import AuditLog, ExchangeRate, ReportFile, Setting

__all__ = [
    "AIClassificationCache", "Account", "AuditLog", "Bank", "BankProfile", "Base", "Budget", "BudgetAlert", "Card",
    "Category", "CategoryTranslation", "ClassificationRule", "ExchangeRate", "ImportBatch", "ImportFile", "Merchant",
    "MerchantAlias", "RecurringExpense", "ReportFile", "ScheduledPayment", "Setting", "StagedTransaction",
    "Transaction", "TransactionShare", "TransactionSource", "Transfer", "User", "account_holders",
]
