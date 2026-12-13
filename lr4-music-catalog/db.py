"""Работа с PostgreSQL: одно соединение на запрос, транзакция фиксируется только при успешном ответе."""
import psycopg
from flask import current_app, g
from psycopg.rows import dict_row


def get_db():
    if "db" not in g:
        g.db = psycopg.connect(current_app.config["DATABASE_URL"], row_factory=dict_row)
    return g.db


def query_all(sql, params=None):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def query_one(sql, params=None):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql, params=None):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def finish_transaction(response):
    """Успешный ответ (< 400) фиксирует изменения, ответ с ошибкой откатывает их."""
    db = g.get("db")
    if db is not None:
        if response.status_code < 400:
            db.commit()
        else:
            db.rollback()
    return response


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()   # незавершённая транзакция при закрытии откатывается
