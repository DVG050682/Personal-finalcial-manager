"""Esquema inicial.

Revision ID: 0001
Revises: 
"""
import sqlalchemy as sa
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('audit_log',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.Column('entity', sa.String(length=60), nullable=False),
    sa.Column('entity_id', sa.String(length=80), nullable=False),
    sa.Column('action', sa.Enum('create', 'update', 'delete', name='action', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('changes', sa.JSON(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_log'))
    )
    with op.batch_alter_table('audit_log', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_audit_log_at'), ['at'], unique=False)
        batch_op.create_index('ix_audit_log_entity', ['entity', 'entity_id'], unique=False)

    op.create_table('banks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_banks')),
    sa.UniqueConstraint('name', name=op.f('uq_banks_name'))
    )
    op.create_table('categories',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=80), nullable=False),
    sa.Column('parent_id', sa.Integer(), nullable=True),
    sa.Column('kind', sa.Enum('expense', 'income', name='kind', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('is_system', sa.Boolean(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint('parent_id IS NULL OR parent_id <> id', name=op.f('ck_categories_parent')),
    sa.ForeignKeyConstraint(['parent_id'], ['categories.id'], name=op.f('fk_categories_parent_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_categories')),
    sa.UniqueConstraint('code', name=op.f('uq_categories_code'))
    )
    with op.batch_alter_table('categories', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_categories_parent_id'), ['parent_id'], unique=False)

    op.create_table('exchange_rates',
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('base', sa.String(length=3), nullable=False),
    sa.Column('quote', sa.String(length=3), nullable=False),
    sa.Column('rate', sa.BigInteger(), nullable=False),
    sa.CheckConstraint('rate > 0', name=op.f('ck_exchange_rates_rate')),
    sa.PrimaryKeyConstraint('day', 'base', 'quote', name=op.f('pk_exchange_rates'))
    )
    op.create_table('import_batches',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('mode', sa.Enum('historical', 'monthly', name='mode', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('status', sa.Enum('reading', 'review', 'confirmed', 'cancelled', 'failed', name='status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('finished_at', sa.DateTime(), nullable=True),
    sa.Column('summary', sa.JSON(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_import_batches'))
    )
    with op.batch_alter_table('import_batches', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_import_batches_status'), ['status'], unique=False)

    op.create_table('report_files',
    sa.Column('language', sa.String(length=5), nullable=False),
    sa.Column('path', sa.String(length=1024), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=True),
    sa.Column('generated_at', sa.DateTime(), nullable=True),
    sa.Column('drive_file_id', sa.String(length=120), nullable=True),
    sa.Column('drive_revision', sa.String(length=120), nullable=True),
    sa.Column('synced_at', sa.DateTime(), nullable=True),
    sa.Column('last_error', sa.String(length=500), nullable=True),
    sa.PrimaryKeyConstraint('language', name=op.f('pk_report_files'))
    )
    op.create_table('settings',
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('value', sa.JSON(), nullable=False),
    sa.PrimaryKeyConstraint('key', name=op.f('pk_settings'))
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('name', name=op.f('uq_users_name'))
    )
    op.create_table('accounts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('bank_id', sa.Integer(), nullable=True),
    sa.Column('type', sa.Enum('checking', 'savings', 'cash', 'investment', 'other', name='type', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('iban_hash', sa.String(length=64), nullable=True),
    sa.Column('iban_last4', sa.String(length=4), nullable=True),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint('length(currency) = 3', name=op.f('ck_accounts_currency')),
    sa.ForeignKeyConstraint(['bank_id'], ['banks.id'], name=op.f('fk_accounts_bank_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_accounts')),
    sa.UniqueConstraint('iban_hash', name=op.f('uq_accounts_iban_hash')),
    sa.UniqueConstraint('name', name=op.f('uq_accounts_name'))
    )
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_accounts_bank_id'), ['bank_id'], unique=False)

    op.create_table('ai_classification_cache',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('concept', sa.String(length=500), nullable=False),
    sa.Column('provider', sa.String(length=40), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=False),
    sa.Column('taxonomy_hash', sa.String(length=64), nullable=False),
    sa.Column('status', sa.Enum('identified', 'ambiguous', 'unknown', name='status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=True),
    sa.Column('merchant_name', sa.String(length=120), nullable=True),
    sa.Column('confidence', sa.BigInteger(), nullable=True),
    sa.Column('reason', sa.String(length=500), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_ai_classification_cache_category_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_classification_cache')),
    sa.UniqueConstraint('concept', 'provider', 'model', 'taxonomy_hash', name=op.f('uq_ai_classification_cache_concept_provider_model_taxonomy_hash'))
    )
    with op.batch_alter_table('ai_classification_cache', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_ai_classification_cache_category_id'), ['category_id'], unique=False)

    op.create_table('bank_profiles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('bank_id', sa.Integer(), nullable=True),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('format', sa.Enum('pdf', 'xlsx', 'xls', 'csv', 'ods', 'txt', name='format', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('signature', sa.String(length=64), nullable=True),
    sa.Column('mapping', sa.JSON(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['bank_id'], ['banks.id'], name=op.f('fk_bank_profiles_bank_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bank_profiles')),
    sa.UniqueConstraint('name', 'version', name=op.f('uq_bank_profiles_name_version'))
    )
    with op.batch_alter_table('bank_profiles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_bank_profiles_bank_id'), ['bank_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_bank_profiles_signature'), ['signature'], unique=False)

    op.create_table('budgets',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=True),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('period', sa.Enum('monthly', 'annual', name='period', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('amount', sa.BigInteger(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('valid_from', sa.Date(), nullable=False),
    sa.Column('valid_to', sa.Date(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("typeof(amount) = 'integer' AND amount >= 0", name=op.f('ck_budgets_amount')),
    sa.CheckConstraint('valid_to IS NULL OR valid_to >= valid_from', name=op.f('ck_budgets_dates')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_budgets_category_id')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_budgets_user_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_budgets'))
    )
    with op.batch_alter_table('budgets', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_budgets_category_id'), ['category_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_budgets_user_id'), ['user_id'], unique=False)

    op.create_table('category_translations',
    sa.Column('category_id', sa.Integer(), nullable=False),
    sa.Column('language', sa.String(length=5), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_category_translations_category_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('category_id', 'language', name=op.f('pk_category_translations'))
    )
    op.create_table('merchants',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('default_category_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['default_category_id'], ['categories.id'], name=op.f('fk_merchants_default_category_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_merchants')),
    sa.UniqueConstraint('name', name=op.f('uq_merchants_name'))
    )
    with op.batch_alter_table('merchants', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_merchants_default_category_id'), ['default_category_id'], unique=False)

    op.create_table('account_holders',
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_account_holders_account_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_account_holders_user_id')),
    sa.PrimaryKeyConstraint('account_id', 'user_id', name=op.f('pk_account_holders'))
    )
    with op.batch_alter_table('account_holders', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_account_holders_user_id'), ['user_id'], unique=False)

    op.create_table('budget_alerts',
    sa.Column('budget_id', sa.Integer(), nullable=False),
    sa.Column('threshold', sa.Integer(), nullable=False),
    sa.CheckConstraint('threshold > 0', name=op.f('ck_budget_alerts_threshold')),
    sa.ForeignKeyConstraint(['budget_id'], ['budgets.id'], name=op.f('fk_budget_alerts_budget_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('budget_id', 'threshold', name=op.f('pk_budget_alerts'))
    )
    op.create_table('cards',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('bank_id', sa.Integer(), nullable=True),
    sa.Column('type', sa.Enum('credit', 'debit', 'prepaid', name='type', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('holder_id', sa.Integer(), nullable=False),
    sa.Column('last4', sa.String(length=4), nullable=True),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("last4 IS NULL OR (length(last4) = 4 AND last4 NOT GLOB '*[^0-9]*')", name=op.f('ck_cards_last4')),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_cards_account_id')),
    sa.ForeignKeyConstraint(['bank_id'], ['banks.id'], name=op.f('fk_cards_bank_id')),
    sa.ForeignKeyConstraint(['holder_id'], ['users.id'], name=op.f('fk_cards_holder_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cards')),
    sa.UniqueConstraint('name', name=op.f('uq_cards_name'))
    )
    with op.batch_alter_table('cards', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_cards_account_id'), ['account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cards_bank_id'), ['bank_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cards_holder_id'), ['holder_id'], unique=False)

    op.create_table('classification_rules',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('match', sa.Enum('exact', 'keyword', 'regex', 'merchant', name='match', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('pattern', sa.String(length=500), nullable=True),
    sa.Column('match_merchant_id', sa.Integer(), nullable=True),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('category_id', sa.Integer(), nullable=False),
    sa.Column('merchant_id', sa.Integer(), nullable=True),
    sa.Column('transaction_type', sa.Enum('expense', 'income', 'transfer', 'card_payment', 'savings', 'cash_withdrawal', 'refund', name='transaction_type', native_enum=False, create_constraint=True, length=20), nullable=True),
    sa.Column('origin', sa.Enum('system', 'user', 'learned', name='origin', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('priority', sa.Integer(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("(match = 'merchant' AND match_merchant_id IS NOT NULL) OR (match <> 'merchant' AND pattern IS NOT NULL)", name=op.f('ck_classification_rules_target')),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_classification_rules_account_id')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_classification_rules_category_id')),
    sa.ForeignKeyConstraint(['match_merchant_id'], ['merchants.id'], name=op.f('fk_classification_rules_match_merchant_id')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], name=op.f('fk_classification_rules_merchant_id')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_classification_rules_user_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_classification_rules'))
    )
    with op.batch_alter_table('classification_rules', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_classification_rules_category_id'), ['category_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_classification_rules_match_merchant_id'), ['match_merchant_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_classification_rules_pattern'), ['pattern'], unique=False)

    op.create_table('merchant_aliases',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('merchant_id', sa.Integer(), nullable=False),
    sa.Column('normalized_concept', sa.String(length=500), nullable=False),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], name=op.f('fk_merchant_aliases_merchant_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_merchant_aliases')),
    sa.UniqueConstraint('normalized_concept', name=op.f('uq_merchant_aliases_normalized_concept'))
    )
    with op.batch_alter_table('merchant_aliases', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_merchant_aliases_merchant_id'), ['merchant_id'], unique=False)

    op.create_table('import_files',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('batch_id', sa.Integer(), nullable=False),
    sa.Column('original_name', sa.String(length=255), nullable=False),
    sa.Column('source_path', sa.String(length=1024), nullable=False),
    sa.Column('format', sa.Enum('pdf', 'xlsx', 'xls', 'csv', 'ods', 'txt', name='format', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('bank_id', sa.Integer(), nullable=True),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('card_id', sa.Integer(), nullable=True),
    sa.Column('profile_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.Enum('pending', 'read', 'imported', 'error', 'cancelled', name='status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('used_ocr', sa.Boolean(), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('opening_balance', sa.BigInteger(), nullable=True),
    sa.Column('closing_balance', sa.BigInteger(), nullable=True),
    sa.Column('rows_found', sa.Integer(), nullable=False),
    sa.Column('rows_imported', sa.Integer(), nullable=False),
    sa.Column('result', sa.String(length=500), nullable=True),
    sa.Column('imported_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_import_files_account_id')),
    sa.ForeignKeyConstraint(['bank_id'], ['banks.id'], name=op.f('fk_import_files_bank_id')),
    sa.ForeignKeyConstraint(['batch_id'], ['import_batches.id'], name=op.f('fk_import_files_batch_id')),
    sa.ForeignKeyConstraint(['card_id'], ['cards.id'], name=op.f('fk_import_files_card_id')),
    sa.ForeignKeyConstraint(['profile_id'], ['bank_profiles.id'], name=op.f('fk_import_files_profile_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_import_files'))
    )
    with op.batch_alter_table('import_files', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_import_files_batch_id'), ['batch_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_import_files_sha256'), ['sha256'], unique=False)
        batch_op.create_index('uq_import_files_imported_sha256', ['sha256'], unique=True, sqlite_where=sa.text("status = 'imported'"))

    op.create_table('recurring_expenses',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('concept', sa.String(length=200), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=True),
    sa.Column('merchant_id', sa.Integer(), nullable=True),
    sa.Column('amount', sa.BigInteger(), nullable=False),
    sa.Column('amount_is_estimate', sa.Boolean(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('frequency_unit', sa.Enum('week', 'month', 'year', name='frequency_unit', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('frequency_interval', sa.Integer(), nullable=False),
    sa.Column('first_payment_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=True),
    sa.Column('prorate', sa.Boolean(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('card_id', sa.Integer(), nullable=True),
    sa.Column('ownership', sa.Enum('individual', 'joint', 'shared', name='ownership', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("ownership <> 'individual' OR user_id IS NOT NULL", name=op.f('ck_recurring_expenses_individual_user')),
    sa.CheckConstraint("typeof(amount) = 'integer' AND amount >= 0", name=op.f('ck_recurring_expenses_amount')),
    sa.CheckConstraint('end_date IS NULL OR end_date >= first_payment_date', name=op.f('ck_recurring_expenses_dates')),
    sa.CheckConstraint('frequency_interval >= 1', name=op.f('ck_recurring_expenses_interval')),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_recurring_expenses_account_id')),
    sa.ForeignKeyConstraint(['card_id'], ['cards.id'], name=op.f('fk_recurring_expenses_card_id')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_recurring_expenses_category_id')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], name=op.f('fk_recurring_expenses_merchant_id')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_recurring_expenses_user_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_recurring_expenses'))
    )
    with op.batch_alter_table('recurring_expenses', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_recurring_expenses_account_id'), ['account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_recurring_expenses_category_id'), ['category_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_recurring_expenses_merchant_id'), ['merchant_id'], unique=False)

    op.create_table('transactions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('operation_date', sa.Date(), nullable=False),
    sa.Column('booking_date', sa.Date(), nullable=True),
    sa.Column('original_concept', sa.String(length=500), nullable=False),
    sa.Column('normalized_concept', sa.String(length=500), nullable=False),
    sa.Column('amount', sa.BigInteger(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('original_amount', sa.BigInteger(), nullable=True),
    sa.Column('original_currency', sa.String(length=3), nullable=True),
    sa.Column('balance_after', sa.BigInteger(), nullable=True),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('card_id', sa.Integer(), nullable=True),
    sa.Column('ownership', sa.Enum('individual', 'joint', 'shared', name='ownership', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('type', sa.Enum('expense', 'income', 'transfer', 'card_payment', 'savings', 'cash_withdrawal', 'refund', name='type', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=True),
    sa.Column('merchant_id', sa.Integer(), nullable=True),
    sa.Column('classification_status', sa.Enum('pending', 'rule', 'ai', 'user', 'ambiguous', 'unknown', name='classification_status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('classification_confidence', sa.BigInteger(), nullable=True),
    sa.Column('rule_id', sa.Integer(), nullable=True),
    sa.Column('origin', sa.Enum('imported', 'manual', name='origin', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('bank_reference', sa.String(length=120), nullable=True),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('accrual_start', sa.Date(), nullable=True),
    sa.Column('accrual_end', sa.Date(), nullable=True),
    sa.Column('notes', sa.String(length=1000), nullable=True),
    sa.Column('voided_at', sa.DateTime(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("(type <> 'expense' OR amount <= 0) AND (type NOT IN ('income', 'refund') OR amount >= 0)", name=op.f('ck_transactions_amount_sign')),
    sa.CheckConstraint("ownership <> 'individual' OR user_id IS NOT NULL", name=op.f('ck_transactions_individual_user')),
    sa.CheckConstraint("typeof(amount) = 'integer'", name=op.f('ck_transactions_amount_exact')),
    sa.CheckConstraint('(accrual_start IS NULL) = (accrual_end IS NULL) AND (accrual_start IS NULL OR accrual_start <= accrual_end)', name=op.f('ck_transactions_accrual')),
    sa.CheckConstraint('(original_amount IS NULL) = (original_currency IS NULL)', name=op.f('ck_transactions_original_pair')),
    sa.CheckConstraint('length(currency) = 3', name=op.f('ck_transactions_currency')),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_transactions_account_id')),
    sa.ForeignKeyConstraint(['card_id'], ['cards.id'], name=op.f('fk_transactions_card_id')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_transactions_category_id')),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], name=op.f('fk_transactions_merchant_id')),
    sa.ForeignKeyConstraint(['rule_id'], ['classification_rules.id'], name=op.f('fk_transactions_rule_id')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_transactions_user_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_transactions'))
    )
    with op.batch_alter_table('transactions', schema=None) as batch_op:
        batch_op.create_index('ix_transactions_account_date', ['account_id', 'operation_date'], unique=False)
        batch_op.create_index('ix_transactions_bank_reference', ['account_id', 'bank_reference'], unique=False, sqlite_where=sa.text('bank_reference IS NOT NULL'))
        batch_op.create_index(batch_op.f('ix_transactions_card_id'), ['card_id'], unique=False)
        batch_op.create_index('ix_transactions_category_date', ['category_id', 'operation_date'], unique=False)
        batch_op.create_index(batch_op.f('ix_transactions_classification_status'), ['classification_status'], unique=False)
        batch_op.create_index(batch_op.f('ix_transactions_fingerprint'), ['fingerprint'], unique=False)
        batch_op.create_index('ix_transactions_merchant_date', ['merchant_id', 'operation_date'], unique=False)
        batch_op.create_index(batch_op.f('ix_transactions_operation_date'), ['operation_date'], unique=False)
        batch_op.create_index(batch_op.f('ix_transactions_rule_id'), ['rule_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_transactions_type'), ['type'], unique=False)
        batch_op.create_index(batch_op.f('ix_transactions_user_id'), ['user_id'], unique=False)

    op.create_table('scheduled_payments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('recurring_id', sa.Integer(), nullable=True),
    sa.Column('concept', sa.String(length=200), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=False),
    sa.Column('expected_amount', sa.BigInteger(), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=True),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.Enum('forecast', 'pending', 'paid', 'cancelled', name='status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('transaction_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("(status = 'paid') = (transaction_id IS NOT NULL)", name=op.f('ck_scheduled_payments_paid')),
    sa.CheckConstraint("typeof(expected_amount) = 'integer' AND expected_amount >= 0", name=op.f('ck_scheduled_payments_amount')),
    sa.CheckConstraint('(period_start IS NULL) = (period_end IS NULL) AND (period_start IS NULL OR period_start <= period_end)', name=op.f('ck_scheduled_payments_period')),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_scheduled_payments_account_id')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_scheduled_payments_category_id')),
    sa.ForeignKeyConstraint(['recurring_id'], ['recurring_expenses.id'], name=op.f('fk_scheduled_payments_recurring_id')),
    sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id'], name=op.f('fk_scheduled_payments_transaction_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_scheduled_payments')),
    sa.UniqueConstraint('recurring_id', 'due_date', name=op.f('uq_scheduled_payments_recurring_id_due_date')),
    sa.UniqueConstraint('transaction_id', name=op.f('uq_scheduled_payments_transaction_id'))
    )
    with op.batch_alter_table('scheduled_payments', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_scheduled_payments_account_id'), ['account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_scheduled_payments_category_id'), ['category_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_scheduled_payments_due_date'), ['due_date'], unique=False)

    op.create_table('staged_transactions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('import_file_id', sa.Integer(), nullable=False),
    sa.Column('row_number', sa.Integer(), nullable=False),
    sa.Column('source_locator', sa.String(length=80), nullable=True),
    sa.Column('raw', sa.JSON(), nullable=False),
    sa.Column('operation_date', sa.Date(), nullable=True),
    sa.Column('booking_date', sa.Date(), nullable=True),
    sa.Column('concept', sa.String(length=500), nullable=True),
    sa.Column('normalized_concept', sa.String(length=500), nullable=True),
    sa.Column('amount', sa.BigInteger(), nullable=True),
    sa.Column('currency', sa.String(length=3), nullable=True),
    sa.Column('balance_after', sa.BigInteger(), nullable=True),
    sa.Column('bank_reference', sa.String(length=120), nullable=True),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('card_id', sa.Integer(), nullable=True),
    sa.Column('type', sa.Enum('expense', 'income', 'transfer', 'card_payment', 'savings', 'cash_withdrawal', 'refund', name='type', native_enum=False, create_constraint=True, length=20), nullable=True),
    sa.Column('category_id', sa.Integer(), nullable=True),
    sa.Column('merchant_id', sa.Integer(), nullable=True),
    sa.Column('classification_status', sa.Enum('pending', 'rule', 'ai', 'user', 'ambiguous', 'unknown', name='classification_status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=True),
    sa.Column('duplicate_status', sa.Enum('new', 'possible', 'confirmed', 'update', name='duplicate_status', native_enum=False, create_constraint=True, length=20), nullable=True),
    sa.Column('duplicate_confidence', sa.BigInteger(), nullable=True),
    sa.Column('duplicate_of_id', sa.Integer(), nullable=True),
    sa.Column('duplicate_of_staged_id', sa.Integer(), nullable=True),
    sa.Column('decision', sa.Enum('pending', 'import', 'skip', 'update_existing', name='decision', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('problems', sa.JSON(), nullable=True),
    sa.Column('transaction_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("amount IS NULL OR typeof(amount) = 'integer'", name=op.f('ck_staged_transactions_amount_exact')),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name=op.f('fk_staged_transactions_account_id')),
    sa.ForeignKeyConstraint(['card_id'], ['cards.id'], name=op.f('fk_staged_transactions_card_id')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_staged_transactions_category_id')),
    sa.ForeignKeyConstraint(['duplicate_of_id'], ['transactions.id'], name=op.f('fk_staged_transactions_duplicate_of_id')),
    sa.ForeignKeyConstraint(['duplicate_of_staged_id'], ['staged_transactions.id'], name=op.f('fk_staged_transactions_duplicate_of_staged_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['import_file_id'], ['import_files.id'], name=op.f('fk_staged_transactions_import_file_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['merchant_id'], ['merchants.id'], name=op.f('fk_staged_transactions_merchant_id')),
    sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id'], name=op.f('fk_staged_transactions_transaction_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_staged_transactions')),
    sa.UniqueConstraint('import_file_id', 'row_number', name=op.f('uq_staged_transactions_import_file_id_row_number'))
    )
    with op.batch_alter_table('staged_transactions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_staged_transactions_fingerprint'), ['fingerprint'], unique=False)
        batch_op.create_index(batch_op.f('ix_staged_transactions_transaction_id'), ['transaction_id'], unique=False)

    op.create_table('transaction_shares',
    sa.Column('transaction_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('percent', sa.BigInteger(), nullable=False),
    sa.CheckConstraint('percent > 0 AND percent <= 10000', name=op.f('ck_transaction_shares_percent')),
    sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id'], name=op.f('fk_transaction_shares_transaction_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_transaction_shares_user_id')),
    sa.PrimaryKeyConstraint('transaction_id', 'user_id', name=op.f('pk_transaction_shares'))
    )
    with op.batch_alter_table('transaction_shares', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_transaction_shares_user_id'), ['user_id'], unique=False)

    op.create_table('transaction_sources',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('transaction_id', sa.Integer(), nullable=False),
    sa.Column('import_file_id', sa.Integer(), nullable=False),
    sa.Column('row_number', sa.Integer(), nullable=False),
    sa.Column('source_locator', sa.String(length=80), nullable=True),
    sa.Column('raw_text', sa.String(length=2000), nullable=False),
    sa.ForeignKeyConstraint(['import_file_id'], ['import_files.id'], name=op.f('fk_transaction_sources_import_file_id')),
    sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id'], name=op.f('fk_transaction_sources_transaction_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_transaction_sources')),
    sa.UniqueConstraint('import_file_id', 'row_number', name=op.f('uq_transaction_sources_import_file_id_row_number'))
    )
    with op.batch_alter_table('transaction_sources', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_transaction_sources_transaction_id'), ['transaction_id'], unique=False)

    op.create_table('transfers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Enum('internal', 'card_payment', 'savings', 'cash', 'refund', name='kind', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('status', sa.Enum('proposed', 'confirmed', 'rejected', name='status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('out_transaction_id', sa.Integer(), nullable=False),
    sa.Column('in_transaction_id', sa.Integer(), nullable=True),
    sa.Column('card_id', sa.Integer(), nullable=True),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('confidence', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("in_transaction_id IS NOT NULL OR kind = 'card_payment'", name=op.f('ck_transfers_counterpart')),
    sa.CheckConstraint('(period_start IS NULL) = (period_end IS NULL) AND (period_start IS NULL OR period_start <= period_end)', name=op.f('ck_transfers_period')),
    sa.CheckConstraint('in_transaction_id IS NULL OR out_transaction_id <> in_transaction_id', name=op.f('ck_transfers_different')),
    sa.ForeignKeyConstraint(['card_id'], ['cards.id'], name=op.f('fk_transfers_card_id')),
    sa.ForeignKeyConstraint(['in_transaction_id'], ['transactions.id'], name=op.f('fk_transfers_in_transaction_id')),
    sa.ForeignKeyConstraint(['out_transaction_id'], ['transactions.id'], name=op.f('fk_transfers_out_transaction_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_transfers')),
    sa.UniqueConstraint('out_transaction_id', 'in_transaction_id', name=op.f('uq_transfers_out_transaction_id_in_transaction_id'))
    )
    with op.batch_alter_table('transfers', schema=None) as batch_op:
        batch_op.create_index('ix_transfers_in_transaction_id', ['in_transaction_id'], unique=False)
        batch_op.create_index('uq_transfers_confirmed_in', ['in_transaction_id'], unique=True, sqlite_where=sa.text("status = 'confirmed' AND kind <> 'refund'"))
        batch_op.create_index('uq_transfers_confirmed_out', ['out_transaction_id'], unique=True, sqlite_where=sa.text("status = 'confirmed' AND kind <> 'refund'"))


    # Añadido a mano: el registro de cambios solo admite altas.
    for action in ("UPDATE", "DELETE"):
        op.execute(f"CREATE TRIGGER audit_log_no_{action.lower()} BEFORE {action} ON audit_log "
                   "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END")


def downgrade() -> None:
    raise NotImplementedError("Para volver atrás, restaurar la copia previa a la migración")
