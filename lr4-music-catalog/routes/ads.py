"""Платные рекламные размещения."""
from flask import Blueprint, g

from db import execute, query_all, query_one
from errors import not_found, validation_error
from responses import ok
from validation import (Check, check_datetime, check_text, check_url, iso, json_object, uuid_path)

bp = Blueprint("ads", __name__, url_prefix="/api/v1/advertisements")

# Статус по времени. В таблице хранится только ручное завершение (ENDED), остальное считается при чтении.
STATUS_SQL = ("CASE WHEN status = 'ENDED' OR end_at <= now() THEN 'ENDED' "
              "WHEN start_at > now() THEN 'SCHEDULED' ELSE 'ACTIVE' END")
COLS = f"id, title, material_url, target_url, start_at, end_at, {STATUS_SQL} AS effective_status"


def ad_json(row, with_status=True):
    data = {"id": str(row["id"]), "title": row["title"], "materialUrl": row["material_url"],
            "targetUrl": row["target_url"], "startAt": iso(row["start_at"]), "endAt": iso(row["end_at"])}
    if with_status:
        data["status"] = row["effective_status"]
    return data


def fetch_ad(ad_id):
    return query_one(f"SELECT {COLS} FROM catalog.advertisements WHERE id = %s", (ad_id,))


@bp.get("/active")
def list_active():
    rows = query_all(f"SELECT * FROM (SELECT {COLS} FROM catalog.advertisements) a "
                     f"WHERE effective_status = 'ACTIVE' ORDER BY start_at, id")
    return ok([ad_json(r, with_status=False) for r in rows])


@bp.get("")
def list_all():
    rows = query_all(f"SELECT {COLS} FROM catalog.advertisements ORDER BY start_at DESC, id")
    return ok([ad_json(r) for r in rows])


@bp.post("")
def create_ad():
    body = json_object()
    check = Check()
    title = check_text(check, "title", body.get("title"), 255)
    material_url = check_url(check, "materialUrl", body.get("materialUrl"))
    target_url = check_url(check, "targetUrl", body.get("targetUrl"))
    start_at = check_datetime(check, "startAt", body.get("startAt"))
    end_at = check_datetime(check, "endAt", body.get("endAt"))
    if start_at and end_at and end_at <= start_at:
        check.add("endAt", "окончание показа должно быть позже начала")
    check.done()

    row = query_one(
        "INSERT INTO catalog.advertisements (title, material_url, target_url, start_at, end_at, status, created_by) "
        "VALUES (%s, %s, %s, %s, %s, CASE WHEN %s <= now() THEN 'ACTIVE' ELSE 'SCHEDULED' END, %s) RETURNING id",
        (title, material_url, target_url, start_at, end_at, start_at, g.account["id"]))
    return ok(ad_json(fetch_ad(row["id"])), 201)


@bp.patch("/<ad_id>")
def patch_ad(ad_id):
    ad_id = uuid_path(ad_id, "advertisementId")
    body = json_object()
    current = fetch_ad(ad_id)
    if current is None:
        raise not_found("Размещение не найдено")
    if not body:
        raise validation_error([], "Нужно передать хотя бы одно поле для изменения")

    check = Check()
    allowed = {"title", "materialUrl", "targetUrl", "startAt", "endAt"}
    for key in body:
        if key not in allowed:
            check.add(key, "поле нельзя изменить")
    values = {}
    if "title" in body:
        values["title"] = check_text(check, "title", body["title"], 255)
    if "materialUrl" in body:
        values["material_url"] = check_url(check, "materialUrl", body["materialUrl"])
    if "targetUrl" in body:
        values["target_url"] = check_url(check, "targetUrl", body["targetUrl"])
    if "startAt" in body:
        values["start_at"] = check_datetime(check, "startAt", body["startAt"])
    if "endAt" in body:
        values["end_at"] = check_datetime(check, "endAt", body["endAt"])
    start_at = values.get("start_at", current["start_at"])
    end_at = values.get("end_at", current["end_at"])
    if start_at and end_at and end_at <= start_at and ("start_at" in values or "end_at" in values) \
            and not any(d["field"] in ("startAt", "endAt") for d in check.details):
        check.add("endAt", "окончание показа должно быть позже начала")
    check.done()

    sets = ", ".join(f"{column} = %s" for column in values)
    execute(f"UPDATE catalog.advertisements SET {sets} WHERE id = %s", list(values.values()) + [ad_id])
    return ok(ad_json(fetch_ad(ad_id)))


@bp.delete("/<ad_id>")
def end_ad(ad_id):
    """Завершает размещение (показ прекращается), запись остаётся в базе."""
    ad_id = uuid_path(ad_id, "advertisementId")
    row = query_one("UPDATE catalog.advertisements SET status = 'ENDED' WHERE id = %s RETURNING id", (ad_id,))
    if row is None:
        raise not_found("Размещение не найдено")
    return ok({"ended": True})
