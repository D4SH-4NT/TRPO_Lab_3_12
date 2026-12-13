"""Проверки входных данных. Все ошибки собираются в details и возвращаются как 400 VALIDATION_ERROR."""
import re
import uuid
from datetime import datetime, timezone

from flask import request

from errors import ApiError, validation_error

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Check:
    """Накопитель ошибок проверки."""

    def __init__(self):
        self.details = []

    def add(self, field, message):
        self.details.append({"field": field, "message": message})

    def done(self):
        if self.details:
            raise validation_error(self.details)


def json_object():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise validation_error([], "Тело запроса должно быть JSON-объектом (Content-Type: application/json)")
    return body


def optional_json_object():
    """Для методов, где тело не обязательно (например, выход)."""
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def parse_uuid(value):
    if not isinstance(value, str):
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return None


def uuid_path(value, field):
    result = parse_uuid(value)
    if result is None:
        raise validation_error([{"field": field, "message": "не является корректным uuid"}])
    return result


def check_email(check, field, value):
    if not isinstance(value, str) or not value.strip():
        check.add(field, "поле обязательно (строка)")
        return None
    value = value.strip().lower()
    if len(value) > 255 or not EMAIL_RE.match(value):
        check.add(field, "некорректный формат email (до 255 символов)")
        return None
    return value


def check_password(check, field, value):
    if not isinstance(value, str) or not value:
        check.add(field, "поле обязательно (строка)")
        return None
    if not 8 <= len(value) <= 128:
        check.add(field, "длина пароля от 8 до 128 символов")
        return None
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        check.add(field, "пароль должен содержать хотя бы одну букву и одну цифру")
        return None
    return value


def check_text(check, field, value, max_len, required=True):
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        check.add(field, "поле обязательно (непустая строка)")
        return None
    value = value.strip()
    if len(value) > max_len:
        check.add(field, f"не длиннее {max_len} символов")
        return None
    return value


def check_int(check, field, value, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int):
        check.add(field, "должно быть целым числом")
        return None
    if not minimum <= value <= maximum:
        check.add(field, f"допустимые значения от {minimum} до {maximum}")
        return None
    return value


def check_url(check, field, value):
    if not isinstance(value, str) or not value.strip():
        check.add(field, "поле обязательно (строка)")
        return None
    value = value.strip()
    if len(value) > 2048 or not re.match(r"^https?://[^\s]+$", value):
        check.add(field, "ожидается ссылка http:// или https:// (до 2048 символов)")
        return None
    return value


def check_datetime(check, field, value):
    if not isinstance(value, str):
        check.add(field, "ожидается дата и время в формате ISO 8601, например 2026-11-30T23:59:59Z")
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        check.add(field, "ожидается дата и время в формате ISO 8601, например 2026-11-30T23:59:59Z")
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
