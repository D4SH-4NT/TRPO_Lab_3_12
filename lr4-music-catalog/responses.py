from flask import jsonify


def ok(data, status=200):
    response = jsonify({"data": data})
    response.status_code = status
    return response
