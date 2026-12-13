"""Музыкальный каталог: серверная часть (ЛР №4). В этом же проекте остаётся задача ЛР №3 (routes/dates.py).

Запуск:  python app.py        (сервер на http://127.0.0.1:5000, документация: /docs)
"""
from flask import Flask
from werkzeug.exceptions import HTTPException

import config
from db import close_db, finish_transaction
from errors import ApiError, error_response
from middleware import access_control, rate_limit
from routes import accounts, ads, auth, dates, docs, favorites, ratings, records


def create_app(overrides=None):
    app = Flask(__name__)
    app.json.ensure_ascii = False   # русские сообщения читаются в ответе как есть
    app.json.sort_keys = False      # поля идут в том порядке, в котором мы их записали
    app.config["DATABASE_URL"] = config.DATABASE_URL
    app.config["RATE_LIMIT_PER_MINUTE"] = config.RATE_LIMIT_PER_MINUTE
    if overrides:
        app.config.update(overrides)

    # Порядок важен: сначала лимит запросов (429), затем вход и права (401, 403)
    app.before_request(rate_limit)
    app.before_request(access_control)
    app.after_request(finish_transaction)
    app.teardown_appcontext(close_db)

    for module in (auth, accounts, records, ratings, favorites, ads, dates, docs):
        app.register_blueprint(module.bp)

    @app.errorhandler(ApiError)
    def handle_api_error(error):
        return error_response(error)

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        if error.code == 404:
            return error_response(ApiError(404, "NOT_FOUND", "Адрес не найден"))
        if error.code == 405:
            return error_response(ApiError(405, "METHOD_NOT_ALLOWED", "Метод HTTP не поддерживается для этого адреса"))
        return error_response(ApiError(error.code or 500, "VALIDATION_ERROR", error.description or "Ошибка запроса"))

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        app.logger.exception("Непредвиденная ошибка")
        return error_response(ApiError(500, "INTERNAL_ERROR", "Внутренняя ошибка сервера"))

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
