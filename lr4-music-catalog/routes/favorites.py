"""Избранное: только песни (SONG), у каждого Пользователя свой список."""
from flask import Blueprint, g

from db import execute, query_all, query_one
from errors import ApiError, not_found, validation_error
from responses import ok
from routes.records import fetch_record
from validation import json_object, parse_uuid, uuid_path

bp = Blueprint("favorites", __name__, url_prefix="/api/v1/favorites")


@bp.get("")
def list_favorites():
    rows = query_all("SELECT r.id, r.type, r.title, r.artist_id, r.album_id "
                     "FROM catalog.favorites f JOIN catalog.music_records r ON r.id = f.record_id "
                     "WHERE f.account_id = %s ORDER BY r.title, r.id", (g.account["id"],))
    return ok([{"id": str(r["id"]), "type": r["type"], "title": r["title"],
                "artistId": str(r["artist_id"]), "albumId": None if r["album_id"] is None else str(r["album_id"])}
               for r in rows])


@bp.post("")
def add_favorite():
    record_id = parse_uuid(json_object().get("recordId"))
    if record_id is None:
        raise validation_error([{"field": "recordId", "message": "обязательное поле: uuid песни"}])
    record = fetch_record(record_id)
    if record is None:
        raise not_found()
    if record["type"] != "SONG":
        raise ApiError(409, "NOT_A_SONG", "В избранное можно добавить только песню")
    if query_one("SELECT 1 FROM catalog.favorites WHERE account_id = %s AND record_id = %s",
                 (g.account["id"], record_id)):
        raise ApiError(409, "ALREADY_IN_FAVORITES", "Песня уже есть в избранном")
    execute("INSERT INTO catalog.favorites (account_id, record_id) VALUES (%s, %s)", (g.account["id"], record_id))
    return ok({"recordId": record_id, "created": True}, 201)


@bp.delete("/<record_id>")
def delete_favorite(record_id):
    record_id = uuid_path(record_id, "recordId")
    row = query_one("DELETE FROM catalog.favorites WHERE account_id = %s AND record_id = %s RETURNING id",
                    (g.account["id"], record_id))
    if row is None:
        raise ApiError(404, "FAVORITE_NOT_FOUND", "Запись не найдена в избранном")
    return ok({"deleted": True})
