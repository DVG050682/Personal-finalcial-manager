"""Peticiones HTTPS con la biblioteca estándar. Los errores salen como `AppError`, sin datos de la cuenta."""
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field

from ..core.errors import AppError

TIMEOUT = 60
WAITS = (1, 3, 6)  # segundos entre reintentos


@dataclass
class Response:
    status: int
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)  # nombres en minúscula

    def json(self) -> dict:
        try:
            data = json.loads(self.body or b"{}")
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    @property
    def reason(self) -> str:
        error = self.json().get("error")
        if isinstance(error, dict):
            details = error.get("errors") or [{}]
            return str(details[0].get("reason") or error.get("status") or self.status)
        return str(error or self.status)


type Send = Callable[[str, str, dict[str, str], bytes | None], Response]


def send(method: str, url: str, headers: dict[str, str], body: bytes | None) -> Response:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as r:
            return Response(r.status, r.read(), {k.lower(): v for k, v in r.headers.items()})
    except urllib.error.HTTPError as e:
        return Response(e.code, e.read(), {k.lower(): v for k, v in e.headers.items()})
    except (OSError, TimeoutError) as e:  # URLError es un OSError
        raise AppError("error.drive_offline") from e


def temporary(r: Response) -> bool:
    return r.status == 429 or r.status >= 500 or (r.status == 403 and r.reason in ("rateLimitExceeded", "userRateLimitExceeded"))


def with_retries(call: Callable[[], Response], waits: tuple[float, ...] = WAITS, sleep=time.sleep) -> Response:
    """Solo para lo que se puede repetir sin duplicar nada."""
    for wait in waits:
        response = call()
        if not temporary(response):
            return response
        sleep(wait)
    return call()
