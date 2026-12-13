"""Методы авторизации: регистрация, подтверждение email, вход, восстановление пароля, выход."""
import psycopg
from flask import Blueprint, g
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, query_one
from errors import ApiError
from responses import ok
from validation import Check, check_email, check_password, check_text, json_object

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")

HASH_METHOD = "pbkdf2:sha256:260000"
# Чтобы время ответа не выдавало, есть ли такой email, хеш проверяется и для несуществующей записи.
_DUMMY_HASH = generate_password_hash("dummy-password-1", method=HASH_METHOD)


@bp.post("/register")
def register():
    body = json_object()
    check = Check()
    email = check_email(check, "email", body.get("email"))
    password = check_password(check, "password", body.get("password"))
    full_name = check_text(check, "fullName", body.get("fullName"), 150)
    check.done()

    if query_one("SELECT 1 FROM auth.accounts WHERE email = %s", (email,)):
        raise ApiError(409, "EMAIL_ALREADY_EXISTS", "Такой email уже зарегистрирован")
    try:
        row = query_one(
            "INSERT INTO auth.accounts (email, password_hash, full_name, role) "
            "VALUES (%s, %s, %s, 'USER') RETURNING id, email",
            (email, generate_password_hash(password, method=HASH_METHOD), full_name))
    except psycopg.errors.UniqueViolation:
        raise ApiError(409, "EMAIL_ALREADY_EXISTS", "Такой email уже зарегистрирован")
    return ok({"accountId": str(row["id"]), "email": row["email"]}, 201)


@bp.post("/confirm-email")
def confirm_email():
    body = json_object()
    check = Check()
    email = check_email(check, "email", body.get("email"))
    check.done()

    row = query_one("SELECT id, email_confirmed FROM auth.accounts WHERE email = %s", (email,))
    if row is None:
        raise ApiError(404, "ACCOUNT_NOT_FOUND", "Учётной записи с таким email нет")
    if row["email_confirmed"]:
        raise ApiError(409, "EMAIL_ALREADY_CONFIRMED", "Email уже подтверждён")
    execute("UPDATE auth.accounts SET email_confirmed = true WHERE id = %s", (row["id"],))
    return ok({"emailConfirmed": True})


@bp.post("/login")
def login():
    body = json_object()
    check = Check()
    email = check_email(check, "email", body.get("email"))
    password = body.get("password")
    if not isinstance(password, str) or not password:
        check.add("password", "поле обязательно (строка)")
    check.done()

    row = query_one("SELECT id, email, password_hash, full_name, role, email_confirmed, is_blocked "
                    "FROM auth.accounts WHERE email = %s", (email,))
    password_ok = check_password_hash(row["password_hash"] if row else _DUMMY_HASH, password)
    if row is None or not password_ok:
        raise ApiError(401, "INVALID_CREDENTIALS", "Неверный email или пароль")
    if not row["email_confirmed"]:
        raise ApiError(403, "EMAIL_NOT_CONFIRMED", "Email ещё не подтверждён")
    if row["is_blocked"]:
        raise ApiError(403, "ACCOUNT_BLOCKED", "Учётная запись заблокирована")
    execute("UPDATE auth.accounts SET is_logged_in = true WHERE id = %s", (row["id"],))
    return ok({"id": str(row["id"]), "email": row["email"], "fullName": row["full_name"], "role": row["role"]})


@bp.post("/password-reset")
def password_reset():
    body = json_object()
    check = Check()
    email = check_email(check, "email", body.get("email"))
    new_password = check_password(check, "newPassword", body.get("newPassword"))
    check.done()

    row = query_one("SELECT id, email_confirmed FROM auth.accounts WHERE email = %s", (email,))
    if row is None:
        raise ApiError(404, "ACCOUNT_NOT_FOUND", "Учётной записи с таким email нет")
    if not row["email_confirmed"]:
        raise ApiError(403, "EMAIL_NOT_CONFIRMED", "Email ещё не подтверждён")
    execute("UPDATE auth.accounts SET password_hash = %s, is_logged_in = false WHERE id = %s",
            (generate_password_hash(new_password, method=HASH_METHOD), row["id"]))
    return ok({"passwordChanged": True})


@bp.post("/logout")
def logout():
    execute("UPDATE auth.accounts SET is_logged_in = false WHERE id = %s", (g.account["id"],))
    return ok({"loggedOut": True})
