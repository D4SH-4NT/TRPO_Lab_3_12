"""Оценки альбомов (положительная или отрицательная)."""
from flask import Blueprint, g

from db import execute, query_one
from errors import ApiError, not_found, validation_error
from responses import ok
from routes.records import fetch_record, percent
from validation import json_object, uuid_path

bp = Blueprint("ratings", __name__, url_prefix="/api/v1/music-records")


@bp.get("/<record_id>/rating")
def get_rating(record_id):
    record_id = uuid_path(record_id, "recordId")
    record = fetch_record(record_id)
    if record is None:
        raise not_found("Альбом не найден")
    if record["type"] != "ALBUM":
        raise ApiError(409, "NOT_AN_ALBUM", "Запись не является альбомом")
    stats = query_one("SELECT count(*) AS votes, count(*) FILTER (WHERE value = 'POSITIVE') AS pos "
                      "FROM catalog.ratings WHERE record_id = %s", (record_id,))
    return ok({"recordId": record_id, "positivePercent": percent(stats["pos"], stats["votes"]),
               "voteCount": stats["votes"]})


@bp.put("/<record_id>/rating")
def put_rating(record_id):
    record_id = uuid_path(record_id, "recordId")
    value = json_object().get("value")
    if value not in ("POSITIVE", "NEGATIVE"):
        raise validation_error([{"field": "value", "message": "допустимые значения: POSITIVE, NEGATIVE"}])
    record = fetch_record(record_id)
    if record is None:
        raise not_found("Альбом не найден")
    if record["type"] != "ALBUM":
        raise ApiError(409, "NOT_AN_ALBUM", "Запись не является альбомом")
    # одна оценка одного Пользователя одному альбому: повторный PUT меняет существующую
    execute("INSERT INTO catalog.ratings (account_id, record_id, value) VALUES (%s, %s, %s) "
            "ON CONFLICT (account_id, record_id) DO UPDATE SET value = EXCLUDED.value",
            (g.account["id"], record_id, value))
    return ok({"recordId": record_id, "value": value})


@bp.delete("/<record_id>/rating")
def delete_rating(record_id):
    record_id = uuid_path(record_id, "recordId")
    row = query_one("DELETE FROM catalog.ratings WHERE account_id = %s AND record_id = %s RETURNING id",
                    (g.account["id"], record_id))
    if row is None:
        raise ApiError(404, "RATING_NOT_FOUND", "Собственная оценка не найдена")
    return ok({"deleted": True})
