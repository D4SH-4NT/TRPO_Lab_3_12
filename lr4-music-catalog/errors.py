"""Единый формат ошибок: {"error": {"code", "message", "details"}}."""
from flask import jsonify


class ApiError(Exception):
    def __init__(self, status, code, message, details=None, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or []
        self.headers = headers or {}


def error_response(error):
    body = {"error": {"code": error.code, "message": error.message, "details": error.details}}
    response = jsonify(body)
    response.status_code = error.status
    for name, value in error.headers.items():
        response.headers[name] = value
    return response


# Часто используемые ошибки
def validation_error(details, message="Переданные данные не прошли проверку"):
    return ApiError(400, "VALIDATION_ERROR", message, details)


def not_found(message="Запись не найдена"):
    return ApiError(404, "NOT_FOUND", message)
