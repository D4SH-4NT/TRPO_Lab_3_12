"""Музыкальные записи: исполнители (ARTIST), альбомы (ALBUM) и песни (SONG) в одной сущности."""
from flask import Blueprint, request

from db import execute, query_all, query_one
from errors import ApiError, not_found, validation_error
from responses import ok
from validation import Check, check_int, check_text, json_object, parse_uuid, uuid_path

bp = Blueprint("records", __name__, url_prefix="/api/v1/music-records")

TYPES = ("ARTIST", "ALBUM", "SONG")
# Какие поля допустимы для каждого типа записи
FIELDS = {
    "ARTIST": {"title"},
    "ALBUM": {"title", "artistId", "genre", "releaseYear"},
    "SONG": {"title", "artistId", "albumId", "genre", "releaseYear", "durationSeconds"},
}
COLUMN = {"title": "title", "artistId": "artist_id", "albumId": "album_id", "genre": "genre",
          "releaseYear": "release_year", "durationSeconds": "duration_seconds"}
COLS = "id, type, title, artist_id, album_id, genre, release_year, duration_seconds"


def _s(value):
    return None if value is None else str(value)


def record_json(row):
    return {"id": str(row["id"]), "type": row["type"], "title": row["title"],
            "artistId": _s(row["artist_id"]), "albumId": _s(row["album_id"]),
            "genre": row["genre"], "releaseYear": row["release_year"], "durationSeconds": row["duration_seconds"]}


def short_json(row):
    return {"id": str(row["id"]), "type": row["type"], "title": row["title"]}


def percent(positive, votes):
    if not votes:
        return 0
    value = round(positive * 100.0 / votes, 2)
    return int(value) if value == int(value) else value


def fetch_record(record_id):
    return query_one(f"SELECT {COLS} FROM catalog.music_records WHERE id = %s", (record_id,))


def check_reference(field, ref_id, expected_type):
    row = query_one("SELECT type FROM catalog.music_records WHERE id = %s", (ref_id,))
    if row is None:
        raise not_found(f"Запись из поля {field} не найдена")
    if row["type"] != expected_type:
        raise ApiError(409, "INVALID_REFERENCE_TYPE", f"Поле {field} должно ссылаться на запись типа {expected_type}")


def read_fields(check, rtype, body, creating):
    """Проверяет значения полей и возвращает словарь колонка -> значение."""
    values = {}
    for key in body:
        if key == "type" and creating:
            continue
        if key not in FIELDS[rtype]:
            check.add(key, "поле не используется для записи типа " + rtype if key != "type"
                      else "тип записи изменять нельзя")
    if "title" in body or creating:
        values["title"] = check_text(check, "title", body.get("title"), 255)
    if "genre" in FIELDS[rtype] and ("genre" in body or creating):
        values["genre"] = check_text(check, "genre", body.get("genre"), 100)
    if "releaseYear" in FIELDS[rtype] and ("releaseYear" in body or creating):
        values["release_year"] = check_int(check, "releaseYear", body.get("releaseYear"), 1900, 2100)
    if "durationSeconds" in FIELDS[rtype] and ("durationSeconds" in body or creating):
        values["duration_seconds"] = check_int(check, "durationSeconds", body.get("durationSeconds"), 1, 86400)
    if "artistId" in FIELDS[rtype] and ("artistId" in body or creating):
        artist_id = parse_uuid(body.get("artistId"))
        if artist_id is None:
            check.add("artistId", "обязательное поле: uuid записи типа ARTIST")
        values["artist_id"] = artist_id
    if "albumId" in FIELDS[rtype] and "albumId" in body:
        raw = body.get("albumId")
        if raw is not None and parse_uuid(raw) is None:
            check.add("albumId", "ожидается uuid записи типа ALBUM или null")
        values["album_id"] = None if raw is None else parse_uuid(raw)
    return values


# ---------- список и поиск ----------
@bp.get("")
def list_records():
    args = request.args
    check = Check()
    rtype = args.get("type")
    if rtype is not None and rtype not in TYPES:
        check.add("type", "допустимые значения: ARTIST, ALBUM, SONG")
    search = args.get("search", "").strip()
    if len(search) > 100:
        check.add("search", "не длиннее 100 символов")
    artist_id = args.get("artistId")
    if artist_id is not None and parse_uuid(artist_id) is None:
        check.add("artistId", "не является корректным uuid")
    album_id = args.get("albumId")
    if album_id is not None and parse_uuid(album_id) is None:
        check.add("albumId", "не является корректным uuid")
    sort = args.get("sort", "title")
    if sort not in ("title", "rating"):
        check.add("sort", "допустимые значения: title, rating")
    elif sort == "rating" and rtype != "ALBUM":
        check.add("sort", "сортировка по рейтингу доступна только вместе с type=ALBUM")
    check.done()

    sql = (f"SELECT r.id, r.type, r.title, r.artist_id, r.album_id, r.genre, r.release_year, r.duration_seconds, "
           f"COALESCE(rt.votes, 0) AS votes, COALESCE(rt.pos, 0) AS pos "
           f"FROM catalog.music_records r "
           f"LEFT JOIN catalog.music_records ar ON ar.id = r.artist_id "
           f"LEFT JOIN catalog.music_records al ON al.id = r.album_id "
           f"LEFT JOIN (SELECT record_id, count(*) AS votes, count(*) FILTER (WHERE value = 'POSITIVE') AS pos "
           f"           FROM catalog.ratings GROUP BY record_id) rt ON rt.record_id = r.id "
           f"WHERE TRUE")
    params = {}
    if rtype:
        sql += " AND r.type = %(type)s"
        params["type"] = rtype
    if artist_id:
        sql += " AND r.artist_id = %(artist_id)s"
        params["artist_id"] = parse_uuid(artist_id)
    if album_id:
        sql += " AND r.album_id = %(album_id)s"
        params["album_id"] = parse_uuid(album_id)
    if search:
        # ищем по названию записи, имени её исполнителя и названию её альбома
        params["like"] = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += (" AND (r.title ILIKE %(like)s ESCAPE '\\' OR ar.title ILIKE %(like)s ESCAPE '\\'"
                " OR al.title ILIKE %(like)s ESCAPE '\\')")
    if sort == "rating":
        sql += (" ORDER BY CASE WHEN COALESCE(rt.votes, 0) > 0 THEN rt.pos::numeric / rt.votes ELSE 0 END DESC, "
                "COALESCE(rt.votes, 0) DESC, r.title, r.id")
    else:
        sql += " ORDER BY r.title, r.id"

    items = []
    for row in query_all(sql, params):
        item = record_json(row)
        if row["type"] == "ALBUM":
            item["positivePercent"] = percent(row["pos"], row["votes"])
            item["voteCount"] = row["votes"]
        items.append(item)
    return ok(items)


