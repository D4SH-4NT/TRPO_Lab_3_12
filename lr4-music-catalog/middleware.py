"""Два middleware, которых требует задание, и проверка входа.

1. rate_limit        -> 429 TOO_MANY_REQUESTS (не более N запросов в минуту с одного IP)
2. access_control    -> 401 UNAUTHORIZED / 403 FORBIDDEN / 403 ALREADY_AUTHENTICATED
   Права доступа к каждому методу заданы в одной таблице ACCESS (в соответствии с ТЗ).
"""
import time
from collections import defaultdict, deque

from flask import current_app, g, request

from db import query_one
from errors import ApiError
from validation import parse_uuid

USER, OPERATOR, ADMIN = "USER", "OPERATOR", "ADMIN"
PUBLIC = "public"            # доступно всем, заголовок X-User-Id не обязателен
GUEST_ONLY = "guest"         # только без входа (вошедшим учётным записям нельзя)
AUTHENTICATED = "any_auth"   # любая вошедшая учётная запись

# endpoint -> кто может вызывать
ACCESS = {
    # Auth
    "auth.register": GUEST_ONLY,
    "auth.confirm_email": GUEST_ONLY,
    "auth.login": GUEST_ONLY,
    "auth.password_reset": GUEST_ONLY,
    "auth.logout": AUTHENTICATED,
    # Своя учётная запись
    "accounts.get_account": AUTHENTICATED,
    "accounts.patch_account": AUTHENTICATED,
    # Музыкальные записи
    "records.list_records": PUBLIC,
    "records.get_record": PUBLIC,
    "records.create_record": (OPERATOR, ADMIN),
    "records.patch_record": (OPERATOR, ADMIN),
    "records.delete_record": (OPERATOR, ADMIN),
    # Оценки
    "ratings.get_rating": PUBLIC,
    "ratings.put_rating": (USER,),
    "ratings.delete_rating": (USER,),
    # Избранное
    "favorites.list_favorites": (USER,),
    "favorites.add_favorite": (USER,),
    "favorites.delete_favorite": (USER,),
    # Реклама
    "ads.list_active": PUBLIC,
    "ads.list_all": (OPERATOR, ADMIN),
    "ads.create_ad": (OPERATOR, ADMIN),
    "ads.patch_ad": (OPERATOR, ADMIN),
    "ads.end_ad": (OPERATOR, ADMIN),
    # Пользователи и Операторы
    "accounts.list_users": (OPERATOR, ADMIN),
    "accounts.patch_user": (OPERATOR, ADMIN),
    "accounts.list_operators": (ADMIN,),
    "accounts.create_operator": (ADMIN,),
    "accounts.patch_operator": (ADMIN,),
    "accounts.block_operator": (ADMIN,),
    # Служебные
    "dates.days_between": PUBLIC,        # задание ЛР №3
    "docs.openapi_yaml": PUBLIC,
    "docs.swagger_ui": PUBLIC,
}

_hits = defaultdict(deque)


def reset_rate_limiter():
    _hits.clear()


def rate_limit():
    """429: слишком много запросов с одного IP-адреса за последнюю минуту."""
    limit = current_app.config["RATE_LIMIT_PER_MINUTE"]
    now = time.monotonic()
    hits = _hits[request.remote_addr or "unknown"]
    while hits and now - hits[0] >= 60:
        hits.popleft()
    if len(hits) >= limit:
        retry_after = max(1, int(60 - (now - hits[0])) + 1)
        raise ApiError(429, "TOO_MANY_REQUESTS", f"Превышен лимит: не более {limit} запросов в минуту",
                       headers={"Retry-After": str(retry_after)})
    hits.append(now)


def _current_account():
    """Учётная запись из заголовка X-User-Id, если она существует и вошла в систему."""
    account_id = parse_uuid(request.headers.get("X-User-Id", "").strip())
    if account_id is None:
        return None
    row = query_one("SELECT id, email, full_name, role, email_confirmed, is_blocked "
                   "FROM auth.accounts WHERE id = %s AND is_logged_in", (account_id,))
    return row


def access_control():
    """401 и 403: вход выполнен и роль имеет право на метод."""
    g.account = None
    if request.url_rule is None:          # 404/405 обработает Flask
        return
    policy = ACCESS.get(request.endpoint)
    if policy is None:                    # метод без записи в таблице прав закрыт
        raise ApiError(403, "FORBIDDEN", "Доступ к методу не настроен")
    account = _current_account()
    g.account = account
    if policy == PUBLIC:
        return
    if policy == GUEST_ONLY:
        if account is not None:
            raise ApiError(403, "ALREADY_AUTHENTICATED", "Метод доступен только без входа в систему")
        return
    if account is None:
        raise ApiError(401, "UNAUTHORIZED", "Нет заголовка X-User-Id, учётной записи нет или вход не выполнен")
    if policy != AUTHENTICATED and account["role"] not in policy:
        raise ApiError(403, "FORBIDDEN", "Роль учётной записи не позволяет выполнить действие")
