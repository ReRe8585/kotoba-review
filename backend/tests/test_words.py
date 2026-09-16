import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Word
from conftest import register, login


def write(client, method="POST", path="/api/words", body=None):
    token = client.get("/api/auth/csrf").json["csrf_token"]
    return client.open(path, method=method, json={} if body is None else body,
                       headers={"X-CSRFToken": token})


@pytest.fixture
def signed(client):
    register(client)
    login(client)
    return client


def create(client, **values):
    return write(client, body={"term": "食べる", "reading": "たべる", "meaning": "吃", **values})


@pytest.mark.parametrize(("field", "value"), [
    ("term", ""), ("term", "a" * 101), ("term", "a b"), ("term", "a\u3000b"),
    ("term", "\nねこ"), ("term", 3), ("term", "a\u200bb"),
    ("reading", ""), ("reading", "あ" * 201), ("reading", "a"), ("reading", "あ い"),
    ("reading", "漢字"), ("meaning", "  "), ("meaning", "a" * 501),
    ("meaning", "意思\n"), ("meaning", "a\tb"), ("meaning", "a\u2028b"),
    ("part_of_speech", "a" * 31), ("example", "a" * 801), ("notes", "a" * 801),
    ("notes", "a\x00b"), ("source", "a" * 101), ("source", "a\nb"),
    ("jlpt_level", "N6"), ("jlpt_level", []), ("tags", ["a"] * 11),
    ("tags", ["a" * 21]), ("tags", [""]), ("tags", [123]), ("tags", "a"),
    ("tags", ["a\nb"]), ("user_id", 2), ("owner_id", 2), ("normalized_term", "fake"),
])
def test_invalid_fields(signed, field, value):
    response = create(signed, **{field: value})
    assert response.status_code == 400
    assert signed.get("/api/words").json["total"] == 0


@pytest.mark.parametrize("term", ["食べる", "𠮷", "神", "々", "〆", "〇", "𰀀"])
def test_kanji_requires_reading(signed, term):
    assert create(signed, term=term, reading=None).status_code == 400


@pytest.mark.parametrize("term", ["ねこ", "カタカナ", "ｶﾀｶﾅ", "AI", "123", "スーパー"])
def test_non_kanji_optional_reading(signed, term):
    assert create(signed, term=term, reading=None).status_code == 201


def test_limits_and_normalized_display(signed):
    response = create(signed, term=" あ" + "あ" * 99 + " ", reading="あ" * 200,
                      meaning=" 意 思" + "中" * 497 + " ", part_of_speech="名" * 30,
                      example="文" * 798 + "\r\n文", notes="文" * 800, source="源" * 100,
                      tags=[" e\u0301 ", "é", "A", "a"] + [str(i) * 20 for i in range(6)], jlpt_level="N5")
    assert response.status_code == 201
    word = response.json["word"]
    assert len(word["term"]) == 100 and len(word["meaning"]) == 500
    assert word["example"].endswith("\n文")
    assert word["tags"][:3] == ["é", "A", "a"] and len(word["tags"]) == 9
    assert "user_id" not in word and "normalized_term" not in word
    assert word["created_at"].endswith("+00:00")


def test_duplicate_keys_and_rollback(signed, app):
    first = create(signed, term=" ｶﾀｶﾅ ", reading=None).json["word"]
    assert create(signed, term="カタカナ", reading="カタカナ").status_code == 409
    assert create(signed, term="カタカナ", reading="かたかな").status_code == 201
    assert create(signed, term="かたかな", reading=None).status_code == 201
    assert create(signed, term="AI", reading=None).status_code == 201
    assert create(signed, term="ai", reading=None).status_code == 201
    with app.app_context():
        word = db.session.get(Word, first["id"])
        db.session.add(Word(user_id=word.user_id, term="カタカナ", meaning="不同意思", tags=[],
                            normalized_term=word.normalized_term, normalized_reading=word.normalized_reading))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
    assert signed.get("/api/words").json["total"] == 5


def test_canonical_storage_and_legacy_display(signed, app):
    response = create(signed, term="ﾎﾟｽﾄ", reading="ﾎﾟｽﾄ", meaning="郵筒")
    assert response.status_code == 201
    word_id = response.json["word"]["id"]
    assert response.json["word"]["term"] == response.json["word"]["reading"] == "ポスト"
    with app.app_context():
        word = db.session.get(Word, word_id)
        assert word.term == word.reading == "ポスト"
        word.term = word.reading = "ﾎﾟｽﾄ"
        db.session.commit()
    assert signed.get(f"/api/words/{word_id}").json["word"]["term"] == "ポスト"
    assert signed.get("/api/words").json["words"][0]["reading"] == "ポスト"
    duplicate = create(signed, term="ポスト", reading="ポスト")
    assert duplicate.status_code == 409
    assert duplicate.json["error"]["message"] == "已有相同詞彙與讀音的單字。"


