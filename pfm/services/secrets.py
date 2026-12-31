"""Claves en el Administrador de credenciales de Windows. Nunca en la base, los ajustes ni los registros."""
import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from ..core.errors import AppError

SERVICE = "PersonalFinanceManager"


def get_secret(name: str) -> str | None:
    try:
        return keyring.get_password(SERVICE, name)
    except KeyringError as e:
        raise AppError("error.credentials") from e


def set_secret(name: str, value: str) -> None:
    """Vacío: se borra."""
    try:
        if value:
            keyring.set_password(SERVICE, name, value)
        else:
            keyring.delete_password(SERVICE, name)
    except PasswordDeleteError:
        pass
    except KeyringError as e:
        raise AppError("error.credentials") from e
