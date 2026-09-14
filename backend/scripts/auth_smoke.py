"""HTTP smoke test. Creates one fake account; use a disposable environment."""
import json
import sys
import uuid
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener


base = sys.argv[1] if len(sys.argv) > 1 else "http://frontend:5173"
opener = build_opener(HTTPCookieProcessor(CookieJar()))


def request(path, body=None):
    headers = {}
    if body is not None:
        code, token = request("/api/auth/csrf")
        assert code == 200
        headers = {"Content-Type": "application/json", "X-CSRFToken": token["csrf_token"]}
    req = Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        response = opener.open(req, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        return response.status, json.loads(raw) if raw else None


with opener.open(base + "/", timeout=10) as response:
    assert response.status == 200 and b'<div id="root">' in response.read()
assert request("/api/health") == (200, {"status": "ok"})
assert request("/api/me")[0] == 401
credentials = {"email": f"smoke-{uuid.uuid4().hex}@example.com", "password": "SmokeTestPass123"}
code, registered = request("/api/auth/register", {
    **credentials, "password_confirmation": credentials["password"],
})
assert code == 201
assert request("/api/me")[0] == 401
code, logged_in = request("/api/auth/login", credentials)
assert code == 200 and logged_in["user"] == registered["user"]
code, me = request("/api/me?user_id=0&owner_id=0")
assert code == 200 and me["user"] == registered["user"]
assert request("/api/auth/logout", {})[0] == 204
assert request("/api/me")[0] == 401
print("HTTP smoke passed: public page, health, register, login, me, logout")
