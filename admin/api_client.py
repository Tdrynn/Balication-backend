import os
from pathlib import Path
from typing import Any
import httpx
import streamlit as st

@st.cache_resource
def _http() -> httpx.Client:
    return httpx.Client(base_url=BASE_URL, timeout=30)

def _env(name: str, default: str) -> str:
    if os.environ.get(name):
        return os.environ[name]
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return default

BASE_URL = _env("ADMIN_API_URL", "https://balication.kiospanel.my.id").rstrip("/")

class ApiFailure(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message

class Api:

    def __init__(self, session: dict[str, Any] | None = None):
        self.s = session if session is not None else {}

    def login(self, email: str, password: str) -> dict[str, Any]:
        data = self._raw("POST", "/auth/login", json={"email": email, "password": password}, auth=False)
        self.s.update(access=data["accessToken"], refresh=data["refreshToken"])
        return self.get("/admin/me")

    def logout(self) -> None:
        self.s.clear()

    def _raw(self, method: str, path: str, auth: bool = True, **kw: Any) -> Any:
        headers = {"Authorization": f"Bearer {self.s.get('access', '')}"} if auth else {}
        try:
            r = _http().request(method, path, headers=headers, **kw)
        except httpx.HTTPError as exc:
            raise ApiFailure(0, "NETWORK", f"Tidak bisa menghubungi API di {BASE_URL}: {exc}") from exc
        if r.status_code == 204:
            return None
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400:
            err = body.get("error", {}) if isinstance(body, dict) else {}
            raise ApiFailure(r.status_code, err.get("code", "ERROR"), err.get("message", f"HTTP {r.status_code}"))
        return body

    def call(self, method: str, path: str, **kw: Any) -> Any:
        try:
            return self._raw(method, path, **kw)
        except ApiFailure as exc:
            if exc.status != 401 or not self.s.get("refresh"):
                raise
        data = self._raw("POST", "/auth/refresh", json={"refreshToken": self.s["refresh"]}, auth=False)
        self.s.update(access=data["accessToken"], refresh=data["refreshToken"])
        return self._raw(method, path, **kw)

    def get(self, path: str, **params: Any) -> Any:
        return self.call("GET", path, params={k: v for k, v in params.items() if v is not None})

    def post(self, path: str, body: Any = None, **kw: Any) -> Any:
        return self.call("POST", path, json=body, **kw)

    def patch(self, path: str, body: Any) -> Any:
        return self.call("PATCH", path, json=body)

    def put(self, path: str, body: Any) -> Any:
        return self.call("PUT", path, json=body)

    def delete(self, path: str, **params: Any) -> Any:
        return self.call("DELETE", path, params=params or None)

    def upload(self, path: str, filename: str, content: bytes, content_type: str) -> Any:
        return self.call("POST", path, files={"file": (filename, content, content_type)})

    def all_pages(self, path: str, page: int = 200, **params: Any) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        while True:
            res = self.get(path, limit=page, offset=len(rows), **params)
            rows += res["data"]
            if len(res["data"]) < page or len(rows) >= res["total"]:
                return rows
