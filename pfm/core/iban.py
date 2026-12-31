"""Validación del IBAN. Solo se conservan una huella y los 4 últimos dígitos."""
import hashlib
import re

from .errors import AppError


def normalize_iban(text: str) -> str:
    """IBAN sin espacios y en mayúsculas; error si los dígitos de control no cuadran."""
    iban = re.sub(r"[\s-]", "", text).upper()
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", iban):
        raise AppError("error.iban_invalid")
    rearranged = iban[4:] + iban[:4]
    if int("".join(str(int(c, 36)) for c in rearranged)) % 97 != 1:
        raise AppError("error.iban_invalid")
    return iban


def iban_fingerprint(iban: str) -> str:
    return hashlib.sha256(iban.encode()).hexdigest()
