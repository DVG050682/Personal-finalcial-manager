"""Permiso de Google para aplicaciones de escritorio: navegador, PKCE y respuesta en 127.0.0.1."""
import base64
import hashlib
import json
import secrets
import threading
import time
import webbrowser
from collections.abc import Callable
from dataclasses import asdict, dataclass
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from ..core.errors import AppError
from .http import Response, Send, send

SCOPE = "https://www.googleapis.com/auth/drive.file"  # solo los archivos que crea el programa
AUTH, TOKEN, REVOKE = ("https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
                       "https://oauth2.googleapis.com/revoke")
WAIT = 300


@dataclass(frozen=True)
class Client:
    client_id: str
    client_secret: str

    @classmethod
    def from_file(cls, text: str) -> Client:
        """El JSON que se descarga de Google Cloud."""
        try:
            data = json.loads(text)["installed"]
            client = cls(str(data["client_id"]), str(data.get("client_secret", "")))
        except (ValueError, KeyError, TypeError) as e:
            raise AppError("error.drive_client") from e
        if not client.client_id.endswith(".apps.googleusercontent.com"):
            raise AppError("error.drive_client")
        return client

    @classmethod
    def from_secret(cls, text: str | None) -> Client | None:
        return cls(**json.loads(text)) if text else None

    def to_secret(self) -> str:
        return json.dumps(asdict(self))


def _post(url: str, fields: dict[str, str], http: Send) -> Response:
    return http("POST", url, {"Content-Type": "application/x-www-form-urlencoded"}, urlencode(fields).encode())


def authorize(client: Client, pages: tuple[str, str], cancelled: threading.Event, http: Send = send,
              browse: Callable[[str], object] = webbrowser.open, wait: float = WAIT) -> tuple[str, str]:
    """Abre el navegador y espera. Devuelve (permiso duradero, permiso temporal). `pages`: textos de éxito y de error."""
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    answer: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            query = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            # Cualquier otra cosa que llame a este puerto no es la respuesta que se espera.
            if not secrets.compare_digest(query.get("state", "").encode(), state.encode()) or not query.keys() & {"code", "error"}:
                self.send_error(404)
                return
            answer.update(query)
            page = f'<!DOCTYPE html><meta charset="utf-8"><title>Personal Finance Manager</title>' \
                   f'<p style="font:16px sans-serif;margin:3em">{escape(pages["code" not in query])}</p>'.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *args):  # la dirección lleva el código: no se escribe en ningún sitio
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 0.3
        redirect = f"http://127.0.0.1:{server.server_port}"
        browse(f"{AUTH}?" + urlencode({
            "client_id": client.client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
            "code_challenge": challenge, "code_challenge_method": "S256", "state": state, "access_type": "offline",
            "prompt": "consent"}))
        limit = time.monotonic() + wait
        while not answer:
            if cancelled.is_set():
                raise AppError("error.drive_cancelled")
            if time.monotonic() > limit:
                raise AppError("error.drive_timeout")
            server.handle_request()
    if "code" not in answer:
        raise AppError("error.drive_denied")
    r = _post(TOKEN, {"client_id": client.client_id, "client_secret": client.client_secret, "code": answer["code"],
                      "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect}, http)
    data = r.json()
    if r.status != 200:
        raise AppError("error.drive_api", reason=r.reason)
    if SCOPE not in data.get("scope", "").split() or not data.get("refresh_token"):
        raise AppError("error.drive_denied")
    return data["refresh_token"], data["access_token"]


def refresh(client: Client, token: str, http: Send = send) -> str:
    """Permiso temporal nuevo, de una hora. No se guarda en disco."""
    r = _post(TOKEN, {"client_id": client.client_id, "client_secret": client.client_secret, "refresh_token": token,
                      "grant_type": "refresh_token"}, http)
    if r.status == 200 and (access := r.json().get("access_token")):
        return access
    if r.reason in ("invalid_grant", "invalid_client", "unauthorized_client"):
        raise AppError("error.drive_expired")
    raise AppError("error.drive_api", reason=r.reason)


def revoke(token: str, http: Send = send) -> None:
    _post(REVOKE, {"token": token}, http)
