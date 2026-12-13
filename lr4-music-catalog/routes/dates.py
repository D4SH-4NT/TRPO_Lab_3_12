"""Задача ЛР №3 (вариант №12): полное количество дней между двумя датами ДД.ММ.ГГГГ.
Логика и формат ответов не изменились, метод остаётся доступным без входа в систему."""
import re
from datetime import date

from flask import Blueprint, jsonify

from errors import validation_error
from validation import json_object

bp = Blueprint("dates", __name__, url_prefix="/api/v1/dates")

# Проверка формата ДД.ММ.ГГГГ
DATE_RE = re.compile(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}")


def parse_date(value):
    if not isinstance(value, str):
        raise ValueError("значение должно быть строкой вида ДД.ММ.ГГГГ")
    value = value.strip()
    if not DATE_RE.fullmatch(value):
        raise ValueError("ожидается формат ДД.ММ.ГГГГ (цифры и точки)")
    day, month, year = map(int, value.split("."))
    try:
        return date(year, month, day)
    except ValueError:
        raise ValueError("такой даты нет в календаре")


@bp.post("/days-between")
def days_between():
    body = json_object()
    dates, errors = {}, []
    for field in ("firstDate", "secondDate"):
        if field not in body:
            errors.append({"field": field, "message": "поле обязательно"})
            continue
        try:
            dates[field] = parse_date(body[field])
        except ValueError as exc:
            errors.append({"field": field, "message": str(exc)})
    if errors:
        raise validation_error(errors)

    days = abs((dates["secondDate"] - dates["firstDate"]).days)
    print(f"Получены даты: {body['firstDate'].strip()} и {body['secondDate'].strip()}. Количество дней: {days}",
          flush=True)
    return jsonify({"data": {"firstDate": body["firstDate"].strip(),
                             "secondDate": body["secondDate"].strip(),
                             "days": days}})
