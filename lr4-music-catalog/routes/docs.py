"""Документация API: файл openapi.yaml и страница Swagger UI."""
import os

from flask import Blueprint, Response

bp = Blueprint("docs", __name__)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SWAGGER_HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>Музыкальный каталог: документация API</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.ui = SwaggerUIBundle({ url: "/openapi.yaml", dom_id: "#swagger-ui" });
  </script>
</body>
</html>
"""


@bp.get("/openapi.yaml")
def openapi_yaml():
    with open(os.path.join(ROOT, "openapi.yaml"), encoding="utf-8") as file:
        return Response(file.read(), mimetype="application/yaml")


@bp.get("/docs")
def swagger_ui():
    return Response(SWAGGER_HTML, mimetype="text/html")
