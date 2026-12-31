from datetime import datetime
from decimal import Decimal

import pytest

from pfm.core.errors import AppError
from pfm.core.iban import normalize_iban
from pfm.db.types import ScaledDecimal, UtcDateTime

MONEY = ScaledDecimal(4)


@pytest.mark.parametrize("text", ["0", "0.01", "-12.34", "1234567890123.4567", "-0.0001", "1E+3", "922337203685477.5807"])
def test_decimal_round_trip(text):
    stored = MONEY.process_bind_param(Decimal(text), None)
    assert isinstance(stored, int)
    assert MONEY.process_result_value(stored, None) == Decimal(text)


@pytest.mark.parametrize("value, error", [
    (0.1, TypeError), ("1", TypeError), (True, TypeError), (Decimal("0.00001"), ValueError),
    (Decimal("NaN"), ValueError), (Decimal("Infinity"), ValueError), (Decimal("922337203685477.5808"), ValueError),
    (Decimal("1234567890123456789012345678.00001"), ValueError)])
def test_inexact_values_are_rejected(value, error):
    with pytest.raises(error):
        MONEY.process_bind_param(value, None)


def test_non_integer_result_is_rejected():
    with pytest.raises(TypeError):
        MONEY.process_result_value(1.5, None)  # lo que devolvería AVG()


def test_naive_datetime_is_rejected():
    with pytest.raises(ValueError):
        UtcDateTime().process_bind_param(datetime(2026, 1, 1), None)


def test_iban():
    assert normalize_iban("es91 2100 0418 4502 0005 1332") == "ES9121000418450200051332"
    for bad in ("ES9121000418450200051333", "ES91", "", "1234567890123456"):
        with pytest.raises(AppError):
            normalize_iban(bad)