def test_edit_archive_and_recreate(signed, app):
    first = create(signed).json["word"]
    second = create(signed, term="ねこ", reading=None).json["word"]
    path = f'/api/words/{second["id"]}'
    assert write(signed, "PATCH", path, {"term": "食べる", "reading": "たべる"}).status_code == 409
    assert write(signed, "PATCH", path, {"term": "犬"}).status_code == 400
    edited = write(signed, "PATCH", path, {"meaning": " 貓 ", "notes": "筆記\n第二行"})
    assert edited.json["word"]["meaning"] == "貓"
    assert edited.json["word"]["term"] == "ねこ"
    archived = write(signed, path=path + "/archive").json["word"]
    assert write(signed, path=path + "/archive").json["word"]["archived_at"] == archived["archived_at"]
    assert signed.get(path).status_code == 200
    assert write(signed, "PATCH", path, {"meaning": "新"}).status_code == 409
    assert signed.get("/api/words").json["total"] == 1
    assert signed.get("/api/words?archived=true").json["total"] == 1
    assert create(signed, term="ねこ", reading="ねこ").status_code == 201
    assert signed.delete(path).status_code == 405
    with app.app_context():
        assert db.session.get(Word, second["id"]) is not None
        assert db.session.get(Word, first["id"]).archived_at is None


def test_isolation_all_endpoints(signed, app):
    first = create(signed, tags=["private"]).json["word"]
    other = app.test_client()
    register(other, email="bob@example.com")
    login(other, email="bob@example.com")
    assert other.get("/api/words").json["total"] == 0
    assert other.get("/api/words?q=吃").json["total"] == 0
    assert other.get("/api/words/tags").json == {"tags": []}
    for word_id in (first["id"], 99999999):
        path = f"/api/words/{word_id}"
        assert other.get(path).status_code == 404
        assert write(other, "PATCH", path, {"meaning": "竄改"}).status_code == 404
        assert write(other, path=path + "/archive").status_code == 404
    assert create(other).status_code == 201
    assert signed.get(f'/api/words/{first["id"]}').json["word"]["meaning"] == "吃"


def test_auth_csrf_expiry_and_size(signed, app):
    word = create(signed).json["word"]
    anon = app.test_client()
    for path in ("/api/words", "/api/words/tags", f'/api/words/{word["id"]}'):
        response = anon.get(path)
        assert response.status_code == 401 and response.is_json and "Location" not in response.headers
        assert response.headers["Cache-Control"] == "no-store"
    for method, path in (("POST", "/api/words"), ("PATCH", f'/api/words/{word["id"]}'),
                         ("POST", f'/api/words/{word["id"]}/archive')):
        assert write(anon, method, path).status_code == 401
        assert signed.open(path, method=method, json={}).json["error"]["code"] == "csrf_failed"
    assert create(signed, notes="a" * 17000).status_code == 413
    with signed.session_transaction() as state:
        state["auth_expires_at"] = 0
    assert signed.get("/api/words").status_code == 401


def test_tags_search_pagination_and_shapes(signed):
    first = create(signed, tags=["Z", "a", "動詞"]).json["word"]
    create(signed, term="100%", reading=None, meaning="literal", tags=["a", "A"])
    create(signed, term="1000", reading=None, meaning="other")
    write(signed, path=f'/api/words/{first["id"]}/archive')
    assert signed.get("/api/words/tags").json == {"tags": ["A", "Z", "a", "動詞"]}
    assert signed.get("/api/words?q=%25").json["total"] == 1
    assert signed.get("/api/words?archived=true&q=たべる").json["total"] == 1
    page = signed.get("/api/words?per_page=1&page=1").json
    assert page["total"] == 2 and page["words"][0]["term"] == "1000"
    assert signed.get("/api/words?per_page=1&page=2").json["words"][0]["term"] == "100%"
    for query in ("page=0", "page=x", "per_page=101", "archived=yes", "user_id=2", "page=1&page=2"):
        assert signed.get("/api/words?" + query).status_code == 400
    for body in ([], "x", {}, {"meaning": "x"}):
        assert write(signed, body=body).status_code == 400
