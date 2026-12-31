"""Tipos de columna propios: decimales exactos, fechas UTC y enumerados con restricción."""
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, Enum
from sqlalchemy.types import TypeDecorator

_MAX = 2**63 - 1


class ScaledDecimal(TypeDecorator):
    """Decimal guardado como entero (valor × 10^scale). Rechaza float y lo que no quepa sin redondear.

    Se puede sumar, ordenar y comparar en SQL. Para multiplicar, dividir o promediar, hacerlo en Python.
    """
    impl = BigInteger
    cache_ok = True

    def __init__(self, scale: int):
        super().__init__()
        self.scale = scale

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (Decimal, int)):
            raise TypeError(f"Se esperaba Decimal, no {type(value).__name__}")
        value = Decimal(value)
        if not value.is_finite():
            raise ValueError("El valor no es un número finito")
        sign, digits, exponent = value.as_tuple()
        # Con enteros y no con el contexto de Decimal, que podría redondear.
        number, shift = int("".join(map(str, digits))), exponent + self.scale
        if shift >= 0:
            number *= 10**shift
        else:
            number, rest = divmod(number, 10**-shift)
            if rest:
                raise ValueError(f"Más de {self.scale} decimales")
        if number > _MAX:
            raise ValueError("Valor demasiado grande")
        return -number if sign else number

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, int):
            raise TypeError("Resultado no entero: esta operación debe hacerse en Python")
        return Decimal(value).scaleb(-self.scale)


def money() -> ScaledDecimal:
    return ScaledDecimal(4)


def percent() -> ScaledDecimal:
    """Porcentaje de 0 a 100 con dos decimales."""
    return ScaledDecimal(2)


class UtcDateTime(TypeDecorator):
    """Instante en UTC. Rechaza fechas sin zona horaria."""
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Falta la zona horaria")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=UTC)


def utc_now() -> datetime:
    return datetime.now(UTC)


def enum_type(cls: type[StrEnum], name: str) -> Enum:
    """Guarda el valor (no el nombre) y añade un CHECK con los valores admitidos."""
    return Enum(cls, name=name, native_enum=False, create_constraint=True, length=20, validate_strings=True,
                values_callable=lambda e: [m.value for m in e])
