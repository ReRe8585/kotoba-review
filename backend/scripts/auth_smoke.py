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
assert request("/api/progress")[1]["review_count"] == 0
code, created = request("/api/words", {"term": "ねこ", "reading": "ねこ", "meaning": "貓"})
assert code == 201
code, due = request("/api/reviews/due")
assert code == 200 and due["total_due"] == 1
card = due["words"][0]
assert card["reading_eligible"] is False
assert request(f"/api/reviews/{card['id']}", {
    "meaning_recalled": True, "reading_recalled": None, "review_token": card["review_token"],
})[0] == 201
code, progress = request("/api/progress?range=all")
assert code == 200 and progress["review_count"] == 1 and progress["due_words"] == 0
assert progress["meaning_recall"] == {"recalled": 1, "total": 1, "rate": 1.0}
assert progress["reading_recall"] == {"recalled": 0, "total": 0, "rate": None}
assert request("/api/auth/logout", {})[0] == 204
assert request("/api/progress")[0] == 401
assert request("/api/me")[0] == 401
print("HTTP smoke passed: public page, health, register, login, me, meaning-only review, progress, logout")
