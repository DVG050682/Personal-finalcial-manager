"""Las pocas llamadas de Drive que hacen falta."""
import json
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from ..core.errors import AppError
from . import oauth
from .http import WAITS, Response, Send, send, with_retries

API, UPLOAD = "https://www.googleapis.com/drive/v3", "https://www.googleapis.com/upload/drive/v3"
FOLDER, XLSX = "application/vnd.google-apps.folder", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MARK = "pfm"  # propiedad privada de la aplicación con la que reconoce lo suyo
_FIELDS = "id,trashed,headRevisionId,sha256Checksum"


@dataclass(frozen=True)
class Remote:
    id: str
    revision: str | None
    sha256: str | None


class Drive:
    def __init__(self, client: oauth.Client, token: str, http: Send = send, waits: tuple[float, ...] = WAITS):
        self._client, self._token, self._http, self._waits = client, token, http, waits
        self._access = ""

    def _call(self, method: str, url: str, body: bytes | None = None, headers: dict[str, str] | None = None,
              repeat: bool = True) -> Response:
        def once() -> Response:
            return self._http(method, url, {"Authorization": f"Bearer {self._access}", **(headers or {})}, body)
        self._access = self._access or oauth.refresh(self._client, self._token, self._http)
        run = (lambda: with_retries(once, self._waits)) if repeat else once
        r = run()
        if r.status == 401:
            self._access = oauth.refresh(self._client, self._token, self._http)
            r = run()
        if r.status < 300 or r.status == 404:
            return r
        match r.reason:
            case "storageQuotaExceeded":
                raise AppError("error.drive_full")
            case "accessNotConfigured" | "SERVICE_DISABLED":
                raise AppError("error.drive_disabled")
            case "authError" | "insufficientPermissions":
                raise AppError("error.drive_expired")
        raise AppError("error.drive_api", reason=r.reason)

    def _json(self, method: str, url: str, data: dict | None = None, repeat: bool = True) -> dict:
        body = None if data is None else json.dumps(data).encode()
        r = self._call(method, url, body, {"Content-Type": "application/json; charset=UTF-8"} if body else None, repeat)
        if r.status == 404:
            raise AppError("error.drive_api", reason="404")
        return r.json()

    def account(self) -> str:
        return self._json("GET", f"{API}/about?fields=user(emailAddress)").get("user", {}).get("emailAddress", "")

    def get(self, file_id: str) -> Remote | None:
        """None si ya no existe o está en la papelera."""
        r = self._call("GET", f"{API}/files/{quote(file_id, safe='')}?fields={_FIELDS}")
        return None if r.status == 404 or r.json().get("trashed") else _remote(r.json())

    def find(self, mark: str, parent: str | None = None) -> Remote | None:
        """Lo creado antes por la aplicación cuya referencia no llegó a guardarse."""
        query = f"appProperties has {{ key='{MARK}' and value='{mark}' }} and trashed = false"
        if parent:
            query += f" and '{parent}' in parents"
        found = self._json("GET", f"{API}/files?" + urlencode({"q": query, "fields": f"files({_FIELDS})", "orderBy": "createdTime"}))
        return _remote(found["files"][0]) if found.get("files") else None

    def create_folder(self, name: str) -> str:
        data = {"name": name, "mimeType": FOLDER, "appProperties": {MARK: "folder"}}
        return self._json("POST", f"{API}/files?fields=id", data, repeat=False)["id"]

    def rename(self, file_id: str, name: str) -> None:
        self._json("PATCH", f"{API}/files/{quote(file_id, safe='')}?fields=id", {"name": name})

    def upload(self, content: bytes, name: str, mark: str, parent: str, file_id: str | None = None) -> Remote:
        """Crea el archivo o, con `file_id`, le añade una versión."""
        if file_id:
            method, url, data = "PATCH", f"{UPLOAD}/files/{quote(file_id, safe='')}", {"name": name}
        else:
            method, url, data = "POST", f"{UPLOAD}/files", {"name": name, "parents": [parent], "mimeType": XLSX, "appProperties": {MARK: mark}}
        head = {"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": XLSX, "X-Upload-Content-Length": str(len(content))}
        # Abrir la subida no crea nada todavía: se puede repetir.
        session = self._call(method, f"{url}?uploadType=resumable&fields={_FIELDS}", json.dumps(data).encode(), head)
        target = session.headers.get("location", "")
        if session.status == 404 or not target.startswith("https://www.googleapis.com/"):
            raise AppError("error.drive_api", reason=str(session.status))
        r = self._call("PUT", target, content, {"Content-Type": XLSX}, repeat=False)
        if r.status == 404:
            raise AppError("error.drive_api", reason="404")
        return _remote(r.json())

    def share(self, file_id: str, email: str) -> None:
        self._json("POST", f"{API}/files/{quote(file_id, safe='')}/permissions?sendNotificationEmail=true&fields=id",
                   {"role": "reader", "type": "user", "emailAddress": email}, repeat=False)


def _remote(data: dict) -> Remote:
    return Remote(data["id"], data.get("headRevisionId"), data.get("sha256Checksum"))
