"""Своя учётная запись, список и правка Пользователей (Оператор, Администратор), управление Операторами (Администратор)."""
import psycopg
from flask import Blueprint, g, request
from werkzeug.security import generate_password_hash

from db import execute, query_all, query_one
from errors import ApiError, not_found, validation_error
from responses import ok
from routes.auth import HASH_METHOD
from validation import Check, check_email, check_password, check_text, json_object, uuid_path

bp = Blueprint("accounts", __name__, url_prefix="/api/v1")


def account_json(row):
    return {"id": str(row["id"]), "email": row["email"], "fullName": row["full_name"],
            "role": row["role"], "emailConfirmed": row["email_confirmed"]}


def listed_json(row):
    return {"id": str(row["id"]), "email": row["email"], "fullName": row["full_name"],
            "role": row["role"], "isBlocked": row["is_blocked"]}


def required_full_name(body):
    check = Check()
    full_name = check_text(check, "fullName", body.get("fullName"), 150)
    check.done()
    return full_name


def fetch_by_role(account_id, role):
    return query_one("SELECT id, email, full_name, role, email_confirmed, is_blocked "
                     "FROM auth.accounts WHERE id = %s AND role = %s", (account_id, role))


# ---------- своя учётная запись ----------
@bp.get("/account")
def get_account():
    return ok(account_json(g.account))


@bp.patch("/account")
def patch_account():
    full_name = required_full_name(json_object())
    execute("UPDATE auth.accounts SET full_name = %s WHERE id = %s", (full_name, g.account["id"]))
    row = query_one("SELECT id, email, full_name, role, email_confirmed FROM auth.accounts WHERE id = %s",
                    (g.account["id"],))
    return ok(account_json(row))


# ---------- Пользователи (Оператор, Администратор) ----------
@bp.get("/operator/accounts")
def list_users():
    search = request.args.get("search", "").strip()
    if len(search) > 100:
        raise validation_error([{"field": "search", "message": "не длиннее 100 символов"}])
    sql = "SELECT id, email, full_name, role, is_blocked FROM auth.accounts WHERE role = 'USER'"
    params = {}
    if search:
        params["like"] = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += " AND (email ILIKE %(like)s ESCAPE '\\' OR full_name ILIKE %(like)s ESCAPE '\\')"
    sql += " ORDER BY full_name, id"
    return ok([listed_json(r) for r in query_all(sql, params)])


@bp.patch("/operator/accounts/<account_id>")
def patch_user(account_id):
    account_id = uuid_path(account_id, "accountId")
    full_name = required_full_name(json_object())
    if fetch_by_role(account_id, "USER") is None:
        raise not_found("Учётная запись Пользователя не найдена")
    execute("UPDATE auth.accounts SET full_name = %s WHERE id = %s", (full_name, account_id))
    return ok(listed_json(query_one("SELECT id, email, full_name, role, is_blocked FROM auth.accounts WHERE id = %s",
                                    (account_id,))))


# ---------- Операторы (Администратор) ----------
@bp.get("/admin/operators")
def list_operators():
    rows = query_all("SELECT id, email, full_name, role, is_blocked FROM auth.accounts "
                     "WHERE role = 'OPERATOR' ORDER BY full_name, id")
    return ok([listed_json(r) for r in rows])


@bp.post("/admin/operators")
def create_operator():
    body = json_object()
    check = Check()
    email = check_email(check, "email", body.get("email"))
    password = check_password(check, "password", body.get("password"))
    full_name = check_text(check, "fullName", body.get("fullName"), 150)
    check.done()

    if query_one("SELECT 1 FROM auth.accounts WHERE email = %s", (email,)):
        raise ApiError(409, "EMAIL_ALREADY_EXISTS", "Email уже используется")
    try:
        row = query_one(
            "INSERT INTO auth.accounts (email, password_hash, full_name, role, email_confirmed) "
            "VALUES (%s, %s, %s, 'OPERATOR', true) RETURNING id, email, full_name, role, is_blocked",
            (email, generate_password_hash(password, method=HASH_METHOD), full_name))
    except psycopg.errors.UniqueViolation:
        raise ApiError(409, "EMAIL_ALREADY_EXISTS", "Email уже используется")
    return ok(listed_json(row), 201)


@bp.patch("/admin/operators/<account_id>")
def patch_operator(account_id):
    account_id = uuid_path(account_id, "accountId")
    full_name = required_full_name(json_object())
    if fetch_by_role(account_id, "OPERATOR") is None:
        raise not_found("Оператор не найден")
    execute("UPDATE auth.accounts SET full_name = %s WHERE id = %s", (full_name, account_id))
    return ok(listed_json(query_one("SELECT id, email, full_name, role, is_blocked FROM auth.accounts WHERE id = %s",
                                    (account_id,))))


@bp.patch("/admin/operators/<account_id>/block")
def block_operator(account_id):
    account_id = uuid_path(account_id, "accountId")
    body = json_object()
    value = body.get("isBlocked")
    if not isinstance(value, bool):
        raise validation_error([{"field": "isBlocked", "message": "ожидается true или false"}])
    if fetch_by_role(account_id, "OPERATOR") is None:
        raise not_found("Оператор не найден")
    # при блокировке сразу снимаем вход: заблокированный Оператор теряет доступ к защищённым методам
    execute("UPDATE auth.accounts SET is_blocked = %s, is_logged_in = CASE WHEN %s THEN false ELSE is_logged_in END "
            "WHERE id = %s", (value, value, account_id))
    return ok({"id": account_id, "isBlocked": value})