# ---------- одна запись ----------
@bp.get("/<record_id>")
def get_record(record_id):
    record_id = uuid_path(record_id, "recordId")
    row = fetch_record(record_id)
    if row is None:
        raise not_found()
    data = record_json(row)
    if row["type"] == "ARTIST":
        data["albums"] = [short_json(r) for r in query_all(
            "SELECT id, type, title FROM catalog.music_records "
            "WHERE artist_id = %s AND type = 'ALBUM' ORDER BY release_year, title", (record_id,))]
        data["songs"] = [short_json(r) for r in query_all(
            "SELECT id, type, title FROM catalog.music_records "
            "WHERE artist_id = %s AND type = 'SONG' ORDER BY title", (record_id,))]
    elif row["type"] == "ALBUM":
        data["songs"] = [short_json(r) for r in query_all(
            "SELECT id, type, title FROM catalog.music_records WHERE album_id = %s ORDER BY title", (record_id,))]
    return ok(data)


# ---------- создание ----------
@bp.post("")
def create_record():
    body = json_object()
    rtype = body.get("type")
    if rtype not in TYPES:
        raise validation_error([{"field": "type", "message": "допустимые значения: ARTIST, ALBUM, SONG"}])
    check = Check()
    values = read_fields(check, rtype, body, creating=True)
    check.done()

    if values.get("artist_id"):
        check_reference("artistId", values["artist_id"], "ARTIST")
    if values.get("album_id"):
        check_reference("albumId", values["album_id"], "ALBUM")
    columns = ["type"] + list(values)
    row = query_one(
        f"INSERT INTO catalog.music_records ({', '.join(columns)}) "
        f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING {COLS}",
        [rtype] + list(values.values()))
    return ok(record_json(row), 201)


# ---------- изменение ----------
@bp.patch("/<record_id>")
def patch_record(record_id):
    record_id = uuid_path(record_id, "recordId")
    body = json_object()
    row = fetch_record(record_id)
    if row is None:
        raise not_found()
    if not body:
        raise validation_error([], "Нужно передать хотя бы одно поле для изменения")
    check = Check()
    values = read_fields(check, row["type"], body, creating=False)
    check.done()

    if values.get("artist_id"):
        check_reference("artistId", values["artist_id"], "ARTIST")
    if values.get("album_id"):
        check_reference("albumId", values["album_id"], "ALBUM")
    sets = ", ".join(f"{column} = %s" for column in values)
    updated = query_one(f"UPDATE catalog.music_records SET {sets} WHERE id = %s RETURNING {COLS}",
                        list(values.values()) + [record_id])
    return ok(record_json(updated))


# ---------- удаление ----------
@bp.delete("/<record_id>")
def delete_record(record_id):
    record_id = uuid_path(record_id, "recordId")
    row = fetch_record(record_id)
    if row is None:
        raise not_found()
    if row["type"] == "ARTIST":
        if query_one("SELECT 1 FROM catalog.music_records WHERE artist_id = %s AND type = 'ALBUM' LIMIT 1", (record_id,)):
            raise ApiError(409, "ARTIST_HAS_ALBUMS", "Нельзя удалить исполнителя, у которого есть альбомы")
        if query_one("SELECT 1 FROM catalog.music_records WHERE artist_id = %s LIMIT 1", (record_id,)):
            raise ApiError(409, "RECORD_HAS_DEPENDENCIES", "Нельзя удалить исполнителя, у которого есть песни")
    elif row["type"] == "ALBUM":
        if query_one("SELECT 1 FROM catalog.music_records WHERE album_id = %s LIMIT 1", (record_id,)):
            raise ApiError(409, "ALBUM_HAS_SONGS", "Нельзя удалить альбом, в котором есть песни")
    # оценки удаляемого альбома и избранное удаляемой песни удаляются вместе с записью (ON DELETE CASCADE)
    execute("DELETE FROM catalog.music_records WHERE id = %s", (record_id,))
    return ok({"deleted": True})
