import csv
import io

from flask import Blueprint, current_app, request
from flask_login import current_user, login_required
from sqlalchemy.exc import SQLAlchemyError

from .extensions import db
from .models import Word
from .words import FIELDS, failure, persist_word, validate

csv_import = Blueprint("csv_import", __name__)
FILE_LIMIT = 1024 * 1024
ROW_LIMIT = 500
# A syntactically valid overlong cell should reach the existing field validator.
csv.field_size_limit(FILE_LIMIT)


def parse_csv(raw):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header, records, skipped = None, [], 0
    record_number = 0
    while True:
        line = reader.line_num + 1
        try:
            row = next(reader)
        except StopIteration:
            break
        record_number += 1
        if not row or all(not cell.strip() for cell in row):
            skipped += 1
            continue
        if header is None:
            if len(row) != len(FIELDS) or set(row) != FIELDS:
                raise ValueError("標頭必須包含正確的九個欄位，不得缺漏、重複或包含未知欄位；順序不限。")
            header = row
            continue
        records.append((record_number - 1, line, row))
        if len(records) > ROW_LIMIT:
            raise OverflowError("最多 500 筆非空資料列，請分批匯入。")
    if header is None or not records:
        raise ValueError("CSV 沒有可匯入的資料列。")
    return header, records, skipped


def report(results, total, skipped):
    return {"summary": {
        "total": total,
        "succeeded": sum(row["status"] == "success" for row in results),
        "failed": sum(row["status"] == "failed" for row in results),
        "unknown": sum(row["status"] == "unknown" for row in results),
        "not_processed": sum(row["status"] == "not_processed" for row in results),
        "skipped_blank_rows": skipped,
    }, "results": results}


@csv_import.post("/api/words/import")
@login_required
def import_words():
    if request.mimetype != "multipart/form-data":
        return failure("invalid_file", "請以 multipart/form-data 上傳一個 file。")
    if (set(request.files) != {"file"} or len(request.files.getlist("file")) != 1
            or request.form or request.args):
        return failure("invalid_file", "只接受一個 file，不可提供額外欄位或擁有者資訊。")
    upload = request.files["file"]
    raw = upload.stream.read(FILE_LIMIT + 1)
    if len(raw) > FILE_LIMIT:
        return failure("file_too_large", "CSV 檔案最多 1 MiB。", 413)
    try:
        header, records, skipped = parse_csv(raw)
    except UnicodeDecodeError:
        return failure("invalid_encoding", "請使用 UTF-8 編碼，可包含 BOM。")
    except csv.Error:
        return failure("invalid_csv", "CSV 引號或格式無法解析，尚未匯入任何資料。")
    except OverflowError as exc:
        return failure("too_many_rows", str(exc), 413)
    except ValueError as exc:
        return failure("invalid_csv", str(exc))

    # Capture the verified owner before commits expire ORM instances.
    user_id = current_user.id
    results = []
    for index, (record, line, row) in enumerate(records):
        result = {"record": record, "line": line, "row": record + 1}
        if len(row) != len(header):
            results.append({**result, "status": "failed", "error": {
                "code": "invalid_columns", "message": "此列必須包含九個儲存格。", "fields": {}}})
            continue
        body = dict(zip(header, row))
        body["tags"] = body["tags"].split("|") if body["tags"].strip() else []
        values, errors = validate(body)
        if errors:
            if "tags" in errors:
                errors["tags"] += " CSV 標籤請使用 | 分隔，例如：動詞|講義。"
            results.append({**result, "status": "failed", "error": {
                "code": "validation_failed", "message": "請修正欄位。", "fields": errors}})
            continue
        try:
            word = Word(user_id=user_id, **values)
            db.session.add(word)
            word_id = persist_word(word)
        except SQLAlchemyError as exc:
            # A failed commit acknowledgement cannot establish whether it committed.
            db.session.rollback()
            current_app.logger.error("CSV import stopped (%s)", type(exc).__name__)
            results.append({**result, "status": "unknown", "error": {
                "code": "database_unavailable", "message": "此列寫入結果無法確認，請先查看單字列表。", "fields": {}}})
            results.extend({"record": number, "line": start, "row": number + 1, "status": "not_processed"}
                           for number, start, _ in records[index + 1:])
            return {**report(results, len(records), skipped), "error": {
                "code": "import_interrupted", "message": "匯入中止；已成功提交的資料保留，請檢查結果後再重試。"}}, 503
        if word_id is None:
            results.append({**result, "status": "failed", "error": {
                "code": "word_exists", "message": "已有相同詞彙與讀音的單字。", "fields": {}}})
        else:
            results.append({**result, "status": "success", "word_id": word_id})
    return report(results, len(records), skipped)
