import csv
import io

import pytest

from conftest import login, post, register

HEADER = ["term", "reading", "meaning", "part_of_speech", "example", "notes", "tags", "jlpt_level", "source"]


def csv_bytes(rows, header=HEADER, bom=False):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig" if bom else "utf-8")


def row(term="ねこ", reading="", meaning="貓", tags="", **values):
    body = {"term": term, "reading": reading, "meaning": meaning, "tags": tags, **values}
    return [body.get(key, "") for key in HEADER]


def upload(client, raw, token=True, **extra):
    headers = {}
    if token:
        headers["X-CSRFToken"] = client.get("/api/auth/csrf").json["csrf_token"]
    return client.post("/api/words/import", data={"file": (io.BytesIO(raw), "test.csv"), **extra}, headers=headers)


@pytest.fixture
def signed(client):
    register(client)
    login(client)
    return client


def test_partial_success_duplicates_and_blank_rows(signed):
    assert post(signed, "/api/words", {"term": "いぬ", "meaning": "狗"}).status_code == 201
    response = upload(signed, csv_bytes([
        [], [" " for _ in HEADER], row(tags=" 動詞 |講義|動詞"),
        row("食べる", meaning="吃"), row("ねこ", "ねこ"), row("いぬ"),
        row("食べる", "たべる", "吃"), row("そら", tags="生活||講義"),
        row("やま", tags="自然"), ["wrong", "columns"],
    ]))
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json["summary"] == {"total": 8, "succeeded": 3, "failed": 5,
                                        "unknown": 0, "not_processed": 0, "skipped_blank_rows": 2}
    results = response.json["results"]
    assert [result["status"] for result in results] == ["success", "failed", "failed", "failed", "success", "failed", "success", "failed"]
    assert results[0]["record"] == 3 and results[0]["line"] == 4
    assert results[2]["error"]["code"] == results[3]["error"]["code"] == "word_exists"
    assert "reading" in results[1]["error"]["fields"]
    assert "使用 | 分隔" in results[5]["error"]["fields"]["tags"]
    assert signed.get("/api/words").json["total"] == 4
    assert signed.get("/api/words/tags").json["tags"] == sorted(["動詞", "講義", "自然"])


def test_bom_reordered_headers_multiline_and_normalization(signed):
    headers = list(reversed(HEADER))
    content = csv_bytes([list(reversed(row(" ｶﾀｶﾅ ", meaning=" 片假名 ", example='文, "例"\n第二行', tags=" e\u0301 |é"))),
                         list(reversed(row("カタカナ", "カタカナ")))], header=headers, bom=True)
    response = upload(signed, content)
    assert response.status_code == 200
    assert response.json["summary"]["succeeded"] == 1
    assert response.json["results"][1]["error"]["code"] == "word_exists"
    assert response.json["results"][1]["line"] == 4
    word = signed.get("/api/words").json["words"][0]
    assert word["term"] == "カタカナ" and word["meaning"] == "片假名"
    assert word["example"] == '文, "例"\n第二行' and word["tags"] == ["é"]


def test_spreadsheet_rows_ignore_embedded_newlines(signed):
    response = upload(signed, csv_bytes([
        row("雲間", "くもま", "雲朵間隙", notes="第一行\n第二行"),
        [], [" "] * 9, row("まどべ", meaning="窗邊"), [], row("ガラス", meaning="玻璃"),
    ]))
    assert response.json["summary"]["succeeded"] == 3
    assert response.json["summary"]["skipped_blank_rows"] == 3
    assert [r["row"] for r in response.json["results"]] == [2, 5, 7]
    assert [r["line"] for r in response.json["results"]] == [2, 6, 8]


@pytest.mark.parametrize("headers", [HEADER[:-1], HEADER + ["unknown"], HEADER[:-1] + ["term"],
                                      HEADER[:-1] + ["owner_id"], ["Term"] + HEADER[1:]])
def test_invalid_headers_write_nothing(signed, headers):
    assert upload(signed, csv_bytes([row()], header=headers)).status_code == 400
    assert signed.get("/api/words").json["total"] == 0


@pytest.mark.parametrize("raw", [b"\xff", b"", csv_bytes([[], [" " for _ in HEADER]]),
                                 csv_bytes([row()]) + b'"unclosed'])
def test_invalid_whole_file_write_nothing(signed, raw):
    assert upload(signed, raw).status_code == 400
    assert signed.get("/api/words").json["total"] == 0


def test_auth_csrf_isolation_and_archived_duplicates(signed, app):
    raw = csv_bytes([row(tags="私人")])
    anonymous = app.test_client()
    assert upload(anonymous, raw).status_code == 401
    assert upload(signed, raw, token=False).json["error"]["code"] == "csrf_failed"
    assert upload(signed, raw, owner_id="123").status_code == 400
    first = upload(signed, raw).json["results"][0]["word_id"]
    other = app.test_client()
    register(other, email="bob@example.com")
    login(other, email="bob@example.com")
    assert other.get("/api/words/tags").json["tags"] == []
    assert upload(other, raw).json["summary"]["succeeded"] == 1
    assert other.get(f"/api/words/{first}").status_code == 404
    post(signed, f"/api/words/{first}/archive")
    assert upload(signed, raw).json["summary"]["succeeded"] == 1
    assert signed.get("/api/words?archived=true").json["total"] == 1


def test_request_size_and_row_limits(signed):
    # A full 1 MiB file must survive CSRF multipart parsing before the route.
    base = csv_bytes([row()])
    raw = base + b" " * (1024 * 1024 - len(base))
    assert upload(signed, raw).json["summary"]["succeeded"] == 1
    assert upload(signed, raw + b" ").status_code == 413
    assert post(signed, "/api/words", {"term": "x", "meaning": "x", "notes": "x" * 17000}).status_code == 413
    too_many = csv_bytes([row(f"かな{i}") for i in range(501)])
    assert upload(signed, too_many).status_code == 413
    assert signed.get("/api/words").json["total"] == 1
    assert upload(signed, csv_bytes([row(f"かな{i}") for i in range(500)])).json["summary"]["succeeded"] == 500


def test_shared_validation_and_pipe_rejected_in_crud(signed):
    invalid = {"term": "食べる", "reading": "", "meaning": "換\n行", "notes": "a" * 801}
    direct = post(signed, "/api/words", invalid)
    imported = upload(signed, csv_bytes([row(**invalid)]))
    assert direct.json["error"]["fields"] == imported.json["results"][0]["error"]["fields"]
    assert post(signed, "/api/words", {"term": "ねこ", "meaning": "貓", "tags": ["動詞|講義"]}).status_code == 400
    created = post(signed, "/api/words", {"term": "ねこ", "meaning": "貓"}).json["word"]
    token = signed.get("/api/auth/csrf").json["csrf_token"]
    assert signed.patch(f'/api/words/{created["id"]}', json={"tags": ["a|b"]},
                        headers={"X-CSRFToken": token}).status_code == 400
