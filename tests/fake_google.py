"""Un Drive de mentira, en memoria, que contesta como la API v3 a lo que usa el programa."""
import hashlib
import json
from urllib.parse import parse_qs, unquote, urlsplit

from pfm.drive.http import Response
from pfm.drive.oauth import SCOPE


class FakeGoogle:
    def __init__(self):
        self.files, self.shared, self.calls, self.fail, self.valid = {}, [], [], [], {"access-1"}
        self.scope, self.expired, self._n, self._sessions = SCOPE, False, 0, {}

    def _id(self, kind):
        self._n += 1
        return f"{kind}-{self._n}"

    def edit(self, file_id, content=b"cambiado a mano"):
        self.files[file_id] |= {"content": content, "headRevisionId": self._id("rev")}

    def reports(self):
        return {f["name"]: f for f in self.files.values() if "content" in f and not f["trashed"]}

    def __call__(self, method, url, headers, body):
        u = urlsplit(url)
        path, query = unquote(u.path), {k: v[0] for k, v in parse_qs(u.query).items()}
        self.calls.append((method, path))
        if u.hostname == "oauth2.googleapis.com":
            return self._token(path, {k: v[0] for k, v in parse_qs(body.decode()).items()})
        if self.fail:
            status, reason = self.fail.pop(0)
            return _json({"error": {"errors": [{"reason": reason}]}}, status)
        if headers.get("Authorization", "").removeprefix("Bearer ") not in self.valid:
            return _json({"error": {"errors": [{"reason": "authError"}]}}, 401)
        if path == "/drive/v3/about":
            return _json({"user": {"emailAddress": "ana@example.com"}})
        if method == "PUT":
            return self._write(self._sessions.pop(query["upload_id"]), body)
        if path.endswith("/permissions"):
            self.shared.append((path.split("/")[-2], json.loads(body)))
            return _json({"id": "p"})
        file_id = path.split("/files/")[1] if "/files/" in path else None
        if file_id and file_id not in self.files:
            return _json({"error": {"errors": [{"reason": "notFound"}]}}, 404)
        if path.startswith("/upload/"):
            key = self._id("up")
            self._sessions[key] = (file_id, json.loads(body))
            return Response(200, b"", {"location": f"https://www.googleapis.com/upload/drive/v3/files?upload_id={key}"})
        if method == "GET" and file_id:
            return _json(_public(self.files[file_id]))
        if method == "GET":
            found = [f for f in self.files.values() if not f["trashed"] and f"value='{f['appProperties']['pfm']}'" in query["q"]
                     and ("in parents" not in query["q"] or f"'{f['parents'][0]}' in parents" in query["q"])]
            return _json({"files": [_public(f) for f in found]})
        if method == "PATCH":
            self.files[file_id] |= json.loads(body)
            return _json({"id": file_id})
        return _json(_public(self._new(json.loads(body))))

    def _new(self, data):
        file = {"id": self._id("f"), "trashed": False, "parents": ["root"], **data}
        self.files[file["id"]] = file
        return file

    def _write(self, session, body):
        file_id, data = session
        file = self.files[file_id] if file_id else self._new(data)
        file |= {"content": body, "headRevisionId": self._id("rev")}
        return _json(_public(file))

    def _token(self, path, form):
        self.form = form
        if path == "/revoke":
            self.expired = True
            return _json({})
        if self.expired:
            return _json({"error": "invalid_grant"}, 400)
        access = f"access-{self._n}"
        self.valid = {access}
        data = {"access_token": access, "expires_in": 3599, "scope": self.scope}
        return _json(data | ({"refresh_token": "refresh"} if form["grant_type"] == "authorization_code" else {}))


def _public(file):
    data = {k: file[k] for k in ("id", "trashed", "headRevisionId") if k in file}
    return data | ({"sha256Checksum": hashlib.sha256(file["content"]).hexdigest()} if "content" in file else {})


def _json(data, status=200):
    return Response(status, json.dumps(data).encode())
